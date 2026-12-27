# Ecosystem site

The landing page introduces the [Tag Ontology philosophy](https://github.com/tag-ontology/tag-ontology/blob/main/docs/philosophy.md) and its four surfaces (Obsidian, VS Code, Core & CLI, TOW). The documentation is built in [`docs-site/`](../docs-site/README.md). The separate `/stats/` page displays public distribution metrics.

## Preview

Run from the repository root with Python 3.9 or newer.

```sh
python3 site/collect.py
python3 -m http.server 8764 --bind 127.0.0.1 -d site/dist
```

Open [the landing page](http://127.0.0.1:8764/) and [the stats page](http://127.0.0.1:8764/stats/), or open `site/dist/index.html` directly. The build writes its data alongside the page, so the page can also be opened offline.

## Publish

The GitHub Pages URLs for `tag-ontology/tag-ontology.github.io` are [the landing page](https://tag-ontology.github.io/), [unified documentation](https://tag-ontology.github.io/docs/), and [distribution stats](https://tag-ontology.github.io/stats/).

Select **GitHub Actions** under **Settings → Pages → Build and deployment → Source**. Once the workflow is on `main`, run **Ecosystem Pages** from the Actions tab for the first deployment. The workflow also runs on site changes to `main` and daily at 11:23 UTC.

The workflow stores the most recent 90 days of readings, plus the preceding baseline, in the `pages-metrics` branch. Keep that branch to retain the VS Marketplace and Open VSX history. The public site assets are deployed separately as a Pages artifact.

- **npm** serves daily counts, while **Obsidian** gets historical cumulative counts through Obsidian Plugin Download Stats.
- **VS Marketplace and Open VSX** are sampled daily. The site shows changes between adjacent readings, so a first reading or a missed collection leaves a gap. This site reports changes to the public Marketplace install counter.
- Weekly totals use the two most recent seven-day windows through yesterday UTC. A total needs all seven daily values.

## Languages

English is the default. The language selector uses `?lang=ko` for Korean, so either language can be bookmarked. To add a language, add a locale name and its translations to `locales.js` using the English message keys. The selector discovers the new locale automatically, and `node --test site/test_dashboard.cjs` checks keys and placeholders.

The chart supports daily, weekly, and monthly groupings. In cumulative view, Obsidian and the extension stores show their reported counters. For npm, cumulative values add recorded daily downloads within the selected range.
