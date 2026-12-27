# Docs site

The `/docs/` pages, built with [Starlight](https://starlight.astro.build/) and published by `.github/workflows/pages.yml`.

The guides stay in their own repositories. `sync.mjs` copies the pages listed in `manifest.json` as published on `main`: from `origin/main` of the sibling checkouts (run `git fetch` there first), or from GitHub when there are none. Only the overview and the quick start live here, in `pages/`.

Requires Node.js 22.23.4 or later.

```sh
npm ci
npm test
npm run build
npm run check     # links and anchors in the built pages
DOCS_BRANCH=my-branch npm run build   # preview unpublished guides
npm run preview   # http://localhost:4321/docs/ (stop with: npx astro preview stop)
```

To add a guide, add it to its repository and list it in `manifest.json`. A Korean edition in that repository's `docs/ko/` is picked up by itself; without one, the Korean site shows the English page with a notice.
