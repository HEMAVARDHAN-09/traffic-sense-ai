import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowUpRight,
  Bookmark,
  ChartNoAxesCombined,
  ChevronRight,
  CircleAlert,
  Database,
  Gauge,
  History,
  LayoutDashboard,
  MapPin,
  Moon,
  PanelLeft,
  Radio,
  RefreshCw,
  Route,
  Search,
  Sun,
  X,
} from "lucide-react";
import {
  bands,
  horizons,
  join,
  visible,
  stamp,
  type Snapshot,
  type Segment,
} from "./data";
import "./style.css";

function useSnapshot() {
  const [data, setData] = useState<Snapshot>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [key, setKey] = useState(0);
  useEffect(() => {
    const control = new AbortController();
    const timeout = setTimeout(() => control.abort(), 15000);
    let active = true;
    async function get(path: string) {
      const base = (import.meta.env.VITE_API_BASE || "/api").replace(/\/$/, "");
      const res = await fetch(base + path, {
        signal: control.signal,
        cache: "no-store",
      });
      if (!res.ok) throw Error(path + " returned HTTP " + res.status);
      return res.json();
    }
    setBusy(true);
    Promise.all([get("/roads"), get("/traffic")])
      .then(([roads, traffic]) => {
        if (active) {
          setData(join(roads, traffic));
          setError("");
        }
      })
      .catch((e) => {
        if (active) {
          setData(undefined);
          setError(control.signal.aborted ? "Request timed out." : e.message);
        }
      })
      .finally(() => {
        clearTimeout(timeout);
        if (active) setBusy(false);
      });
    const refresh = () => setKey((n) => n + 1);
    const timer = setInterval(refresh, 60000);
    function resume() {
      if (!document.hidden) {
        setData(undefined);
        refresh();
      }
    }
    document.addEventListener("visibilitychange", resume);
    return () => {
      active = false;
      clearTimeout(timeout);
      clearInterval(timer);
      control.abort();
      document.removeEventListener("visibilitychange", resume);
    };
  }, [key]);
  return { data, error, busy, retry: () => setKey((n) => n + 1) };
}
function usePreference<T>(key: string, initial: T): [T, (v: T) => void] {
  const [value, set] = useState<T>(() => {
    try {
      const parsed = JSON.parse(localStorage.getItem(key) ?? "null");
      if (Array.isArray(initial))
        return Array.isArray(parsed) &&
          parsed.every((x) => typeof x === "string")
          ? parsed
          : initial;
      return typeof parsed === typeof initial ? parsed : initial;
    } catch {
      return initial;
    }
  });
  return [
    value,
    (v) => {
      set(v);
      try {
        localStorage.setItem(key, JSON.stringify(v));
      } catch {
        /* Private browsing */
      }
    },
  ];
}
function Chart({
  road,
  min,
  live,
  choose,
}: {
  road: Segment;
  min: number;
  live: boolean;
  choose: (n: number) => void;
}) {
  const first = road.points[0];
  const points = [
    { m: 0, v: first.observed_speed },
    ...road.points.map((p) => ({ m: p.minutes, v: p.predicted_speed })),
  ];
  const vals = points.map((p) => p.v);
  const lo = Math.floor(Math.min(...vals)) - 1,
    hi = Math.ceil(Math.max(...vals)) + 1;
  const coords = points.map((p) => ({
    ...p,
    x: 5 + (p.m * 90) / 60,
    y: 12 + (74 * (hi - p.v)) / (hi - lo),
  }));
  const line = coords.map((p) => p.x + "," + p.y).join(" ");
  const end = coords[coords.length - 1];
  return (
    <section className="panel chart">
      <div className="between">
        <h2>Speed forecast</h2>
        <small className="id">#{road.road_id}</small>
      </div>
      <h3>{road.name}</h3>
      <small>
        {road.borough} · {stamp(first.origin, live)}
      </small>
      <div className="plot">
        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="area" x2="0" y2="1">
              <stop stopColor="#756bff" stopOpacity=".32" />
              <stop offset="1" stopColor="#756bff" stopOpacity=".02" />
            </linearGradient>
          </defs>
          {[12, 37, 62, 87, 100].map((y) => (
            <path
              key={y}
              d={"M0 " + y + "H100"}
              stroke="var(--line)"
              strokeDasharray="3 4"
              vectorEffect="non-scaling-stroke"
            />
          ))}
          <polygon
            points={"5,100 " + line + " " + end.x + ",100"}
            fill="url(#area)"
          />
          <polyline
            points={line}
            stroke="var(--brand)"
            strokeWidth="3"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
            fill="none"
          />
        </svg>
        {coords.map((p) => (
          <div
            key={p.m}
            className={"point " + (min === p.m ? "chosen" : "")}
            style={{ left: p.x + "%" }}
          >
            <button
              disabled={!p.m}
              style={{ top: p.y + "%" }}
              onClick={() => choose(p.m)}
              aria-label={
                (p.m ? "Forecast +" + p.m : "Observed") + " " + p.v.toFixed(2)
              }
            >
              <b>{p.v.toFixed(2)}</b>
            </button>
            <small>{p.m ? "+" + p.m + "m" : "Observed"}</small>
          </div>
        ))}
      </div>
    </section>
  );
}
const nav = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "Roads", icon: Route },
  { label: "Saved roads", icon: Bookmark },
  { label: "Data source", icon: Database },
];
function App() {
  const { data, error, busy, retry } = useSnapshot();
  const [dark, setDark] = usePreference("ts.dark", false);
  const [saved, save] = usePreference<string[]>("ts.saved", []);
  const [compact, collapse] = useState(false);
  const [page, navigate] = useState(0);
  const [min, choose] = useState(30);
  const [query, search] = useState("");
  const [band, filter] = useState("all");
  const [id, focus] = useState("");
  const traffic = data?.traffic;
  const rows = visible(data?.segments ?? [], min);
  const listed = visible(data?.segments ?? [], min, query, band).filter(
    (x) => page !== 2 || saved.includes(x.road.road_id),
  );
  const selected = rows.find((x) => x.road.road_id === id) ?? rows[0];
  const counts = bands.map(
    (b) => rows.filter((x) => x.point.speed_band === b).length,
  );
  const mean = (field: "observed_speed" | "predicted_speed") =>
    rows.length
      ? (rows.reduce((s, x) => s + x.point[field], 0) / rows.length).toFixed(2)
      : "—";
  const pct = (n: number) => (rows.length ? (n * 100) / rows.length : 0);
  function go(index: number) {
    navigate(index);
    search("");
    filter("all");
    window.scrollTo(0, 0);
  }
  const cards = [
    {
      icon: Route,
      title: "Road segments",
      value: rows.length,
      unit: "of " + data?.total,
    },
    {
      icon: Gauge,
      title: "Avg. observed",
      value: mean("observed_speed"),
      unit: "raw speed",
    },
    {
      icon: ChartNoAxesCombined,
      title: "Avg. forecast",
      value: mean("predicted_speed"),
      unit: "+" + min + " min",
    },
    {
      icon: Activity,
      title: "Reduced or slow",
      value: counts[1] + counts[2],
      unit: counts[1] + counts[2] === 1 ? "road" : "roads",
    },
  ];
  return (
    <div
      className={"shell " + (dark ? "dark " : "") + (compact ? "compact" : "")}
    >
      <aside>
        <div className="brand">
          <img src="/mark.svg" width="36" alt="" />
          <strong>
            TrafficSense <em>AI</em>
          </strong>
        </div>
        <div className="caption">Workspace</div>
        <nav>
          {nav.map(({ label, icon: Icon }, i) => (
            <button
              key={label}
              title={label}
              aria-current={page === i ? "page" : undefined}
              onClick={() => go(i)}
            >
              <Icon />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="bottom">
          <button onClick={() => setDark(!dark)} title="Switch theme">
            {dark ? <Sun /> : <Moon />}
            <span>{dark ? "Light" : "Dark"} mode</span>
          </button>
          <div className="city">
            <MapPin />
            <span>New York City</span>
          </div>
        </div>
      </aside>
      <main>
        <header className="between">
          <div className="flex items-center gap-3">
            <button
              className="collapseNav"
              title="Toggle sidebar"
              onClick={() => collapse(!compact)}
            >
              <PanelLeft />
            </button>
            <img src="/mark.svg" className="mobile" alt="" width="28" />
            <b>TrafficSense AI</b>
            <ChevronRight className="crumb" />
            <span>{nav[page].label}</span>
          </div>
          <div className="flex items-center gap-3">
            {traffic && (
              <button
                className={"badge " + (traffic.live ? "live" : "")}
                onClick={() => go(3)}
              >
                {traffic.live ? <Radio /> : <History />}
                {traffic.live ? "Live feed" : "Historical replay"}
              </button>
            )}
            <button
              className="mobile"
              aria-label="Switch theme"
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button
              className="refresh"
              title="Refresh data"
              disabled={busy}
              onClick={retry}
            >
              <RefreshCw className={busy ? "animate-spin" : ""} />
            </button>
          </div>
        </header>
        <article>
          <div className="between heading">
            <div>
              <h1>{page === 0 ? "Traffic overview" : nav[page].label}</h1>
              <small>
                {traffic
                  ? "NYC DOT · Feed " +
                    traffic.feed_status.replaceAll("_", " ") +
                    " · " +
                    (traffic.live ? "UTC" : "Source-local times")
                  : "New York City · NYC DOT"}
              </small>
            </div>
            {page !== 3 && (
              <div className="horizons">
                {horizons.map((m) => (
                  <button
                    key={m}
                    aria-pressed={min === m}
                    onClick={() => choose(m)}
                  >
                    {m} min
                  </button>
                ))}
              </div>
            )}
          </div>
          {!data || !traffic ? (
            <section className="panel empty" role="status">
              {busy ? (
                "Loading road forecasts…"
              ) : (
                <>
                  <CircleAlert />
                  <h2>Traffic data unavailable</h2>
                  <p>{error}</p>
                  <p>Check the Module 10 API on port 8001.</p>
                  <button className="primary" onClick={retry}>
                    Retry
                  </button>
                </>
              )}
            </section>
          ) : page === 3 ? (
            <section className="panel info">
              <h2>NYC DOT · Traffic speeds</h2>
              <p>
                {traffic.live
                  ? "The worker supplied recent observations."
                  : "Showing historical forecasts. The live feed did not supply usable current forecasts."}
              </p>
              <p>
                Source check ·{" "}
                {traffic.checked_at
                  ? stamp(traffic.checked_at, true)
                  : "No timestamp available"}
              </p>
              <p>API response · {stamp(traffic.served_at, true)}</p>
              <p>
                {traffic.road_count} of {data.total} roads ·{" "}
                {traffic.items.length} forecasts
              </p>
              <p>
                Speeds use unverified raw units. Experimental speed bands
                describe predicted speeds relative to each road’s reference.
                Observation times vary by road. Replay uses the source clock
                without timezone conversion.
              </p>
              <p>Model run · {traffic.run_id}</p>
              <button className="primary" onClick={() => go(0)}>
                Back to overview
              </button>
            </section>
          ) : (
            <>
              {page === 0 && (
                <>
                  <div className="cards">
                    {cards.map(({ icon: Icon, title, value, unit }) => (
                      <div className="panel metric" key={title}>
                        <div className="flex items-center gap-2">
                          <Icon />
                          {title}
                        </div>
                        <strong>{value}</strong> <small>{unit}</small>
                      </div>
                    ))}
                  </div>
                  {selected && (
                    <div className="visuals">
                      <Chart
                        road={selected.road}
                        min={min}
                        live={traffic.live}
                        choose={choose}
                      />
                      <section className="split">
                        <div className="between">
                          <h2>Speed bands</h2>
                          <small>+{min} min</small>
                        </div>
                        <div
                          className="ring"
                          style={{
                            background:
                              "conic-gradient(#38d7b0 " +
                              pct(counts[0]) +
                              "%,#ffbd60 0 " +
                              pct(counts[0] + counts[1]) +
                              "%,#fe7185 0)",
                          }}
                        >
                          <div>
                            <strong>{rows.length}</strong>
                            {rows.length === 1 ? "road" : "roads"}
                          </div>
                        </div>
                        <div className="flex justify-between">
                          {bands.map((b, i) => (
                            <div key={b}>
                              <div>
                                <i className={b} />
                                {b}
                              </div>
                              <b>{counts[i]}</b>{" "}
                              <small>{Math.round(pct(counts[i]))}%</small>
                            </div>
                          ))}
                        </div>
                      </section>
                    </div>
                  )}
                </>
              )}
              <section className="panel tablePanel">
                <div className="between tools">
                  <h2>
                    Road forecasts <small>{listed.length}</small>
                  </h2>
                  <div className="flex gap-2">
                    <label>
                      <Search />
                      <input
                        aria-label="Search roads"
                        placeholder="Search roads or boroughs"
                        value={query}
                        onChange={(e) => search(e.target.value)}
                      />
                      {query && (
                        <button
                          aria-label="Clear search"
                          onClick={() => search("")}
                        >
                          <X />
                        </button>
                      )}
                    </label>
                    <select
                      aria-label="Speed band"
                      value={band}
                      onChange={(e) => filter(e.target.value)}
                    >
                      <option value="all">All bands</option>
                      {bands.map((b) => (
                        <option key={b}>{b}</option>
                      ))}
                    </select>
                  </div>
                </div>
                {listed.length ? (
                  <div className="scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>Road segment</th>
                          <th>Observed</th>
                          <th>+{min} min</th>
                          <th>Speed band</th>
                          <th>Save</th>
                        </tr>
                      </thead>
                      <tbody>
                        {listed.map(({ road: r, point: p }) => {
                          const active = saved.includes(r.road_id);
                          return (
                            <tr
                              key={r.road_id}
                              className={
                                page === 0 && r === selected.road
                                  ? "active"
                                  : ""
                              }
                            >
                              <td>
                                <button
                                  className="road"
                                  onClick={() => {
                                    focus(r.road_id);
                                    navigate(0);
                                    window.scrollTo(0, 0);
                                  }}
                                >
                                  {r.name}
                                  <ArrowUpRight />
                                </button>
                                <small>
                                  {r.borough} · #{r.road_id}
                                  {r.has_test_coverage
                                    ? ""
                                    : " · No test coverage"}
                                </small>
                              </td>
                              <td>
                                {p.observed_speed.toFixed(2)}
                                <small>{stamp(p.origin, traffic.live)}</small>
                              </td>
                              <td>
                                {p.predicted_speed.toFixed(2)}
                                <small>
                                  {stamp(p.target_time, traffic.live)}
                                </small>
                              </td>
                              <td>
                                <span className={"pill " + p.speed_band}>
                                  <i />
                                  {p.speed_band}
                                </span>
                              </td>
                              <td>
                                <button
                                  aria-label={"Save " + r.name}
                                  aria-pressed={active}
                                  onClick={() =>
                                    save(
                                      active
                                        ? saved.filter((s) => s !== r.road_id)
                                        : [...saved, r.road_id],
                                    )
                                  }
                                >
                                  <Bookmark
                                    fill={active ? "currentColor" : "none"}
                                  />
                                </button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="empty">
                    {page === 2 && !saved.length
                      ? "Bookmark a road in Overview to save it here."
                      : "No forecasts match this selection."}
                    <button className="primary" onClick={() => go(0)}>
                      Reset overview
                    </button>
                  </div>
                )}
              </section>
              <footer>
                Unverified raw speed units · Experimental bands · Times vary by
                road · Refreshes every minute
              </footer>
            </>
          )}
        </article>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
