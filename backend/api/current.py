"""Module 9 routes stay replay-only. /traffic automatically chooses one source."""
from fastapi import HTTPException, Response
from .main import create_app, Minutes, RoadID
from jobs.state import read, utc


def create_current(base, read_state=read):
    base.title='TrafficSense AI'
    base.version='0.10.0'
    base.description=('Use /traffic for current forecasts or clearly marked replay. '
                      'The original /predictions and /analytics endpoints are historical. '
                      'Speed units and source timezone are provisional.')

    def select(response,minutes,road_id=None):
        response.headers['Cache-Control']='no-store'
        if base.state.data is None:
            raise HTTPException(503,'Module 9 snapshot unavailable')
        meta,roads,replay,_=base.state.data
        if road_id and road_id not in {r.road_id for r in roads.items}:
            raise HTTPException(404,'Unknown road')
        now=utc()
        status,items,checked=read_state(meta['run_id'],now)
        if road_id:
            items=[p for p in items if p['road_id']==road_id]
            if status=='fresh' and not items:
                status='road_unavailable'
        live=bool(items)
        if not live:
            items=[p.model_dump(mode='json') for p in replay.items if not road_id or p.road_id==road_id]
        if minutes:
            items=[p for p in items if p['minutes']==int(minutes)]
        return dict(source='live' if live else 'replay',live=live,feed_status=status,
                    checked_at=checked,served_at=now.isoformat(),run_id=meta['run_id'],
                    clock='UTC' if live else 'source_local',speed_unit=meta['speed_unit'],
                    timezone_assumption='America/New_York',road_count=len({r['road_id'] for r in items}),
                    items=items)

    @base.get('/traffic')
    async def traffic(response:Response, minutes:Minutes=None):
        return select(response,minutes)

    @base.get('/traffic/{road_id}')
    async def road(response:Response,road_id:RoadID,minutes:Minutes=None):
        return select(response,minutes,road_id)
    return base


app=create_current(create_app())
