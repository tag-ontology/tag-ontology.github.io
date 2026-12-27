import { defineRouteMiddleware } from '@astrojs/starlight/route-data';

// The landing and stats pages read their language from ?lang=, so the sidebar links to them carry it.
export const onRequest = defineRouteMiddleware(({ locals }) => {
  const { locale, sidebar } = locals.starlightRoute;
  if (locale !== 'ko') return;
  for (const group of sidebar) {
    if (group.type !== 'group') continue;
    for (const entry of group.entries) {
      if (entry.type === 'link' && /^https:\/\/tag-ontology\.github\.io\/(stats\/)?$/.test(entry.href)) entry.href += '?lang=ko';
    }
  }
});
