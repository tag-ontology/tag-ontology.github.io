import { defineRouteMiddleware } from '@astrojs/starlight/route-data';

// The site name leads to the landing page, which reads its language from ?lang=.
export const onRequest = defineRouteMiddleware(({ locals }) => {
  const route = locals.starlightRoute;
  route.siteTitleHref = `https://tag-ontology.github.io/${route.locale === 'ko' ? '?lang=ko' : ''}`;
});
