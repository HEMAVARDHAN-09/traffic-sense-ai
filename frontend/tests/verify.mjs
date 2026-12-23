import { join, visible, horizons } from "../src/data.ts";
async function get(path) {
  const res = await fetch("http://127.0.0.1:8001" + path, {
    signal: AbortSignal.timeout(15000),
  });
  if (!res.ok)
    throw Error(
      path +
        " returned HTTP " +
        res.status +
        ". Start backend.api.current:app on port 8001.",
    );
  return res.json();
}
try {
  const { traffic, segments, total } = join(
    ...(await Promise.all([get("/roads"), get("/traffic")])),
  );
  console.log("Source", traffic.source, "Feed", traffic.feed_status);
  console.log("Catalog roads", total, "Forecasts", traffic.items.length);
  for (const h of horizons) {
    const count = visible(segments, h).length;
    console.log(h, "min roads", count);
    if (!traffic.live && count !== total)
      throw Error("Missing historical forecasts");
  }
  if (!segments.length) throw Error("No roads with forecasts");
  console.log("API contract passed");
} catch (e) {
  console.error(e.message);
  process.exitCode = 1;
}
