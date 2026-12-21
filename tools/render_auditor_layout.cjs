/** Actual Screen + VisitNotes rendered for the bounded CFT geometry check. */
const fs=require('fs'),cp=require('child_process'),vm=require('vm'),path=require('path');
const app=process.env.AUDITOR_APP_DIR || path.resolve(__dirname,'../apps/auditor');
const requireApp=require('module').createRequire(path.join(app,'package.json'));
const ts=requireApp('typescript'),React=requireApp('react'),{renderToStaticMarkup}=requireApp('react-dom/server'),{MemoryRouter}=requireApp('react-router');
const h=React.createElement;
const revision=process.argv[2];
const screenSource=revision?cp.execFileSync('git',['show',revision+':apps/auditor/src/shared/Screen.tsx'],{encoding:'utf8'}):fs.readFileSync(path.join(app,'src/shared/Screen.tsx'),'utf8');
function load(source,overrides={}){
 const module={exports:{}};
 const code=ts.transpileModule(source,{compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 vm.runInNewContext(code,{exports:module.exports,module,require:id=>overrides[id]||requireApp(id)});
 return module.exports;
}
const {Screen}=load(screenSource);
const text={'notes.title':'Комментарий к проверке','notes.hint':'Комментарий о ходе визита'};
const {VisitNotes}=load(fs.readFileSync(path.join(app,'src/features/walk/VisitNotes.tsx'),'utf8'),{
 '../../session/SessionProvider':{useSession:()=>({state:{run:{extras:[]}},ctrl:{},busy:false,notify(){}})},
 '../../i18n':{useI18n:()=>({lang:'ru',t:key=>text[key]||key})},
 '../../shared/ui':{Button:props=>h('button',props),Label:props=>h('label',props)},
 '../../shared/VoiceInput':{VoiceInput:()=>null}
});
const children=[h('h1',{key:'h',className:'text-display font-semibold'},'Что заметили?'),h('div',{key:'b',style:{height:140,flexShrink:0}},h('button',{className:'btn'},'Сведения о проверке'),h('p',{},'Замеры и фото без оценки'),h('button',{className:'btn btn--primary'},'+ Добавить нарушение')),h(VisitNotes,{key:'n'}),h('section',{key:'x',className:'card p-s4'},'Обязательные проверки: 0 из 12'),...Array.from({length:10},(_,i)=>h('section',{key:i,className:'card p-s5'},h('h2',{},'Зона '+(i+1)),h('p',{},'Требования текущей проверки')) )];
const content=renderToStaticMarkup(h(MemoryRouter,{},h('div',{className:'flex h-dvh min-h-0 flex-col bg-surface'},h('header',{style:{height:140,flexShrink:0,borderBottom:'1px solid #ddd',padding:14}},'DECIMUS · Синтетическая проверка'),h(Screen,{footer:h('button',{className:'btn btn--primary w-full'},'Проверить итог')},...children))));
const css=fs.readdirSync(path.join(app,'dist-mini/assets')).find(x=>x.endsWith('.css'));
process.stdout.write('<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/assets/'+css+'"></head><body><div id="root">'+content+'</div></body></html>');
