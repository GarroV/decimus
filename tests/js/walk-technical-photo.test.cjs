const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(require('node:path').join(__dirname, '../../src/web/static/walk-technical.js'), 'utf8');

class Node {
  constructor(tag, text) { this.tag = tag; this.text = text; this.children = []; }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute() {}
  addEventListener() {}
}
const all = node => [node, ...node.children.flatMap(all)];
const tick = () => new Promise(resolve => setImmediate(resolve));

function fixture(kind = 'info') {
  let mounted = [];
  const views = {}, revoked = new Set();
  const opened = [], calls = [], check = {id:'focus-1', zone:'hot', zones:['hot'], item_codes:['oven'],
    title:'Oven', kind, requires_photo:true, required:true, status:'pending'};
  const W = {
    state:{data:{run_id:'run-1', revision:'rev-1', zones:[{code:'hot',title:'Kitchen'}], items:[],
      technical:{enabled:true,checks:[check],total:1,checked:0,required_pending:1}}},
    sheet:{open:options=>opened.push(options)}, urls:{technical:'/technical'}, tx:key=>key,
    el:(tag,_class,text)=>new Node(tag,text), button:(_class,text,click)=>Object.assign(new Node('button',text),{click}),
    render:()=>{render();}, haptic:()=>{}, toast:()=>{}, app:{go:()=>{}},
    photo:{compress:async file=>file, upload:async (_file,run)=>{calls.push({upload:run}); return 'own-photo';},
      remember:(ref,url)=>{views[ref]=url;}, thumb:p=>Object.assign(new Node('img'),{src:p.url||views[p.ref]||'/server/photo/'+p.ref}),
      picker:(title,select)=>Object.assign(new Node('picker',title),{select})},
    post:async (url,body)=>{calls.push({url,body}); check.photos=body.photos; check.status=body.status;
      return {ok:true,body:W.state.data};}, apply:()=>{},
  };
  vm.runInNewContext(source,{window:{DecimusWalk:W},document:{documentElement:{classList:{remove:()=>{}}},removeEventListener:()=>{}},URL:{createObjectURL:()=> 'blob:local',revokeObjectURL:url=>{revoked.add(url);}}});
  function render() {const root=new Node('main'); W.technical.render(root); mounted=all(root); return mounted;}
  return {W,calls,opened,render,revoked,get mounted(){return mounted;}};
}

test('full-page capture saves after upload without a second user action or manual rerender',async()=>{
  const f=fixture();
  f.render().find(n=>n.tag==='picker').select([{name:'condition.jpg'}]);
  await tick(); await tick();
  assert.equal(f.calls.filter(c=>c.url==='/technical').length,1);
  assert.equal(f.calls[1].body.status,'recorded');
  assert.equal(f.mounted.some(n=>n.text==='walk.technical.capture_save'),false);
  assert.ok(f.mounted.some(n=>n.tag==='img'));
});

for (const kind of ['info','violation']) test(`required condition photo saves without recognition (${kind})`,async()=>{
  const {calls,render,revoked}=fixture(kind);
  let nodes=render();
  assert.equal(nodes.some(n=>n.text==='walk.technical.capture_save'),false);
  assert.equal(nodes.some(n=>n.text==='walk.technical.ok'),false);
  nodes.find(n=>n.tag==='picker').select([{name:'working-oven.jpg'}]);
  await tick(); await tick(); nodes=render();
  assert.equal(calls.length,2);
  assert.equal(calls[0].upload,'run-1');
  assert.equal(calls[1].url,'/technical');
  assert.equal(calls[1].body.status,kind==='info'?'recorded':'ok');
  assert.equal(calls[1].body.photos[0],'own-photo');
  assert.equal(calls[1].body.run_id,'run-1');
  const savedThumbnail=render().find(n=>n.tag==='img');
  assert.ok(savedThumbnail);
  assert.equal(revoked.has(savedThumbnail.src),false,'saved photo must not reuse a revoked preview');
});

test('failed upload cannot be used as photo confirmation',async()=>{
  const {W,calls,render}=fixture();
  W.photo.upload=async()=>{throw new Error('offline');};
  render().find(n=>n.tag==='picker').select([{name:'oven.jpg'}]); await tick();
  assert.equal(render().some(n=>n.text==='walk.technical.capture_save'),false);
  assert.equal(calls.length,0);
  W.photo.upload=async()=> 'retry-photo';
  render().find(n=>n.text==='walk.photo.failed').click(); await tick();
  await tick();
  assert.equal(calls.filter(c=>c.url==='/technical').length,1);
});

test('failed automatic save retains the uploaded frame and retries without uploading again',async()=>{
  const f=fixture(); let requests=0;
  const original=f.W.post;
  f.W.post=async(url,body)=>{if(++requests===1)return{ok:false,body:{message:'offline'}};return original(url,body);};
  f.render().find(n=>n.tag==='picker').select([{name:'condition.jpg'}]);
  await tick();await tick();
  assert.equal(requests,1);
  assert.ok(f.mounted.some(n=>n.tag==='img'));
  f.mounted.find(n=>n.text==='walk.technical.capture_retry').click();
  await tick();await tick();
  assert.equal(requests,2);
  assert.equal(f.calls.filter(c=>c.upload).length,1);
  assert.equal(f.calls.filter(c=>c.url==='/technical').length,1);
});

test('AI starts only through the explicit analyze action with the saved checkpoint photos',async()=>{
  const f=fixture();
  f.render().find(n=>n.tag==='picker').select([{name:'condition.jpg'}]);
  await tick();await tick();
  assert.equal(f.opened.length,0);
  f.mounted.find(n=>n.text==='walk.technical.analyze').click();
  assert.equal(f.opened.length,1);
  assert.equal(f.opened[0].analyze,true);
  assert.equal(f.opened[0].photos[0],'own-photo');
  assert.equal(f.opened[0].zone,'hot');
});
