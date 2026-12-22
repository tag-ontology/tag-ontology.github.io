"use strict";

function daysThrough(end, duration) {
  const date = new Date(`${end}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - duration);
  return Array.from({ length: duration }, () => {
    const day = date.toISOString().slice(0, 10);
    date.setUTCDate(date.getUTCDate() + 1);
    return day;
  });
}

function weekStart(day) {
  const date = new Date(`${day}T00:00:00Z`);
  const offset = (date.getUTCDay() + 6) % 7;
  date.setUTCDate(date.getUTCDate() - offset);
  return date.toISOString().slice(0, 10);
}

globalThis.metricBuckets = function (readings, end, duration, grouping, cumulative) {
  const buckets = new Map();
  for (const day of daysThrough(end, duration)) {
    const key = grouping === "weekly" ? weekStart(day) : grouping === "monthly" ? day.slice(0, 7) : day;
    const range = buckets.get(key) ?? { first: day, value: cumulative ? null : 0 };
    const reading = readings[day] ?? null;
    range.last = day;
    range.value = cumulative ? reading : (range.value == null || reading == null ? null : range.value + reading);
    buckets.set(key, range);
  }
  return [...buckets.values()];
};

globalThis.periodCumulative = function (daily, end, duration) {
  const cumulative = {};
  let total = 0;
  for (const day of daysThrough(end, duration)) {
    if (daily[day] == null) continue;
    total += daily[day];
    cumulative[day] = total;
  }
  return cumulative;
};

globalThis.combineDaily = function (first, second) {
  const combined = {};
  for (const [day, value] of Object.entries(first || {})) {
    if (value != null && second && second[day] != null) {
      combined[day] = value + second[day];
    }
  }
  return combined;
};
