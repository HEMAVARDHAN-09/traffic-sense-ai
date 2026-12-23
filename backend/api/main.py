"""Read-only HTTP interface to the Module 8 replay."""
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal
import logging

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, FiniteFloat
from starlette.concurrency import run_in_threadpool

from .repository import snapshot

RoadID = Annotated[str, Path(pattern=r'^[0-9]{1,16}$')]
Minutes = Annotated[str | None, Query(pattern=r'^(15|30|60)$')]
Split = Literal['validation','test']


class Geometry(BaseModel):
    type: Literal['LineString']
    coordinates: list[tuple[FiniteFloat,FiniteFloat]]


class Road(BaseModel):
    road_id: str
    name: str
    borough: str | None
    geometry: Geometry
    test_windows: int
    has_test_coverage: bool
    reference_speed: FiniteFloat


class Prediction(BaseModel):
    road_id: str
    origin: datetime
    target_time: datetime
    minutes: Literal[15,30,60]
    observed_speed: FiniteFloat
    predicted_speed: FiniteFloat
    speed_band: Literal['slow','reduced','normal']


class Metric(BaseModel):
    model: str
    split: Split
    minutes: int
    windows: int
    mae: FiniteFloat
    rmse: FiniteFloat
    wape_pct: FiniteFloat | None
    r2: FiniteFloat | None


class Meta(BaseModel):
    run_id: str
    speed_unit: str
    loaded_at: datetime
    source: Literal['replay'] = 'replay'
    clock: Literal['source_local'] = 'source_local'
    live: Literal[False] = False


class Roads(Meta):
    items: list[Road]


class Forecasts(Meta):
    items: list[Prediction]


class Performance(Meta):
    weights: dict[str, float]
    items: list[Metric]


class Analytics(Meta):
    road_count: int
    roads_without_test: list[str]
    test_windows: int
    forecasts: int
    bands_by_minutes: dict[str,dict[str,int]]


def create_app(loader=snapshot):
    @asynccontextmanager
    async def lifespan(app):
        try:
            data = await run_in_threadpool(loader)
            meta = {k:data[k] for k in ('run_id','speed_unit','loaded_at')}
            roads = Roads(**meta, items=data['roads'])
            forecasts = Forecasts(**meta, items=data['predictions'])
            scores = Performance(**meta, weights=data['weights'],items=data['scores'])
            app.state.data = (meta,roads,forecasts,scores)
        except Exception as exc:
            logging.error('Replay unavailable (%s, SQLSTATE %s)',type(exc).__name__,
                          getattr(exc,'sqlstate',None))
            app.state.data = None
        yield
        app.state.data = None

    app = FastAPI(title='TrafficSense AI',version='0.9.0',lifespan=lifespan,
                  description='Historical replay only. Times use the source clock. Speed units are unverified. '
                              'Speed bands are experimental. Each road may have a different observation time.')
    app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],
                       allow_methods=['GET'])

    def get():
        if app.state.data is None:
            raise HTTPException(503,'Replay unavailable. Check server configuration and restart.')
        return app.state.data

    @app.get('/health')
    async def health():
        """Process liveness. Use /ready for data availability."""
        return {'status':'ok','source':'replay','live':False}

    @app.get('/ready')
    async def ready():
        meta, roads, predictions, scores = get()
        return dict(status='ready',source='replay',live=False,loaded_at=meta['loaded_at'],
                    roads=len(roads.items),forecasts=len(predictions.items),metrics=len(scores.items))

    @app.get('/roads')
    async def roads() -> Roads:
        return get()[1]

    @app.get('/roads/{road_id}')
    async def road(road_id: RoadID) -> Road:
        for record in get()[1].items:
            if record.road_id == road_id:
                return record
        raise HTTPException(404,'Road unavailable')

    def select(minutes, road_id=None):
        meta, _, forecasts, _ = get()
        items = [p for p in forecasts.items if (road_id is None or road_id==p.road_id)
                 and (minutes is None or int(minutes)==p.minutes)]
        if not items:
            raise HTTPException(404,'Forecast unavailable')
        return Forecasts(**meta,items=items)

    @app.get('/predictions')
    async def predictions(minutes: Minutes=None) -> Forecasts:
        return select(minutes)

    @app.get('/predictions/{road_id}')
    async def prediction(road_id: RoadID, minutes: Minutes=None) -> Forecasts:
        return select(minutes,road_id)

    @app.get('/analytics')
    async def analytics() -> Analytics:
        meta, roads, forecasts, _ = get()
        counts = {str(m):dict(Counter(p.speed_band for p in forecasts.items if p.minutes==m))
                  for m in (15,30,60)}
        return Analytics(**meta,road_count=len(roads.items),forecasts=len(forecasts.items),
                         roads_without_test=[r.road_id for r in roads.items if not r.has_test_coverage],
                         test_windows=sum(r.test_windows for r in roads.items),bands_by_minutes=counts)

    @app.get('/models/performance')
    async def performance(split: Split='test', minutes: Minutes=None) -> Performance:
        meta, _, _, scores = get()
        return Performance(**meta,weights=scores.weights,items=[
            s for s in scores.items if s.split==split and (minutes is None or s.minutes==int(minutes))])

    return app


app = create_app()
