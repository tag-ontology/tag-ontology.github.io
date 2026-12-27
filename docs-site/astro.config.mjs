import starlight from '@astrojs/starlight';
import { defineConfig } from 'astro/config';
import { BASE, manifest, pages } from './sync.mjs';

const item = page => ({ label: page.title, translations: { ko: page.ko }, slug: page.slug });
const bySlug = slug => item(pages.find(p => p.slug === slug));

const reference = ['core/cli', 'core/decisions', 'tow/methodology', 'tow/preservation', 'tow/evaluation'];
const contributing = /\/(architecture|development)$/;
const tool = id => {
  const group = manifest.groups.find(g => g.id === id);
  return {
    label: group.title,
    collapsed: true,
    items: group.pages.filter(p => !reference.includes(p.slug) && !contributing.test(p.slug)).map(item),
  };
};

export default defineConfig({
  site: 'https://tag-ontology.github.io',
  base: BASE,
  trailingSlash: 'always',
  integrations: [starlight({
    title: 'Tag Ontology',
    logo: { src: './src/assets/icon.png' },
    favicon: '/icon.png',
    customCss: ['pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css', './src/styles/theme.css'],
    expressiveCode: {
      styleOverrides: {
        borderRadius: '14px', borderColor: 'var(--line)', codeBackground: 'var(--surface)', codeFontSize: '0.84rem',
        frames: { frameBoxShadowCssValue: 'none', editorTabBarBackground: 'var(--surface)', editorTabBarBorderBottomColor: 'var(--line)', editorActiveTabBackground: 'var(--surface)', editorActiveTabIndicatorTopColor: 'transparent', editorActiveTabIndicatorBottomColor: 'var(--sl-color-accent)', terminalBackground: 'var(--surface)', terminalTitlebarBackground: 'var(--surface)', terminalTitlebarBorderBottomColor: 'var(--line)' },
      },
    },
    defaultLocale: 'root',
    locales: { root: { label: 'English', lang: 'en' }, ko: { label: '한국어', lang: 'ko' } },
    routeMiddleware: './src/route-data.ts',
    // Dark first, like the landing page. Links from before each language had its own address used ?lang=ko.
    head: [{ tag: 'script', content: `if (localStorage.getItem('starlight-theme') === null) localStorage.setItem('starlight-theme', 'dark');` }, { tag: 'script', content: `if (new URLSearchParams(location.search).get('lang') === 'ko' && !location.pathname.startsWith('${BASE}/ko/')) location.replace(location.pathname.replace('${BASE}/', '${BASE}/ko/') + location.hash);` }],
    components: { SocialIcons: './src/components/SiteLinks.astro' },
    sidebar: [
      {
        label: 'Start here', translations: { ko: '시작하기' },
        items: [
          { label: 'Overview', translations: { ko: '소개' }, slug: 'index' },
          { label: 'Quick start', translations: { ko: '5분 시작' }, slug: 'quick-start' },
          bySlug('philosophy'),
        ],
      },
      { label: 'Tools', translations: { ko: '도구별 안내' }, items: ['obsidian', 'vscode', 'tow', 'core'].map(tool) },
      { label: 'Reference', translations: { ko: '레퍼런스' }, items: reference.map(bySlug) },
      {
        label: 'Contributing', translations: { ko: '기여하기' },
        items: manifest.groups.map(g => ({
          label: g.title, collapsed: true, items: g.pages.filter(p => contributing.test(p.slug)).map(item),
        })),
      },
    ],
  })],
});
