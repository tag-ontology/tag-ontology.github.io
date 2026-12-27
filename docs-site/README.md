# Docs site prototype

The `/docs/` pages built with [Starlight](https://starlight.astro.build/). This is a prototype: `.github/workflows/pages.yml` still publishes the pages built by `site/build_docs.py`.

The guides stay in their own repositories. `sync.mjs` copies the pages listed in `site/docs-manifest.json` as published on `main`: from `origin/main` of the sibling checkouts (run `git fetch` there first), or from GitHub when there are none. Only the overview and the quick start live here, in `pages/`.

Requires Node.js 22.23.4 or later.

```sh
npm ci
npm test
npm run build
npm run check     # links and anchors in the built pages
DOCS_BRANCH=my-branch npm run build   # preview unpublished guides
npm run preview   # http://localhost:4321/docs/ (stop with: npx astro preview stop)
```
