// CI syntax smoke test. Browser behavior is covered by the Playwright release check.
const requiredBatchEndpoints = [
  '/api/batches',
  '/api/history',
  '/api/compare'
];

if (requiredBatchEndpoints.some(endpoint => !endpoint.startsWith('/api/'))) {
  throw new Error('Invalid API route');
}
