const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

function createLayout(lang = "en") {
  const script = fs.readFileSync(path.join(__dirname, "public/remap.js"), "utf8");
  return vm.runInNewContext(script + "\nlayout", { document: { documentElement: { lang } } });
}
const center = [128, 128, 128, 128];

test("all physical inputs have a unique identity and a usable factory mapping", () => {
  for (const lang of ["cs", "en"]) {
    const l = createLayout(lang);
    assert.equal(new Set(l.keys).size, 29);
    assert.equal(l.src.length, 29);
    assert.equal(l.names.length, 28);
    assert.deepEqual([...l.defaults], [
      0,1,2,3,4,5,6,7,8,9,10,11,12,13,19,15,16,17,18,1,2,20,21,22,23,24,25,26,27,
    ]);
    for (const input of l.keys.slice(0,21)) {
      const expected = {padleft: "ls", padright: "rs"}[input] ?? input;
      assert.deepEqual([...l.translate([input], center).buttons], input === "mute" ? [] : [expected]);
    }
  }
});

test("swaps resolve once, duplicate destinations merge, off and reset work", () => {
  const l = createLayout();
  const mapping = l.defaults.slice();
  mapping[9] = 10;
  mapping[10] = mapping[11] = 9;
  mapping[12] = 14;
  l.update({mapping});
  assert.deepEqual([...l.translate(["circle"], center).buttons], ["cross"]);
  assert.deepEqual([...l.translate(["cross", "triangle", "square"], center).buttons], ["circle"]);
  l.update({mapping: l.defaults.slice()});
  assert.deepEqual([...l.translate(["circle"], center).buttons], ["circle"]);
});

test("stick directions cancel and digital thresholds agree with the bridge", () => {
  const l = createLayout();
  const mapping = l.defaults.slice();
  mapping[9] = 24;
  mapping[10] = 26;
  mapping[22] = 13;
  l.update({mapping});
  assert.equal(l.translate(["circle"], center).sticks[3], 0);
  assert.equal(l.translate(["cross"], center).sticks[3], 255);
  assert.deepEqual([...l.translate(["circle", "cross"], center).sticks], center);
  for (const x of [128, 191, 192, 255]) {
    const result = l.translate([], [x, 128, 128, 128]);
    assert.equal(result.buttons.has("ps"), x >= 192);
    assert.equal(result.sticks[0], 128);
  }
  assert.equal(l.translate(["up", "down"], center).buttons.size, 0);
});
