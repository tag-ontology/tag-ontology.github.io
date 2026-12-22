const assert = require("node:assert/strict");
const { test } = require("node:test");

require("./chart-data.js");
require("./locales.js");

test("weekly data preserves valid zeros and leaves incomplete buckets empty", () => {
  const readings = { "2026-12-19": 0, "2026-12-20": 5, "2026-12-21": 9 };
  assert.deepEqual(globalThis.metricBuckets(readings, "2026-12-23", 4, "weekly", false), [
    { first: "2026-12-19", last: "2026-12-20", value: 5 },
    { first: "2026-12-21", last: "2026-12-22", value: null },
  ]);
});

test("monthly cumulative data uses the final reading of each period", () => {
  const readings = { "2026-11-30": 17, "2026-12-01": 21, "2026-12-02": 33 };
  assert.deepEqual(globalThis.metricBuckets(readings, "2026-12-03", 3, "monthly", true), [
    { first: "2026-11-30", last: "2026-11-30", value: 17 },
    { first: "2026-12-01", last: "2026-12-02", value: 33 },
  ]);
});

test("every locale translates the English message keys", () => {
  const locales = globalThis.siteLocales;
  assert.ok(locales.en && locales.ko);
  for (const { name, messages } of Object.values(locales)) {
    assert.ok(name);
    assert.deepEqual(Object.keys(messages).sort(), Object.keys(locales.en.messages).sort());
    for (const [id, value] of Object.entries(messages)) {
      assert.ok(value.trim(), id);
      const placeholders = (text) => (text.match(/\{\w+\}/g) || []).sort();
      assert.deepEqual(placeholders(value), placeholders(locales.en.messages[id]), id);
    }
  }
});

test("period cumulative values sum observed npm counts and leave gaps visible", () => {
  const readings = { "2026-12-19": 900, "2026-12-20": 3, "2026-12-22": 5 };
  assert.deepEqual(
    globalThis.periodCumulative(readings, "2026-12-23", 3),
    { "2026-12-20": 3, "2026-12-22": 8 },
  );
});

test("combineDaily sums overlapping days across npm packages without fabricating missing days", () => {
  assert.deepEqual(
    globalThis.combineDaily(
      { "2026-12-19": 12, "2026-12-20": 508, "2026-12-21": 40 },
      { "2026-12-19": 15, "2026-12-20": 458 },
    ),
    { "2026-12-19": 27, "2026-12-20": 966 },
  );
});

test("landing, docs, manifest, and stats markup use defined translation keys", () => {
  const { readFileSync } = require("node:fs");
  const { join } = require("node:path");
  for (const page of ["index.html", "docs/index.html", "docs/philosophy/index.html", "stats/index.html"]) {
    const html = readFileSync(join(__dirname, page), "utf8");
    for (const [, key] of html.matchAll(/data-(?:text|label|title|description|alt)="([^"]+)"/g)) {
      assert.ok(Object.hasOwn(globalThis.siteLocales.en.messages, key), `${page}: ${key}`);
    }
  }
  const manifest = JSON.parse(readFileSync(join(__dirname, "docs-manifest.json"), "utf8"));
  for (const group of manifest.groups) {
    assert.ok(Object.hasOwn(globalThis.siteLocales.en.messages, group.titleKey), group.titleKey);
    for (const page of group.pages) {
      assert.ok(Object.hasOwn(globalThis.siteLocales.en.messages, page.titleKey), page.titleKey);
    }
  }
});
