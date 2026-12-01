(function(){
 var frame=null,panel=null;
 var button=document.getElementById('mk-method');
 if(!window.__METHOD_DOCUMENT__){button.hidden=true;return;}
 button.onclick=function(){
   if(panel)panel.remove();
   panel=document.createElement('section');panel.style.cssText='position:fixed;inset:0;z-index:100;background:var(--surface);display:flex;flex-direction:column';
   var bar=document.createElement('div');bar.className='mk-bar';
   var back=document.createElement('button');back.textContent='‹ Вернуться к обходу';back.onclick=function(){panel.remove();panel=null};bar.appendChild(back);panel.appendChild(bar);
   frame=document.createElement('iframe');frame.title='Методология · текущий интерфейс';frame.style.cssText='width:100%;flex:1;border:0;min-height:0';frame.onload=function(){frame.contentWindow.postMessage({type:'important-method-init',body:window.__mockImportantState()},'*')};frame.srcdoc=window.__METHOD_DOCUMENT__;panel.appendChild(frame);document.body.appendChild(panel);
 };
 window.addEventListener('message',function(event){
   if(!frame || event.source!==frame.contentWindow)return;
   if(event.data.type==='important-method-save')window.__mockImportantSettings(event.data.body,false);
   if(event.data.type==='important-point-save')window.__mockImportantPoint(event.data.body);
   if(event.data.type==='important-method-start'){
     window.__mockImportantSettings(event.data.body,true);
     if(panel)panel.remove();panel=null;
     DecimusWalk.apply(window.__mockPayload());
   }
 });
})();
