// k6 load test: drive 500 rps sustained at /v1/check/url
import http from 'k6/http';
import { check } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const errorRate = new Rate('errors');
const latency = new Trend('latency_ms');

export const options = {
  scenarios: {
    ramp: {
      executor: 'ramping-arrival-rate',
      startRate: 50,
      timeUnit: '1s',
      preAllocatedVUs: 50,
      maxVUs: 500,
      stages: [
        { duration: '30s', target: 200 },
        { duration: '1m',  target: 500 },
        { duration: '2m',  target: 500 },
        { duration: '30s', target: 1000 },
        { duration: '1m',  target: 1000 },
        { duration: '30s', target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<200', 'p(99)<500'],
    errors: ['rate<0.01'],
  },
};

const URLS = [
  'http://paypal-secure.tk/login',
  'https://www.google.com/search?q=test',
  'https://github.com/anthropics',
  'http://192.168.1.1/admin',
  'https://docs.microsoft.com/en-us/',
  'http://amaz0n-billing.support/verify',
  'https://www.apple.com/',
  'https://stripe.com/docs',
];

export default function () {
  const url = URLS[Math.floor(Math.random() * URLS.length)];
  const res = http.post(
    __ENV.API_BASE + '/v1/check/url',
    JSON.stringify({ url }),
    { headers: { 'Content-Type': 'application/json', 'X-API-Key': __ENV.API_KEY || 'pdsk_loadtest' } },
  );
  const ok = check(res, {
    'status 200': (r) => r.status === 200,
    'has verdict': (r) => r.json('verdict') !== undefined,
  });
  errorRate.add(!ok);
  latency.add(res.timings.duration);
}
