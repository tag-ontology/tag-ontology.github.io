import assert from 'node:assert/strict';
import test from 'node:test';
import { convert, download, rewriteUrl } from './sync.mjs';

const en = { repo: 'tag-ontology', branch: 'main', path: 'docs/usage.md', lang: 'en' };
const ko = { ...en, path: 'docs/ko/usage.md', lang: 'ko' };

test('links become site routes in the same language', () => {
  assert.equal(rewriteUrl('cli.md#check', en), '/docs/core/cli/#check');
  assert.equal(rewriteUrl('../cli.md', ko), '/docs/ko/core/cli/');
  assert.equal(rewriteUrl('installation.md', ko), '/docs/ko/core/installation/');
  assert.equal(rewriteUrl('https://github.com/tag-ontology/vscode-tag-ontology/blob/main/docs/faq.md', en), '/docs/vscode/faq/');
});

test('other files point at GitHub, and outside links stay', () => {
  assert.equal(rewriteUrl('../CONTRIBUTING.md', en), 'https://github.com/tag-ontology/tag-ontology/blob/main/CONTRIBUTING.md');
  assert.equal(rewriteUrl('a.png', en, true), 'https://raw.githubusercontent.com/tag-ontology/tag-ontology/main/docs/a.png');
  assert.equal(rewriteUrl('https://example.com/a#b', en), 'https://example.com/a#b');
});

test('bold closes before a Korean particle', () => {
  const { text } = convert('# 가\n\n**설정(Settings)**을 열고 **`a`**를 누르고 **저장**합니다.\n\n```md\n**가(b)**를\n```\n', ko);
  assert.match(text, /<strong>설정\(Settings\)<\/strong>을 열고 <strong>`a`<\/strong>를 누르고 \*\*저장\*\*합니다/);
  assert.match(text, /\n\*\*가\(b\)\*\*를\n/);
});

test('bold spans next to each other keep their pairs', () => {
  const line = '**설정**·**저장**합니다 **가**(**나**) **다(d)**·**라**는 `src/**`(**마**)를';
  assert.ok(convert(`# 가\n\n${line}\n`, ko).text.includes(line));
  assert.ok(convert('# 가\n\n**가**·**나(b)**를\n', ko).text.includes('**가**·<strong>나(b)</strong>를'));
});

test('the heading becomes the title and code is left alone', () => {
  const { title, description, text } = convert('# A `b` guide\n\nSee [CLI](cli.md) for every command and its options.\n\n```md\n[x](cli.md)\n```\n\n`[y](cli.md)` [z](cli.md) [`v`](cli.md)\n', en);
  assert.equal(title, 'A b guide');
  assert.equal(description, 'See CLI for every command and its options.');
  assert.match(text, /```md\n\[x\]\(cli\.md\)\n```/);
  assert.match(text, /`\[y\]\(cli\.md\)` \[z\]\(\/docs\/core\/cli\/\) \[`v`\]\(\/docs\/core\/cli\/\)/);
  assert.doesNotMatch(text, /^# /m);
});

test('a download survives a passing error, and a missing file is not an error', async () => {
  const answers = list => async () => { const status = list.shift(); if (!status) throw new Error('offline'); return new Response('text', { status }); };
  assert.equal(await download('u', { get: answers([503, 0, 200]), wait: 0 }), 'text');
  assert.equal(await download('u', { get: answers([404]), wait: 0 }), null);
  await assert.rejects(download('u', { get: answers([503, 503]), wait: 0, tries: 2 }), /503 u/);
});
