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
  const views = {}, revoked = new Set();
  const calls = [], check = {id:'focus-1', zone:'hot', zones:['hot'], item_codes:['oven'],
    title:'Oven', kind, requires_photo:true, required:true, status:'pending'};
  const W = {
    state:{data:{run_id:'run-1', revision:'rev-1', zones:[{code:'hot',title:'Kitchen'}], items:[],
      technical:{enabled:true,checks:[check],total:1,checked:0,required_pending:1}}},
    urls:{technical:'/technical'}, tx:key=>key,
    el:(tag,_class,text)=>new Node(tag,text), button:(_class,text,click)=>Object.assign(new Node('button',text),{click}),
    render:()=>{}, haptic:()=>{}, toast:()=>{}, app:{go:()=>{}},
    photo:{compress:async file=>file, upload:async (_file,run)=>{calls.push({upload:run}); return 'own-photo';},
      remember:(ref,url)=>{views[ref]=url;}, thumb:p=>Object.assign(new Node('img'),{src:p.url||views[p.ref]||'/server/photo/'+p.ref}),
      picker:(title,select)=>Object.assign(new Node('picker',title),{select})},
    post:async (url,body)=>{calls.push({url,body}); check.photos=body.photos; check.status=body.status;
      return {ok:true,body:W.state.data};}, apply:()=>{},
  };
  vm.runInNewContext(source,{window:{DecimusWalk:W},URL:{createObjectURL:()=> 'blob:local',revokeObjectURL:url=>{revoked.add(url);}}});
  function render() {const root=new Node('main'); W.technical.render(root); return all(root);}
  return {W,calls,render,revoked};
}

for (const kind of ['info','violation']) test(`required condition photo saves without recognition (${kind})`,async()=>{
  const {calls,render,revoked}=fixture(kind);
  let nodes=render();
  assert.equal(nodes.find(n=>n.text==='walk.technical.capture_save').disabled,true);
  assert.equal(nodes.some(n=>n.text==='walk.technical.ok'),false);
  nodes.find(n=>n.tag==='picker').select([{name:'working-oven.jpg'}]);
  await tick(); nodes=render();
  const save=nodes.find(n=>n.text==='walk.technical.capture_save');
  assert.equal(save.disabled,false); save.click(); await tick();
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
  assert.equal(render().find(n=>n.text==='walk.technical.capture_save').disabled,true);
  assert.equal(calls.length,0);
  W.photo.upload=async()=> 'retry-photo';
  render().find(n=>n.text==='walk.photo.failed').click(); await tick();
  assert.equal(render().find(n=>n.text==='walk.technical.capture_save').disabled,false);
});
