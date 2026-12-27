// Fails when a built page links to a missing page or anchor of this site.
import { glob, readFile } from 'node:fs/promises';

const dist = new URL('./dist/', import.meta.url);
const pages = new Map();
for await (const file of glob('**/*.html', { cwd: dist })) {
  const html = await readFile(new URL(file, dist), 'utf8');
  pages.set(`/docs/${file.replace(/index\.html$/, '')}`, {
    ids: new Set([...html.matchAll(/\sid="([^"]*)"/g)].map(m => m[1])),
    links: [...html.matchAll(/<a\s[^>]*?href="([^"]*)"/g)].map(m => m[1].replaceAll('&amp;', '&')),
  });
}
const broken = new Set();
let checked = 0;
for (const [page, { links }] of pages) for (const link of links) {
  const url = new URL(link, `https://site${page}`);
  if (url.host !== 'site' || !url.pathname.startsWith('/docs/')) continue;
  checked++;
  const target = pages.get(url.pathname);
  if (!target || (url.hash && !target.ids.has(decodeURIComponent(url.hash.slice(1))))) broken.add(`${page} -> ${decodeURI(link)}`);
}
console.log(`${pages.size} pages, ${checked} links, ${broken.size} broken`);
if (broken.size || !pages.size) { console.log([...broken].join('\n')); process.exit(1); }
