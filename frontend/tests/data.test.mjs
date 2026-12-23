import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join, visible, stamp } from "../src/data.ts";
const sample = () =>
  JSON.parse(readFileSync(new URL("./pilot.json", import.meta.url), "utf8"));
const { segments } = join(...sample());
test("joins the replay catalog by road id", () => {
  const [roads, t] = sample();
  roads.items.reverse();
  assert.equal(
    join(roads, t).segments[0].points[0].road_id,
    roads.items[0].road_id,
  );
});
test("one point per road for each horizon", () => {
  for (const m of [15, 30, 60]) {
    const rows = visible(segments, m);
    assert.equal(rows.length, 2);
    assert.ok(rows.every((r) => r.point.minutes === m));
  }
});
test("search handles road id, borough and name", () => {
  for (const q of [" 4456496 ", "bronX", "QUEENS"])
    assert.equal(visible(segments, 15, q).length, 1);
  assert.equal(visible(segments, 15, "absent").length, 0);
  assert.equal(visible(segments, 15, "TOLL").length, 2);
});
test("filters use the current horizon", () => {
  assert.equal(visible(segments, 15, "", "reduced").length, 0);
  assert.equal(visible(segments, 30, "", "reduced").length, 1);
});
test("replay preserves source hours", () =>
  assert.match(stamp(segments[0].points[0].origin, false), /11:00 local/));
test("partial forecasts omit unavailable horizons", () => {
  const [r, t] = sample();
  t.items.shift();
  assert.equal(visible(join(r, t).segments, 15).length, 1);
});
for (const [reason, change] of Object.entries({
  "mixed model runs": (t) => (t.run_id = ""),
  "contradictory live flag": (t) => (t.live = true),
  "duplicate forecast": (t) => t.items.push(t.items[0]),
  "unknown road": (t) => (t.items[0].road_id = ""),
  "invalid speed": (t) => (t.items[0].predicted_speed = null),
  "invalid target": (t) => (t.items[0].target_time = t.items[0].origin),
})) {
  test("rejects " + reason, () => {
    const [r, t] = sample();
    change(t);
    assert.throws(() => join(r, t));
  });
}
