const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../../src/web/static/walk-app.js'), 'utf8');

function fixture({ member = true, telegram = true } = {}) {
  const native = [], navigated = [];
  const W = {
    tg: telegram ? { openLink: url => native.push(url) } : null,
    state: { data: { app: { preview: member }, lang: 'en' } },
    urls: { app: '/tg/walk/app' },
    supports: () => false,
    button: (_cls, _text, click) => ({ click }),
    tx: key => key,
    post: async () => ({ ok: true, body: { url: 'https://preview.example/preview#ticket=one-use' } }),
    haptic: () => {}, toast: () => {},
  };
  vm.runInNewContext(source, { window: { DecimusWalk: W, location: { assign: url => navigated.push(url) } } });
  return { W, native, navigated };
}

test('Telegram opens the preview through its normal link API, outside the web-client iframe', async () => {
  const { W, native, navigated } = fixture();
  W.app.previewButton().click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(native.length, 1);
  assert.equal(navigated.length, 0);
});

test('ordinary browser fallback still opens the new interface', async () => {
  const { W, native, navigated } = fixture({ telegram: false });
  W.app.previewButton().click();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(native.length, 0);
  assert.equal(navigated.length, 1);
});

test('the partner interface has no preview button', () => {
  assert.equal(fixture({ member: false }).W.app.previewButton(), null);
});
