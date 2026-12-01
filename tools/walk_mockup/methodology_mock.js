/* Preview transport only: markup is rendered by the real methodology view. */
(function(){
  var pages=window.__METHOD_PAGES__, selection=null;
  function pageKey(url){var parsed=new URL(url,document.baseURI);return parsed.searchParams.get('item')||'important';}
  window.fetch=async function(url,init){
    if(init && init.method && init.method.toUpperCase()!=='GET') return new Response('Preview', {status:422});
    var html=pages[pageKey(url)]||pages.important;
    return new Response(html,{headers:{'Content-Type':'text/html'}});
  };
  function post(type,body){parent.postMessage({type:type,body:body},'*');}
  function clean(form){var data=new FormData(form);data.delete('note');data.delete('version_name');form.dataset.mxInitial=new URLSearchParams(data).toString();if(form.isConnected)form.dispatchEvent(new Event('input',{bubbles:true}));}
  function restoreState(doc,state){
    var form=doc.querySelector('form[action*="/important"]');if(!form)return;
    var method=state.method;
    form.querySelector('[name=completion_required]').checked=method.completion_required;
    ['enabled_checks','required_checks'].forEach(function(name){
      var ids=name==='enabled_checks'?method.enabled_ids:method.required_ids;
      form.querySelectorAll('[name='+name+']').forEach(function(input){input.checked=ids.indexOf(input.value)!==-1;input.toggleAttribute('checked',input.checked)});
    });
    var block=form.querySelector('[name=completion_required]');block.toggleAttribute('checked',block.checked);clean(form);
  }
  window.addEventListener('message',function(event){
    if(event.source!==parent || event.data.type!=='important-method-init')return;
    selection=event.data.body.method;
    var doc=new DOMParser().parseFromString(pages.important,'text/html');restoreState(doc,event.data.body);pages.important='<!doctype html>'+doc.documentElement.outerHTML;
    restoreState(document,event.data.body);
  });

  document.addEventListener('submit',function(event){
    event.preventDefault();event.stopImmediatePropagation();
    var form=event.target, data=new FormData(form), action=form.getAttribute('action')||'';
    if(action.indexOf('/important')!==-1){
      selection={enabled_ids:data.getAll('enabled_checks'),required_ids:data.getAll('required_checks'),completion_required:data.get('completion_required')==='1'};
      post('important-method-save',selection);clean(form);
      var note=document.createElement('div');note.className='note note--ok';note.setAttribute('role','status');
      note.textContent='Настройки сохранены для новой демонстрационной проверки. ';
      var button=document.createElement('button');button.className='btn btn--primary';button.type='button';button.textContent='Открыть новую проверку';button.onclick=function(){post('important-method-start',selection)};note.appendChild(button);form.before(note);
      return;
    }
    var check=data.get('check_id');
    if(action.indexOf('/technical')!==-1){
      var code=decodeURIComponent(action.split('/items/')[1].split('/')[0]);
      var id=check || 'PREVIEW_EXTRA_'+Date.now();
      var point={id:id,item_codes:[code],zones:data.getAll('zones'),title_ru:data.get('title_ru'),title_en:data.get('title_en'),guidance_ru:data.get('guidance_ru'),guidance_en:data.get('guidance_en'),enabled:data.get('enabled')==='1',required:data.get('required')==='1',requires_photo:data.get('requires_photo')==='1'};
      post('important-point-save',point);
      var doc=new DOMParser().parseFromString(pages.important,'text/html');
      var row=Array.from(doc.querySelectorAll('[data-important-setting]')).find(function(node){return node.dataset.importantSetting===id});
      if(!row){row=doc.querySelector('[data-important-setting]').cloneNode(true);row.dataset.importantSetting=id;doc.querySelector('[name=completion_required]').closest('fieldset').appendChild(row);}
      row.querySelector('.mx-block__title').textContent=point.title_ru;
      ['enabled_checks','required_checks'].forEach(function(name){var input=row.querySelector('[name='+name+']');input.value=id;input.checked=name==='enabled_checks'?point.enabled:point.required;input.toggleAttribute('checked',input.checked);});
      var link=row.querySelector('a');link.href=link.getAttribute('href').replace(/item=[^&]+/,'item='+encodeURIComponent(code));
      pages.important='<!doctype html>'+doc.documentElement.outerHTML;
      var status=document.createElement('p');status.className='note note--ok';status.textContent='Изменения сохранены для новой демонстрационной проверки. ';var start=document.createElement('button');start.type='button';start.className='btn btn--primary';start.textContent='Открыть новую проверку';start.onclick=function(){post('important-method-start',null)};status.appendChild(start);form.before(status);
      form.querySelector('[name=check_id]').value=id;clean(form);
    }
  },true);
  document.addEventListener('click',function(event){
    var link=event.target.closest('a');if(!link)return;
    var target=link.getAttribute('href')||'';
    if(target.indexOf('/admin')===0)return;
    event.preventDefault();event.stopImmediatePropagation();
  },true);
})();
