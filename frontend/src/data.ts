export const horizons = [15, 30, 60];
export const bands = ["normal", "reduced", "slow"] as const;
export type Road = {
  road_id: string;
  name: string;
  borough: string | null;
  reference_speed: number;
  has_test_coverage: boolean;
};
export type Point = {
  road_id: string;
  origin: string;
  target_time: string;
  minutes: number;
  observed_speed: number;
  predicted_speed: number;
  speed_band: (typeof bands)[number];
};
type Traffic = {
  run_id: string;
  source: string;
  live: boolean;
  clock: string;
  feed_status: string;
  checked_at: string | null;
  served_at: string;
  road_count: number;
  items: Point[];
  speed_unit: string;
};
type Catalog = { run_id: string; items: Road[] };
export type Segment = Road & { points: Point[] };
export type Snapshot = { traffic: Traffic; segments: Segment[]; total: number };

function ensure(valid: unknown): asserts valid {
  if (!valid)
    throw Error(
      "Inconsistent traffic data. Check the API version and model run.",
    );
}
export function join(catalog: Catalog, traffic: Traffic): Snapshot {
  ensure(
    traffic.run_id &&
      catalog.run_id === traffic.run_id &&
      Array.isArray(catalog.items) &&
      Array.isArray(traffic.items),
  );
  ensure(
    typeof traffic.live === "boolean" &&
      traffic.source === (traffic.live ? "live" : "replay") &&
      traffic.clock === (traffic.live ? "UTC" : "source_local") &&
      (!traffic.live || traffic.feed_status === "fresh"),
  );
  ensure(
    typeof traffic.feed_status === "string" &&
      traffic.speed_unit === "raw speed" &&
      Number.isFinite(Date.parse(traffic.served_at)),
  );
  const roads = new Map<string, Segment>();
  for (const r of catalog.items) {
    ensure(
      typeof r.road_id === "string" &&
        !roads.has(r.road_id) &&
        typeof r.name === "string" &&
        (r.borough === null || typeof r.borough === "string") &&
        Number.isFinite(r.reference_speed),
    );
    roads.set(r.road_id, { ...r, points: [] });
  }
  for (const p of traffic.items) {
    const road = roads.get(p.road_id);
    ensure(
      road &&
        horizons.includes(p.minutes) &&
        !road.points.some((x) => x.minutes === p.minutes),
    );
    ensure(
      bands.includes(p.speed_band) &&
        Number.isFinite(p.predicted_speed) &&
        Number.isFinite(p.observed_speed),
    );
    const millis = (s: string) => Date.parse(traffic.live ? s : s + "Z");
    ensure(millis(p.target_time) - millis(p.origin) === p.minutes * 60000);
    ensure(
      road.points.every(
        (x) => x.origin === p.origin && x.observed_speed === p.observed_speed,
      ),
    );
    road.points.push(p);
  }
  const segments = [...roads.values()].filter((r) => r.points.length);
  ensure(segments.length === traffic.road_count);
  for (const r of segments) r.points.sort((a, b) => a.minutes - b.minutes);
  return { traffic, segments, total: roads.size };
}
export function visible(
  segments: Segment[],
  minutes: number,
  query = "",
  band = "all",
) {
  const q = query.trim().toLowerCase();
  return segments.flatMap((road) => {
    const point = road.points.find((p) => p.minutes === minutes);
    return point &&
      (band === "all" || band === point.speed_band) &&
      [road.name, road.road_id, road.borough ?? ""].some((s) =>
        s.toLowerCase().includes(q),
      )
      ? [{ road, point }]
      : [];
  });
}
export function stamp(value: string, live: boolean) {
  const d = new Date(live ? value : value + "Z");
  return (
    d.toLocaleString("en-US", {
      timeZone: "UTC",
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }) + (live ? " UTC" : " local")
  );
}
