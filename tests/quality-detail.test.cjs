const { test } = require('node:test');
const assert = require('node:assert/strict');
const { controller, selectedKey } = require('../src/web/static/quality-detail.js');

test('late response or failure cannot overwrite a newer selection', async () => {
  const requests = [], rendered = [], failed = [];
  const select = controller({
    display: key => ({ isConnected: true, key }),
    load: () => new Promise((resolve, reject) => requests.push({ resolve, reject })),
    render: (target, data, key) => rendered.push(key),
    error: (target, key) => failed.push(key),
  });
  const first = select('lko'), second = select('maps');
  requests[1].resolve({}); await second;
  requests[0].reject(new Error('old request')); await first;
  assert.deepEqual(rendered, ['maps']); assert.deepEqual(failed, []);
  const third = select('rs'); requests[2].reject(new Error('offline')); await third;
  assert.deepEqual(failed, ['rs']);
});

test('detached page cannot receive a pending result', async () => {
  const target = { isConnected: true }; let resolve;
  const select = controller({ display: () => target, load: () => new Promise(r => { resolve = r; }),
    render: () => assert.fail('detached render'), error: () => assert.fail('detached error') });
  const done = select('maps'); target.isConnected = false; resolve({}); await done;
});

test('URL, legacy hash and back/forward select only available indicators', () => {
  const keys = ['lko', 'rs', 'maps'];
  const urls = ['https://test/quality', 'https://test/quality?metric=rs',
    'https://test/quality?metric=lko&source=maps', 'https://test/quality#metric-rs'];
  assert.deepEqual([...urls, ...urls.slice().reverse()].map(u => selectedKey(new URL(u), keys)),
    ['lko', 'rs', 'maps', 'rs', 'rs', 'maps', 'rs', 'lko']);
  assert.equal(selectedKey(new URL('https://test/quality#metric-audit'), keys), 'lko');
  assert.equal(selectedKey(new URL(urls[2]), keys), selectedKey(new URL(urls[2]), keys));
});
