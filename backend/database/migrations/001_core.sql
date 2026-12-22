CREATE TABLE roads (
    road_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    borough TEXT,
    geometry_geojson TEXT NOT NULL
);
CREATE TABLE model_runs (
    run_id TEXT PRIMARY KEY NOT NULL,
    data_digest TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('pilot','full')),
    weights_json TEXT NOT NULL,
    speed_unit TEXT NOT NULL
);
CREATE TABLE model_roads (
    run_id TEXT NOT NULL REFERENCES model_runs(run_id),
    road_id TEXT NOT NULL REFERENCES roads(road_id),
    reference_speed DOUBLE PRECISION NOT NULL CHECK(reference_speed > 0),
    test_windows INTEGER NOT NULL CHECK(test_windows >= 0),
    PRIMARY KEY(run_id, road_id)
);
CREATE TABLE evaluations (
    run_id TEXT NOT NULL REFERENCES model_runs(run_id),
    split TEXT NOT NULL CHECK(split IN ('validation','test')),
    model TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes IN (15,30,60)),
    windows INTEGER NOT NULL CHECK(windows > 0),
    mae DOUBLE PRECISION NOT NULL CHECK(mae >= 0),
    rmse DOUBLE PRECISION NOT NULL CHECK(rmse >= 0),
    wape_pct DOUBLE PRECISION CHECK(wape_pct >= 0),
    r2 DOUBLE PRECISION,
    PRIMARY KEY(run_id, split, model, minutes)
);
CREATE TABLE observations (
    road_id TEXT NOT NULL REFERENCES roads(road_id),
    origin TIMESTAMP NOT NULL,
    clock TEXT NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('replay','live')),
    speed DOUBLE PRECISION NOT NULL CHECK(speed >= 0),
    PRIMARY KEY(road_id, origin, clock, source)
);
CREATE TABLE predictions (
    run_id TEXT NOT NULL,
    road_id TEXT NOT NULL,
    origin TIMESTAMP NOT NULL,
    clock TEXT NOT NULL,
    source TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes IN (15,30,60)),
    predicted_speed DOUBLE PRECISION NOT NULL,
    speed_band TEXT NOT NULL CHECK(speed_band IN ('slow','reduced','normal')),
    PRIMARY KEY(run_id, road_id, origin, clock, source, minutes),
    FOREIGN KEY(run_id, road_id) REFERENCES model_roads(run_id, road_id),
    FOREIGN KEY(road_id, origin, clock, source) REFERENCES observations(road_id, origin, clock, source)
);
CREATE INDEX observations_recent ON observations(source, clock, origin DESC);
CREATE INDEX predictions_recent ON predictions(run_id, source, minutes, origin DESC);
