// Copies the Markdown guides of the four repositories into src/content/docs.
// The page list is manifest.json.
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, posix } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const run = promisify(execFile);

const here = new URL('./', import.meta.url);
const workspace = new URL('../../', here);
export const BASE = '/docs';
export const manifest = JSON.parse(await readFile(new URL('manifest.json', here), 'utf8'));
const owner = manifest.owner;

export const pages = [
  { slug: 'philosophy', path: 'docs/philosophy.md', title: 'Philosophy', ko: '철학', repo: 'tag-ontology', branch: 'main' },
  ...manifest.groups.flatMap(g => g.pages.map(p => ({ ...p, repo: g.repo, branch: g.branch }))),
];
const routes = new Map(pages.map(p => [`${p.repo}/${p.path}`, p.slug]));

/** Turn a link written for GitHub into a site route, or an absolute GitHub URL. */
export function rewriteUrl(url, { repo, branch, path, lang }, isImage = false) {
  if (/^(#|mailto:)/.test(url)) return url;
  const [target, hash] = url.split('#');
  const anchor = hash === undefined ? '' : `#${hash}`;
  let file = `${repo}/`;
  const blob = target.match(/^https:\/\/github\.com\/([^/]+)\/([^/]+)\/blob\/[^/]+\/(.+)$/);
  if (blob && blob[1] === owner) file = `${blob[2]}/${blob[3]}`;
  else if (/^[a-z]+:/i.test(target)) return url;
  else file = `${repo}/${posix.join(posix.dirname(path), target)}`;
  // docs/ko/x.md and docs/x.md are one page in two languages.
  const slug = routes.get(file.replace(/^([^/]+\/docs\/)ko\//, '$1'));
  if (slug && !isImage) return `${BASE}/${lang === 'ko' ? 'ko/' : ''}${slug}/${anchor}`;
  if (blob) return url;
  const inRepo = file.slice(repo.length + 1);
  return isImage
    ? `https://raw.githubusercontent.com/${owner}/${repo}/${branch}/${inRepo}`
    : `https://github.com/${owner}/${repo}/blob/${branch}/${inRepo}${anchor}`;
}

/** Rewrite links outside code, and move the first heading into the frontmatter. */
export function convert(markdown, page) {
  const heading = markdown.match(/^# (.+)$/m);
  const body = markdown
    .replace(heading?.[0] ?? '', '')
    // Code matches first, so only links outside it are rewritten. A link's label may itself be code.
    .replace(/^ *(`{3,}|~{3,})[\s\S]*?^ *\1[^\n]*$|`[^`\n]+`|(!?)(\[(?:[^\[\]]|\[[^\]]*\])*\]\()([^)\s]+)/gm,
      (match, _fence, bang, label, url) => url ? bang + label + rewriteUrl(url, page, bang === '!') : match)
    // Markdown does not close bold after punctuation when a Korean particle follows, as in **설정(Settings)**을.
    // Every bold span is matched, left to right, so that a closing ** is never taken for an opening one.
    .replace(/^ *(`{3,}|~{3,})[\s\S]*?^ *\1[^\n]*$|`[^`\n]+`|\*\*(?=\S)([^*\n]+)\*\*(\p{Script=Hangul}?)/gmu,
      (match, _fence, bold, next) => next && /[^\p{L}\p{N}\s]$/u.test(bold) ? `<strong>${bold}</strong>${next}` : match)
    .trim();
  const plain = text => text.replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1').replace(/[*`>]/g, '').replace(/\s+/g, ' ').trim();
  const intro = body.split(/\n\s*\n/).map(plain).find(p => p.length > 40 && /^[\p{L}@]/u.test(p)) ?? '';
  const frontmatter = {
    title: heading ? plain(heading[1]) : page.title,
    description: intro.length > 160 ? `${intro.slice(0, 159)}…` : intro,
    editUrl: `https://github.com/${owner}/${page.repo}/edit/${page.branch}/${page.path}`,
  };
  const yaml = Object.entries(frontmatter).map(([k, v]) => `${k}: ${JSON.stringify(v)}`).join('\n');
  return { ...frontmatter, text: `---\n${yaml}\n---\n\n${body}\n` };
}

/** The published text: the sibling checkout's origin branch, or GitHub. Null when the file does not exist. */
async function source(repo, branch, path) {
  const cwd = fileURLToPath(new URL(repo, workspace));
  if (existsSync(cwd)) {
    const git = (...args) => run('git', ['-C', cwd, ...args], { maxBuffer: 1e7 }).then(r => r.stdout);
    // DOCS_BRANCH previews guides from a local branch, in the repositories that have it.
    const draft = process.env.DOCS_BRANCH;
    const ref = draft && await git('branch', '--list', draft) ? draft : `origin/${branch}`;
    return await git('ls-tree', '--name-only', ref, path) ? git('show', `${ref}:${path}`) : null;
  }
  return download(`https://raw.githubusercontent.com/${owner}/${repo}/${branch}/${path}`);
}

/** GitHub now and then answers a single file with an error, so try again before failing the build. */
export async function download(url, { get = fetch, wait = 2000, tries = 4 } = {}) {
  for (let attempt = 1; ; attempt++) {
    let problem;
    try {
      const response = await get(url, { signal: AbortSignal.timeout(20_000) });
      if (response.ok) return await response.text();
      if (response.status === 404) return null;
      problem = new Error(`${response.status} ${url}`);
    } catch (error) {
      problem = new Error(`${error.message} ${url}`);
    }
    if (attempt === tries) throw problem;
    await new Promise(resolve => setTimeout(resolve, wait * attempt));
  }
}

async function sync() {
  const out = new URL('src/content/docs/', here);
  await rm(out, { recursive: true, force: true });
  await cp(new URL('pages/', here), out, { recursive: true });
  const index = await Promise.all(pages.map(async page => {
    const [en, ko] = await Promise.all([
      source(page.repo, page.branch, page.path),
      source(page.repo, page.branch, page.path.replace(/^docs\//, 'docs/ko/')),
    ]);
    if (en === null) throw new Error(`Missing ${page.repo}/${page.path}`);
    let english;
    for (const [lang, text, path] of [['en', en, page.path], ['ko', ko, page.path.replace(/^docs\//, 'docs/ko/')]]) {
      if (text === null) continue; // Starlight shows the English page with a notice.
      const file = new URL(`${lang === 'ko' ? 'ko/' : ''}${page.slug}.md`, out);
      const converted = convert(text, { ...page, path, lang });
      english ??= converted;
      await mkdir(dirname(fileURLToPath(file)), { recursive: true });
      await writeFile(file, converted.text);
    }
    const label = manifest.groups.find(g => page.slug.startsWith(`${g.id}/`))?.repo;
    return `- [${label ? `${label}: ` : ''}${english.title}](https://${owner}.github.io${BASE}/${page.slug}/): ${english.description}`;
  }));
  await writeFile(new URL('public/llms.txt', here), `# Tag Ontology\n\n> One index for people and AI to find the right book, not a snippet.\n\n## Docs\n\n${index.join('\n')}\n`);
  console.log(`Synced ${pages.length} pages`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) await sync();
