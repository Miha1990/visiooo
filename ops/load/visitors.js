import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate, Counter } from 'k6/metrics';

const base = (__ENV.BASE_URL || '').replace(/\/$/, '');
const paths = (__ENV.CARD_PATHS || '').split(',').filter(Boolean);
if (!/^https?:\/\/[^/]+$/.test(base) || !paths.length || paths.some(p => !/^\/c\/[A-Za-z0-9_-]+$/.test(p))) {
  throw new Error('Set BASE_URL to the origin and CARD_PATHS to comma-separated public /c/<id> paths.');
}
const profile = __ENV.PROFILE || 'visitors';
if (!['smoke', 'visitors', 'burst'].includes(profile)) throw new Error('Unknown PROFILE');
const pageTime = new Trend('card_html_ms', true);
const visitTime = new Trend('card_visit_ms', true);
const pageFailed = new Rate('card_failed');
const imageRequests = new Counter('private_image_requests');
export const options = {
  scenarios: profile === 'smoke' ? {
    visitors: { executor: 'constant-vus', vus: 10, duration: '30s' },
  } : profile === 'burst' ? {
    burst: { executor: 'shared-iterations', vus: 1000, iterations: 1000, maxDuration: '2m' },
  } : {
    visitors: { executor: 'ramping-vus', startVUs: 0, stages: [
      { duration: '30s', target: 100 }, { duration: '30s', target: 250 },
      { duration: '30s', target: 500 }, { duration: '30s', target: 1000 },
      { duration: '3m', target: 1000 }, { duration: '15s', target: 0 },
    ], gracefulRampDown: '30s' },
  },
  thresholds: {
    card_failed: ['rate<0.01'], http_req_failed: ['rate<0.01'],
    card_html_ms: ['p(95)<1000'], card_visit_ms: ['p(95)<3000'], checks: ['rate>0.99'],
  },
  batch: 6, batchPerHost: 6,
  userAgent: 'VisioooCapacityVisitor/1.0',
};
// Each VU has its own cache, like a visitor's browser. Private files remain uncached.
const seen = new Set();
export default function () {
  const path = paths[(__VU + __ITER) % paths.length];
  const started = Date.now();
  const page = http.get(base + path, { tags: { name: '/c/:id', kind: 'html' }, timeout: '15s' });
  pageTime.add(page.timings.duration);
  const valid = check(page, { 'published card': r => r.status === 200 && r.body.includes('contact-card') });
  pageFailed.add(!valid);
  if (valid) {
    const document = page.html();
    const resources = new Set();
    document.find('script[src], img[src], link[rel="stylesheet"][href]').each((_, element) => {
        const attrs = element.attributes();
        const value = attrs.src?.value || attrs.href?.value;
        if (value && (/^\/static\//.test(value) || /^\/button-icons\//.test(value) || /^\/c\/[^/]+\/(assets|icon-assets)\//.test(value))) resources.add(value);
    });
    const requests = [];
    for (const resource of resources) {
      const immutable = resource.startsWith('/static/') || resource.startsWith('/button-icons/');
      if (immutable && seen.has(resource)) continue;
      seen.add(resource);
      if (!immutable) imageRequests.add(1);
      requests.push(['GET', base + resource, null, { tags: { name: immutable ? '/static/:asset' : '/c/:id/assets/:asset', kind: 'asset' }, timeout: '15s' }]);
    }
    if (requests.length) http.batch(requests).forEach(r => check(r, { 'asset available': r => r.status === 200 }));
  }
  visitTime.add(Date.now() - started);
  if (profile !== 'burst') sleep(10 + Math.random() * 20);
}
