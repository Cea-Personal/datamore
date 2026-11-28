import type { MetadataRoute } from 'next'
import { solutions } from '@data/v1'
import { products } from '@data/commercial'
import { practicalInsights } from '@data/public-insights'
import { siteUrl } from '@data/site'
export default function sitemap(): MetadataRoute.Sitemap {
  const paths = [
    '/',
    '/solutions',
    '/services',
    '/products',
    '/resources',
    '/about',
    '/trust',
    '/contact',
    '/privacy',
    '/terms',
    '/licensing',
    ...solutions.map((s) => `/solutions/${s.slug}`),
    ...products.map((p) => `/products/${p.slug}`),
    ...practicalInsights.map((g) => `/resources/${g.slug}`),
    ...['data-foundations', 'bi-analytics', 'systems-integration'].map(
      (s) => `/services/${s}`,
    ),
  ]
  return paths.map((path) => ({
    url: `${siteUrl}${path === '/' ? '' : path}`,
    lastModified: '2026-11-28',
    priority: path === '/' ? 1 : 0.7,
  }))
}
