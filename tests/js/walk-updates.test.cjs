const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');

function fixture() {
  const calls = [], toasts = [];
  const el = (tag, cls, text) => ({tag, cls, text, style: {}, children: [], appendChild(node) {this.children.push(node);}});
  const W = {state: {data: {lang: 'en'}}, urls: {updates: 'list', updatesRead: 'read'}, app: {route: 'walk', go(route) {this.route = route;}},
    el, tx: (key, data) => key + (data ? ':' + data.count : ''), render() {}, toast(text) {toasts.push(text);},
    button(cls, text, run) {return Object.assign(el('button', cls, text), {run});},
    post(url, body) {return new Promise(resolve => calls.push({url, body, resolve}));}};
  vm.runInNewContext(fs.readFileSync('src/web/static/walk-updates.js', 'utf8'), {window: {DecimusWalk: W}, Intl});
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const root = () => el('main');
  async function load(sameText = false) {
    W.updates.ensure();
    calls[0].resolve({ok: true, body: {unread: 1, items: [{id: 'synthetic', title: 'Title', summary: sameText ? 'Detail' : 'Summary', detail: 'Detail', unread: true}]}});
    await settle();
  }
  return {W, calls, toasts, root, settle, load};
}

test('entry fetches once; opening update details does not mark a receipt', async () => {
  const f = fixture(); await f.load(); f.W.updates.ensure();
  assert.equal(f.calls.length, 1);
  const banner = f.W.updates.banner(); assert.match(banner.text, /unread:1/);
  banner.run(); assert.equal(f.W.app.route, 'updates');
  const root = f.root(); f.W.updates.screen(root);
  assert.equal(root.children[0].tag, 'details');
  assert.equal(f.calls.length, 1);
  root.children[0].children[3].run();
  assert.equal(f.calls[1].url, 'read');
  assert.equal(f.calls[1].body.release_id, 'synthetic');
  f.calls[1].resolve({ok: true, body: {ok: true}}); await f.settle();
  f.W.app.route = 'walk'; assert.equal(f.W.updates.banner(), null);
});

test('identical release summary and details appear once and can still be marked read', async () => {
  const f = fixture(); await f.load(true);
  const root = f.root(); f.W.updates.screen(root);
  const card = root.children[0];
  assert.equal(card.children.filter(node => node.tag === 'p' && node.text === 'Detail').length, 1);
  card.children[card.children.length - 1].run();
  assert.equal(f.calls[1].body.release_id, 'synthetic');
});

test('failed receipt stays unread and can be retried', async () => {
  const f = fixture(); await f.load();
  const root = f.root(); f.W.updates.screen(root);
  const button = root.children[0].children[3]; button.run();
  f.calls[1].resolve({ok: false, body: {ok: false}}); await f.settle();
  assert.equal(button.disabled, false);
  assert.match(f.W.updates.banner().text, /unread:1/);
  assert.match(f.toasts[0], /read_failed/);
});

test('unavailable updates offer retry and keep the active walk route', async () => {
  const f = fixture(); f.W.updates.ensure();
  f.calls[0].resolve({ok: false}); await f.settle();
  assert.equal(f.W.app.route, 'walk');
  assert.match(f.W.updates.banner().text, /unavailable/);
  const root = f.root(); f.W.updates.screen(root); root.children[1].run();
  assert.equal(f.calls.length, 2);
});
