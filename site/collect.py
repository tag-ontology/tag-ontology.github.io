"""Build the static site from public registry readings."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from urllib.request import Request, urlopen

from build_docs import build_docs

DAY = timedelta(days=1)
NPM = "https://api.npmjs.org/downloads/range/"
OBS = "https://yulei-chen.github.io/obsidian-plugin-download-stats/"
OPEN_VSX = "https://open-vsx.org/api/namhyeonko/tag-ontology"
OPEN_VSX_ANALYTICS = OPEN_VSX + "/analytics/downloads"
GALLERY = "https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery"
ROOT = Path(__file__).resolve().parent


def fetch(url, query=None):
    headers = {"User-Agent": "TagOntology-Distribution-Dashboard", "Accept": "application/json"}
    if query is not None:
        headers.update({"Accept": "application/json;api-version=7.2-preview.1", "Content-Type": "application/json"})
    request = Request(url, data=json.dumps(query).encode() if query is not None else None, headers=headers)
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a non-negative integer")
    return value


def daily_counts(payload):
    return {date.fromisoformat(row["day"]).isoformat(): count(row["downloads"]) for row in payload["downloads"]}


def npm_days(payload, registry_days):
    return {day: value for day, value in daily_counts(payload).items() if registry_days.get(day, 0) > 0}


def counter_changes(values):
    result = {}
    for day, current in values.items():
        previous = values.get((date.fromisoformat(day) - DAY).isoformat())
        if current is not None and previous is not None:
            result[day] = current - previous
    return result


def combine_counters(first, second):
    return {day: first[day] + second[day] for day in sorted(first.keys() & second.keys())}


def group_weeks(daily, today):
    sums = []
    for offset in (1, 8):
        week = [daily.get((today - DAY * i).isoformat()) for i in range(offset, offset + 7)]
        sums.append(sum(week) if None not in week else None)
    return sums


def openvsx_cumulative(payload, today):
    """Build daily cumulative counts from Open VSX's dense 52-week analytics series (excluding partial today)."""
    today_iso = today.isoformat()
    points = sorted(
        (date.fromisoformat(row["t"]).isoformat(), count(row["count"]))
        for row in payload["points"]
        if date.fromisoformat(row["t"]).isoformat() < today_iso
    )
    running = 0
    cumulative = {}
    for day, value in points:
        running += value
        cumulative[day] = running
    return cumulative


def obsidian_counts():
    payload = fetch(OBS + "data/plugins/tag-ontology.json")
    first = date.fromisoformat(payload["startDate"])
    return {(first + DAY * i).isoformat(): count(total)
            for i, total in enumerate(payload["totals"]) if total is not None}


def marketplace_installs():
    payload = fetch(GALLERY, {"filters": [{"criteria": [{"filterType": 7, "value": "namhyeonko.tag-ontology"}]}], "flags": 256})
    listing = payload["results"][0]["extensions"][0]
    value = next(row["value"] for row in listing["statistics"] if row["statisticName"] == "install")
    if type(value) is float and value.is_integer():
        value = int(value)
    return count(value)


def attempt(task):
    try:
        return task()
    except (OSError, KeyError, IndexError, StopIteration, ValueError, TypeError) as error:
        print(f"Source unavailable: {error}", flush=True)
        return None


def refresh(state, today):
    first = (today - DAY * 90).isoformat()
    url = f"{NPM}{first}:{today - DAY}"
    tasks = {
        "registry": lambda: daily_counts(fetch(url)),
        "core": lambda: fetch(f"{url}/tag-ontology"),
        "ui": lambda: fetch(f"{url}/@tag-ontology%2Fui"),
        "obsidian": obsidian_counts,
        "marketplace": marketplace_installs,
        "openvsx": lambda: count(fetch(OPEN_VSX)["downloadCount"]),
        "openvsx_history": lambda: openvsx_cumulative(fetch(OPEN_VSX_ANALYTICS), today),
    }
    with ThreadPoolExecutor() as pool:
        sources = dict(zip(tasks, pool.map(attempt, tasks.values())))
    for key in ("core", "ui"):
        sources[key] = attempt(lambda: npm_days(sources[key], sources["registry"])) if (
            sources[key] is not None and sources["registry"] is not None
        ) else None

    if all(sources[key] is None for key in tasks if key not in ("registry", "openvsx_history")):
        raise SystemExit("All metrics sources are unavailable")

    metrics = {}
    for key in tasks:
        if key in ("registry", "openvsx_history"):
            continue
        source = sources[key]
        readings = state.setdefault(key, {})
        if key == "openvsx":
            if sources["openvsx_history"] is not None:
                readings.update(sources["openvsx_history"])
            if source is not None:
                readings[today.isoformat()] = source
        elif key == "marketplace" and source is not None:
            readings[today.isoformat()] = source
        elif source is not None:
            readings.update(source)
        cutoff = (date.fromisoformat(first) - DAY).isoformat()
        retained = {day: value for day, value in readings.items() if cutoff <= day <= today.isoformat()}
        state[key] = retained
        if key in ("marketplace", "openvsx"):
            continue
        cumulative = key == "obsidian"
        daily = counter_changes(retained) if cumulative else retained
        observed = max(retained, default=None)
        metrics[key] = {
            "daily": daily,
            "cumulative": retained if cumulative else None,
            "weeks": group_weeks(daily, today),
            "total": retained.get(observed) if cumulative else None,
            "observed": observed,
            "available": source is not None,
        }

    mp_readings = state.get("marketplace", {})
    ov_readings = state.get("openvsx", {})
    vscode_combined = combine_counters(mp_readings, ov_readings)
    vscode_daily = counter_changes(vscode_combined)
    vscode_observed = max(vscode_combined, default=None)
    mp_observed = max(mp_readings, default=None)
    ov_observed = max(ov_readings, default=None)
    metrics["vscode"] = {
        "daily": vscode_daily,
        "cumulative": vscode_combined,
        "weeks": group_weeks(vscode_daily, today),
        "total": vscode_combined.get(vscode_observed),
        "observed": vscode_observed,
        "available": sources["marketplace"] is not None and sources["openvsx"] is not None,
        "breakdown": {
            "marketplace": mp_readings.get(mp_observed),
            "openvsx": ov_readings.get(ov_observed),
        },
    }
    return metrics


def stamp_asset_urls(output: Path, asset_names: tuple[str, ...]) -> None:
    """Append content-hash query strings to CSS/JS references so browsers never serve stale pairs."""
    hashes = {
        name: hashlib.sha256((output / name).read_bytes()).hexdigest()[:8]
        for name in asset_names
        if (output / name).is_file()
    }
    if not hashes:
        return
    pattern = re.compile(
        r'((?:href|src)="(?:(?:\.\./)*))(' + "|".join(re.escape(n) for n in hashes) + r')"'
    )
    for html_file in output.rglob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        updated = pattern.sub(lambda m: f'{m.group(1)}{m.group(2)}?v={hashes[m.group(2)]}"', text)
        if updated != text:
            html_file.write_text(updated, encoding="utf-8")


def build_site(output, data):
    stats = output / "stats"
    docs = output / "docs"
    assets = output / "assets"
    for directory in (stats, docs, assets):
        directory.mkdir(parents=True, exist_ok=True)
    versioned_assets = (
        "style.css",
        "landing.css",
        "landing.js",
        "docs.css",
        "dashboard.js",
        "chart-data.js",
        "locales.js",
        "locale-ui.js",
    )
    for name in ("index.html", *versioned_assets):
        shutil.copyfile(ROOT / name, output / name)
    for asset in (ROOT / "assets").iterdir():
        if asset.is_file():
            shutil.copyfile(asset, assets / asset.name)
    for doc_file in (ROOT / "docs").rglob("*"):
        if doc_file.is_file():
            destination = docs / doc_file.relative_to(ROOT / "docs")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(doc_file, destination)
    build_docs(docs)
    shutil.copyfile(ROOT / "stats" / "index.html", stats / "index.html")
    (stats / "metrics.js").write_text(f"globalThis.ontologyMetrics = {json.dumps(data)};\n", encoding="utf-8")
    stamp_asset_urls(output, versioned_assets)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--state", type=Path, default=ROOT / "dist" / "metrics.json")
    args.add_argument("--out", type=Path, default=ROOT / "dist")
    paths = args.parse_args()
    now = datetime.now(timezone.utc)
    state = json.loads(paths.state.read_text()) if paths.state.exists() else {}
    metrics = refresh(state, now.date())

    data = {"date": now.date().isoformat(), "updated": now.isoformat(timespec="minutes"), "metrics": metrics}
    build_site(paths.out, data)
    paths.state.parent.mkdir(parents=True, exist_ok=True)
    temporary = paths.state.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    temporary.replace(paths.state)


if __name__ == "__main__":
    main()
