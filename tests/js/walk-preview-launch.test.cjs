const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../../src/web/static/walk-app.js'), 'utf8');
class Node {
  constructor(tag) { this.tag = tag; this.children = []; }
  appendChild(node) { this.children.push(node); return node; }
  setAttribute(key, value) { this[key] = value; }
}
function fixture({ member = true, telegram = true, active = false, defaultNew = false } = {}) {
  const native = [], navigated = [], requests = [];
  const W = {
    tg: telegram ? { openLink: url => native.push(url) } : null,
    state: { data: { app: { preview: member, preview_default: defaultNew }, lang: 'en', texts: {},
      state: active ? 'active' : 'none', run_id: 'confirmed-run', unit: 'Test-1' } },
    urls: { app: '/tg/walk/app', start: '/tg/walk/start' }, supports: () => false,
    el: (tag) => new Node(tag),
    button: (_cls, text, click) => Object.assign(new Node('button'), { text, click }),
    tx: key => key, render: () => {}, apply: body => { W.state.data = body; },
    post: async (url, body) => { requests.push({url, body}); return {ok:true, body: url.includes('start') ? {state:'none'} : {url:'/tg/walk/visual/app/current?lang=en'}}; },
    haptic: () => {}, toast: () => {},
  };
  vm.runInNewContext(source, {URL, window: { DecimusWalk: W, scrollTo: () => {},
    location: {href:'https://product.example/tg/walk',origin:'https://product.example',assign:url=>navigated.push(url)} }});
  W.app.route = 'home';
  return { W, native, navigated, requests };
}
for (const telegram of [true, false]) test(`preview stays in the mini app (Telegram=${telegram})`, async () => {
  const {W,native,navigated}=fixture({telegram});
  W.app.previewButton().click(); await new Promise(resolve=>setImmediate(resolve));
  assert.equal(native.length,0); assert.equal(navigated.length,0);
  assert.equal(W.app.route,'preview');
  const root=new Node('main'); W.app.render(root);
  const frame=root.children.find(n=>n.tag==='iframe');
  assert.equal(frame.src,'https://product.example/tg/walk/visual/app/current?lang=en');
  assert.equal(frame.sandbox.includes('allow-popups'),false);
  assert.equal(frame.sandbox.includes('allow-modals'),true);
  W.app.returnFromPreview(); assert.equal(W.app.route,'home');
});
test('unauthorized user has no preview button',()=>assert.equal(fixture({member:false}).W.app.previewButton(),null));
test('cancel requires confirmation and sends the displayed run identity', async()=>{
  const {W,requests}=fixture({active:true});
  W.app.cancelButton().click(); assert.equal(requests.length,0);
  let root=new Node('main'); W.app.render(root);
  const box=root.children.find(n=>n.role==='alertdialog');
  box.children.find(n=>n.text==='walk.start.keep').click();
  assert.equal(W.app.route,'home'); assert.equal(requests.length,0);
  W.app.cancelButton().click(); root=new Node('main'); W.app.render(root);
  root.children.find(n=>n.role==='alertdialog').children.find(n=>n.text==='walk.app.cancel.confirm').click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests[0].body.run_id,'confirmed-run');
  assert.equal(W.state.data.state,'none'); assert.equal(W.app.route,'home');
});

for (const active of [false, true]) test(`new interface is the initial screen; old interface retains active state (${active})`, () => {
  const {W,native,navigated}=fixture({active, defaultNew:true});
  W.app.route=null; W.app.start();
  assert.equal(W.app.route,'preview');
  assert.equal(W.app.previewUrl,'https://product.example/tg/walk/visual/app/current?lang=en');
  assert.equal(native.length,0); assert.equal(navigated.length,0);
  const root=new Node('main'); W.app.render(root);
  assert.equal(root.children.filter(n=>n.tag==='iframe').length,1);
  W.app.returnFromPreview();
  assert.equal(W.app.route,active?'walk':'home');
  assert.equal(W.state.data.run_id,'confirmed-run');
  W.app.start(); assert.equal(W.app.route,active?'walk':'home');
});
test('unavailable new UI leaves the original initial screen',()=>{
  const {W}=fixture({member:false}); W.app.route=null; W.app.start();
  assert.equal(W.app.route,'home');
});

for (const active of [false, true]) test(`HQ preview button keeps classic entry (${active})`,()=>{
  const {W}=fixture({active}); W.app.route=null; W.app.start();
  assert.equal(W.app.route,active?'walk':'home');
  assert.ok(W.app.previewButton());
});

test('manual measurement opens the current checklist item in the selected physical zone', async()=>{
  const {W}=fixture({active:true}); const opened=[],menus=[];
  const data={...W.state.data,items:[{code:'INFO1',label:'Equipment 1',q:'Oven setting',measure:true,zones:['kitchen']}],zones:[{code:'kitchen',title:'Kitchen'}]};
  W.urls.data='/data'; W.post=async()=>({ok:true,body:data});
  W.menu={open:opts=>menus.push(opts)}; W.sheet={open:opts=>opened.push(opts)};
  await W.app.openNative('measurements:kitchen');
  assert.equal(menus.length,1); assert.equal(menus[0].options[0].value,'INFO1');
  menus[0].onPick('INFO1');
  assert.equal(opened.length,1); assert.equal(opened[0].mode,'measure');
  assert.equal(opened[0].zone,'kitchen'); assert.equal(opened[0].code,'INFO1');
  assert.equal(W.state.data.run_id,'confirmed-run');
});
