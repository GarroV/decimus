/* All records below are synthetic aggregates, with no learner identities or live requests. */
(() => {
  'use strict';
  const roles = [
    {id:'pizza', title:'Пиццамейкер'}, {id:'cashier', title:'Кассир'},
    {id:'dough', title:'Тестомейкер'}, {id:'courier', title:'Курьер'},
    {id:'shift', title:'Менеджер смены'}, {id:'manager', title:'Управляющий'}
  ];
  const countries = [
    {id:'RS', title:'Сербия', cities:['Белград','Нови-Сад','Ниш'], strength:.60, exclude:['dough']},
    {id:'RO', title:'Румыния', cities:['Бухарест','Брашов','Клуж'], strength:.45, exclude:['dough']},
    {id:'TR', title:'Турция', cities:['Стамбул','Анкара','Измир'], strength:.88, exclude:[]},
    {id:'KG', title:'Кыргызстан', cities:['Бишкек','Ош','Каракол'], strength:.34, exclude:['courier']},
    {id:'ME', title:'Черногория', cities:['Подгорица','Будва'], strength:.72, exclude:['dough']},
    {id:'LT', title:'Литва', cities:['Вильнюс','Каунас'], strength:.53, exclude:['cashier','dough','courier','shift','manager']},
    {id:'BG', title:'Болгария', cities:['София'], strength:0, exclude:['dough'], empty:true},
    {id:'MD', title:'Молдова', cities:[], strength:0, exclude:[], missing:true}
  ];
  const cohorts = {all:'Все сотрудники', staff:'Без стажёров', trainee:'Стажёры', unknown:'Не определён статус'};
  const metrics = {passed:'Сдали финальный тест', completed:'Завершили курс', started:'Начали курс'};
  const defaults = {country:'',unit:'',role:'',cohort:'all',metric:'passed',snapshot:'2026-12-02'};
  let state = {...defaults};
  const $ = id => document.getElementById(id);
  const esc = v => String(v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number = n => new Intl.NumberFormat('ru-RU').format(n);
  const percent = (n,d) => d ? `${new Intl.NumberFormat('ru-RU',{minimumFractionDigits:1,maximumFractionDigits:1}).format(n/d*100)}%` : '—';
  const roleTitle = id => roles.find(r=>r.id===id)?.title || 'Все программы';
  const countryTitle = id => countries.find(c=>c.id===id)?.title || 'Все страны';
  const unitTitle = id => units.find(u=>u.id===id)?.title || 'Все пиццерии';
  const units = countries.flatMap(c => c.cities.map((city,i)=>({id:`${c.id}-${i+1}`,country:c.id,title:`${city} · пример ${i+1}`})));
  const keys = ['assigned','started','completed','passed','attempted','failed','overdue','fresh'];
  const zero = () => Object.fromEntries(keys.map(k=>[k,0]));
  const sum = rows => rows.reduce((a,r)=>{keys.forEach(k=>a[k]+=r[k]);return a;},zero());
  const records = [];
  for (const [ci,c] of countries.entries()) {
    if(c.empty || c.missing) continue;
    for(const [ui,u] of units.filter(u=>u.country===c.id).entries()) {
      for(const [ri,r] of roles.entries()) {
        if(c.exclude.includes(r.id)) continue;
        for(const [gi,group] of ['staff','trainee','unknown'].entries()) {
          let assigned = group==='staff' ? 11+(ci*11+ui*7+ri*5)%37 : group==='trainee' ? 3+(ci*5+ui*3+ri*2)%13 : ((ci+ui+ri)%4===0 ? 2+(ci+ri)%4 : 0);
          if(r.id==='courier') assigned = group==='staff' ? assigned*2 : group==='unknown' ? assigned+3 : assigned;
          if(c.id==='RS' && ui===2 && r.id==='manager') assigned=0;
          const strength = Math.max(.06,Math.min(.96,c.strength+(ui-1)*.09+(ri%3)*.07-(group==='trainee'?.24:0)-(group==='unknown'?.12:0)));
          for(const snapshot of ['2026-12-02','2026-11-25']) {
            const progress = Math.max(.02,strength-(snapshot==='2026-11-25'?.09:0));
            const passed = Math.floor(assigned*progress);
            const started = Math.min(assigned,Math.floor(assigned*Math.min(1,progress+.24)));
            let completed = Math.min(started,passed+Math.floor((assigned-passed)*.2));
            if(c.id==='TR' && r.id==='shift') completed=Math.max(0,passed-2);
            const attempted = Math.min(assigned,passed+Math.floor((assigned-passed)*.16));
            const failed = Math.floor((attempted-passed)*.6);
            const overdue = Math.floor((assigned-Math.min(completed,passed))*(group==='trainee'?.27:.55));
            const fresh = Math.min(assigned-overdue,Math.floor((assigned-started)*.55));
            records.push({country:c.id,unit:u.id,role:r.id,cohort:group,snapshot,assigned,started,completed,passed,attempted,failed,overdue,fresh});
          }
        }
      }
    }
  }
  function selected(overrides={}) {
    const s={...state,...overrides};
    return records.filter(r=>r.snapshot===s.snapshot&&(!s.country||r.country===s.country)&&(!s.unit||r.unit===s.unit)&&(!s.role||r.role===s.role)&&(s.cohort==='all'||r.cohort===s.cohort));
  }
  function status(country,role,total) {
    const c=countries.find(c=>c.id===country);
    if(c?.missing) return 'Нет данных';
    if(role && c?.exclude.includes(role)) return 'Не применяется';
    return total.assigned ? '' : 'Нет назначений';
  }
  function option(value,title) {return `<option value="${esc(value)}">${esc(title)}</option>`;}
  function readHash() {
    const p=new URLSearchParams(location.hash.slice(1));
    state={...defaults};
    for(const key of Object.keys(defaults)) if(p.has(key)) state[key]=p.get(key);
    if(!countries.some(c=>c.id===state.country)) state.country='';
    if(!units.some(u=>u.id===state.unit && u.country===state.country)) state.unit='';
    if(!roles.some(r=>r.id===state.role)) state.role='';
    if(!Object.hasOwn(cohorts,state.cohort)) state.cohort='all';
    if(!Object.hasOwn(metrics,state.metric)) state.metric='passed';
    if(!['2026-12-02','2026-11-25'].includes(state.snapshot)) state.snapshot=defaults.snapshot;
  }
  function writeHash() {
    const p=new URLSearchParams();
    Object.entries(state).forEach(([k,v])=>{if(v!==defaults[k])p.set(k,v);});
    const hash=p.toString();
    if(location.hash.slice(1)!==hash) history.pushState(null,'',location.pathname+location.search+(hash?'#'+hash:''));
  }
  function change(patch) {state={...state,...patch};writeHash();render();}
  function renderFilters() {
    $('country').innerHTML=option('','Все страны')+countries.map(c=>option(c.id,c.title)).join('');
    $('country').value=state.country;
    $('unit').innerHTML=option('','Все пиццерии')+units.filter(u=>u.country===state.country).map(u=>option(u.id,u.title)).join('');
    $('unit').value=state.unit;
    $('unit').disabled=!state.country||!units.some(u=>u.country===state.country);
    $('role').innerHTML=option('','Все программы')+roles.map(r=>option(r.id,r.title)).join('');
    $('role').value=state.role;
    $('snapshot').value=state.snapshot;
    $('metric').value=state.metric;
    document.querySelectorAll('[data-cohort]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.cohort===state.cohort)));
    $('freshness').textContent=`Снимок на ${state.snapshot==='2026-12-02'?'02.12.2026':'25.11.2026'}`;
    $('reset').disabled=Object.keys(defaults).every(k=>state[k]===defaults[k]);
  }
  function summaryMarkup(t,unavailable=false) {
    const dash=unavailable?'—':null;
    return [
      ['Назначено программ',dash??number(t.assigned),'Сотрудник и программа должности',''],
      ['Сдали финальный тест',dash??percent(t.passed,t.assigned),t.assigned?`${number(t.passed)} из ${number(t.assigned)} назначенных`:'Нет назначений','primary'],
      ['Не начали курс',dash??number(t.assigned-t.started),'Из всех назначенных программ',''],
      ['Просрочено',dash??number(t.overdue),'Срок прошёл, программа не закрыта','']
    ].map(([label,value,sub,cls])=>`<article class="stat ${cls}"><span class="stat-label">${label}</span><strong class="stat-number">${value}</strong><span class="stat-sub">${unavailable?'Снимок страны не получен':sub}</span></article>`).join('');
  }
  function renderCoverage() {
    const unknown=sum(selected({cohort:'unknown'})).assigned;
    const missing=!state.country || countries.find(c=>c.id===state.country)?.missing;
    let parts=[];
    if(unknown) parts.push(`<span>У ${number(unknown)} назначений не определён статус стажировки.</span><button class="text-button" data-select-unknown>Посмотреть</button>`);
    if(missing) parts.push('<span>По Молдове нет данных; она не включена в итог.</span>');
    $('coverage').hidden=!parts.length;
    $('coverage').innerHTML=parts.join('');
  }
  function matrixRows() {
    if(!state.country) return countries.map(c=>({country:c.id,unit:'',title:c.title,subtitle:c.missing?'Снимок не получен':`${c.cities.length} пиццерии в примере`}));
    if(state.unit) return [{country:state.country,unit:state.unit,title:unitTitle(state.unit),subtitle:countryTitle(state.country)}];
    const c=countries.find(c=>c.id===state.country);
    if(c.missing) return [{country:c.id,unit:'',title:c.title,subtitle:'Снимок не получен'}];
    return units.filter(u=>u.country===state.country).map(u=>({country:u.country,unit:u.id,title:u.title,subtitle:c.title}));
  }
  function cell(row,role) {
    const t=sum(selected({country:row.country,unit:row.unit,role}));
    const empty=status(row.country,role,t);
    if(empty) return `<span class="cell-empty">${empty}</span>`;
    const pct=percent(t[state.metric],t.assigned);
    return `<button class="metric-cell" data-detail-country="${row.country}" data-detail-unit="${row.unit}" data-detail-role="${role}" aria-label="${esc(`${row.title}, ${roleTitle(role)}, ${metrics[state.metric]}: ${pct}, ${t[state.metric]} из ${t.assigned}`)}"><span class="cell-pct">${pct}</span><span class="cell-fraction">${number(t[state.metric])} из ${number(t.assigned)}</span><span class="mini-bar" aria-hidden="true"><span style="width:${t[state.metric]/t.assigned*100}%"></span></span></button>`;
  }
  function renderMatrix() {
    const visible=state.role?roles.filter(r=>r.id===state.role):roles;
    const rows=matrixRows();
    $('matrix-title').textContent=state.unit?'Обучение пиццерии':state.country?'Обучение по пиццериям':'Обучение по странам';
    $('matrix-description').textContent=`${metrics[state.metric]} от назначенных программ. ${cohorts[state.cohort]}. Нажмите на ячейку для подробностей.`;
    let html=`<thead><tr><th scope="col">${state.country?'Пиццерия':'Страна'}</th>${visible.map(r=>`<th scope="col">${r.title}</th>`).join('')}${!state.role?'<th scope="col" class="total-col">Все программы</th>':''}</tr></thead><tbody>`;
    for(const row of rows) {
      html+=`<tr><td>${!state.country&&!countries.find(c=>c.id===row.country).missing?`<button class="place-link" data-country="${row.country}"><strong>${esc(row.title)}</strong><small>${esc(row.subtitle)}</small></button>`:`<span class="place-link"><strong>${esc(row.title)}</strong><small>${esc(row.subtitle)}</small></span>`}</td>${visible.map(r=>`<td>${cell(row,r.id)}</td>`).join('')}${!state.role?`<td class="total-col">${cell(row,'')}</td>`:''}</tr>`;
    }
    if(rows.length>1) {
      const totalRow={country:state.country,unit:state.unit,title:'Итого'};
      html+=`<tr class="total-row"><td><span class="place-link"><strong>Итого</strong><small>Из сумм назначений</small></span></td>${visible.map(r=>`<td>${cell(totalRow,r.id)}</td>`).join('')}${!state.role?`<td class="total-col">${cell(totalRow,'')}</td>`:''}</tr>`;
    }
    $('matrix').innerHTML=html+'</tbody>';
    $('matrix').style.minWidth=state.role?'420px':'';
    $('matrix-count').textContent=state.unit?unitTitle(state.unit):state.country?countryTitle(state.country):`${countries.filter(c=>!c.missing).length} стран в итоге · 1 без данных`;
  }
  function renderComparison() {
    const missing=countries.find(c=>c.id===state.country)?.missing;
    if(missing) {$('comparison').innerHTML='<p class="empty-message">Сравнение появится после получения снимка страны.</p>';return;}
    $('comparison').innerHTML=`<div class="comparison-grid">${['staff','trainee','unknown'].map(group=>{
      const t=sum(selected({cohort:group}));
      return `<article class="cohort-card"><header><h3>${cohorts[group]}</h3><button data-set-cohort="${group}">Выбрать</button></header><div class="comparison-number"><b>${percent(t[state.metric],t.assigned)}</b><span>${number(t[state.metric])} из ${number(t.assigned)}</span></div><p>${metrics[state.metric]}. ${group==='unknown'?'Не включены в две известные группы.':`Просрочено ${number(t.overdue)} назначений.`}</p></article>`;
    }).join('')}</div>`;
  }
  function renderAttention() {
    const places=state.country?units.filter(u=>u.country===state.country&&(!state.unit||u.id===state.unit)):countries.filter(c=>!c.missing).map(c=>({id:'',country:c.id,title:c.title}));
    const rows=[];
    for(const p of places) for(const r of roles.filter(r=>!state.role||r.id===state.role)) {
      const t=sum(selected({country:p.country,unit:p.id,role:r.id}));
      if(t.overdue) rows.push({country:p.country,unit:p.id,role:r.id,title:p.title,totals:t});
    }
    rows.sort((a,b)=>b.totals.overdue-a.totals.overdue||a.title.localeCompare(b.title,'ru'));
    if(!rows.length) {$('attention').innerHTML=`<p class="empty-message">${countries.find(c=>c.id===state.country)?.missing?'Нет данных для проверки сроков.':'В выбранной группе нет просроченных назначений.'}</p>`;return;}
    $('attention').innerHTML=`<div class="attention-list">${rows.slice(0,4).map(r=>`<button class="attention-item" data-detail-country="${r.country}" data-detail-unit="${r.unit}" data-detail-role="${r.role}"><span><strong>${esc(r.title)} · ${roleTitle(r.role)}</strong><small>Сдали тест ${percent(r.totals.passed,r.totals.assigned)} · ${number(r.totals.assigned-r.totals.started)} не начали курс</small></span><span class="attention-count">${number(r.totals.overdue)} просрочено</span></button>`).join('')}</div>`;
  }
  function render() {
    renderFilters();renderCoverage();
    const unavailable=countries.find(c=>c.id===state.country)?.missing;
    $('summary').innerHTML=summaryMarkup(sum(selected()),unavailable);
    renderMatrix();renderComparison();renderAttention();
    $('announcement').textContent=`${countryTitle(state.country)}. ${state.unit?unitTitle(state.unit)+'. ':''}${roleTitle(state.role)}. ${cohorts[state.cohort]}. ${metrics[state.metric]}.`;
  }
  function titles(country,role) {
    const local={
      RS:{pizza:['Pica majstor — Kurs'],cashier:['Kasir — Kurs'],courier:['Dostavljač — Kurs'],shift:['Menadžer smene — Kurs'],manager:['Upravnik — Kurs']},
      RO:{pizza:['Pizza maker — Course'],cashier:['Cashier — Course'],courier:['Courier — Course'],shift:['Manager de tură — Curs','Shift supervisor — Course'],manager:['Administrator — Curs','Store manager — Course']},
      TR:{pizza:['Pizza ustası — Eğitim'],cashier:['Kasiyer — Eğitim'],dough:['Hamur ustası — Eğitim'],courier:['Kurye — Eğitim'],shift:['Vardiya müdürü — Eğitim'],manager:['Mağaza müdürü — Eğitim']}
    };
    return local[country]?.[role]||[`${roleTitle(role)} — курс`];
  }
  function openDetail(country,unit,role) {
    const scope={country,unit,role};
    const t=sum(selected(scope));
    $('detail-location').textContent=unit?`${countryTitle(country)} / ${unitTitle(unit)}`:countryTitle(country);
    $('detail-title').textContent=roleTitle(role);
    const comparison=['staff','trainee','unknown'].map(g=>{const c=sum(selected({...scope,cohort:g}));return `<tr><th scope="row">${cohorts[g]}</th><td>${number(c.assigned)}</td><td>${number(c.completed)}</td><td>${number(c.passed)} <span class="muted">(${percent(c.passed,c.assigned)})</span></td></tr>`;}).join('');
    const applicable=roles.filter(r=>(!role||r.id===role)&&!countries.find(c=>c.id===country)?.exclude.includes(r.id));
    const courseRows=(country?applicable:[]).map(r=>`<tr><th scope="row">${r.title}</th><td>${titles(country,r.id).map(esc).join('<br>')}</td></tr>`).join('');
    $('detail-body').innerHTML=`<div class="detail-cohort">${cohorts[state.cohort]} · снимок ${state.snapshot==='2026-12-02'?'02.12.2026':'25.11.2026'}</div><div class="summary">${summaryMarkup(t)}</div><h3>Курс и финальный тест</h3><div class="detail-states">${[['Начали курс',t.started],['Завершили курс',t.completed],['Приступили к финальному тесту',t.attempted],['Сдали финальный тест',t.passed],['Не сдали финальный тест',t.failed],['Проходят финальный тест',t.attempted-t.passed-t.failed]].map(([label,value])=>`<div class="state-line"><span>${label}</span><b>${number(value)}</b></div>`).join('')}</div><div class="method-note">Завершение курса и сдача теста учитываются отдельно. Процент сдачи здесь считается от всех назначений: ${number(t.passed)} / ${number(t.assigned)}.</div><h3>Сравнение групп</h3><table><thead><tr><th>Группа</th><th>Назначено</th><th>Курс</th><th>Тест</th></tr></thead><tbody>${comparison}</tbody></table>${courseRows?`<h3>Какие курсы входят</h3><table><thead><tr><th>Программа</th><th>Курсы страны</th></tr></thead><tbody>${courseRows}</tbody></table><p class="muted">Языковые версии одной программы — альтернативы. Повторное назначение тому же сотруднику не увеличивает количество программ.</p>`:''}${country&&!unit?'<button class="btn" id="detail-go-country">Открыть пиццерии страны</button>':''}`;
    const go=$('detail-go-country');
    if(go) go.onclick=()=>{$('detail').close();change({country,unit:'',role});};
    if(!$('detail').open) $('detail').showModal();
  }
  function renderMapping() {
    const country=$('mapping-country').value;
    const labels={RS:['Pica majstor / Universal','Kasir','Testomaker','Dostavljač','Menadžer smene','Upravnik'],RO:['Pizzamaker','Casier','Testomaker','Livrator','Sef de tura','Administrator'],TR:['Pizza ustası','Kasiyer','Hamur ustası','Kurye','Vardiya müdürü','Mağaza müdürü']};
    const c=countries.find(c=>c.id===country);
    $('mapping-table').innerHTML=`<table><thead><tr><th>Программа</th><th>Примеры категорий</th><th>Курсы</th></tr></thead><tbody>${roles.map((r,i)=>`<tr><th scope="row">${r.title}</th><td>${c.exclude.includes(r.id)?'Не применяется':esc(labels[country]?.[i]||r.title)}</td><td>${c.exclude.includes(r.id)?'—':titles(country,r.id).map(esc).join('<br>')}</td></tr>`).join('')}</tbody></table><p class="muted">Примеры правил для макета. Стажировка задаётся отдельным соответствием категории и программы: например, Intern pizzamaker и Stagiar pizzamaker относятся к стажёрам, обычная курьерская категория — не автоматически.</p>`;
  }
  function openMethod(mapping=false) {
    $('mapping-country').innerHTML=countries.filter(c=>!c.missing).map(c=>option(c.id,c.title)).join('');
    $('mapping-country').value=state.country&&state.country!=='MD'?state.country:'RS';
    renderMapping();$('method').showModal();
    if(mapping) $('mapping-country').scrollIntoView({block:'center'});
  }
  function exportCSV() {
    const cols=state.role?roles.filter(r=>r.id===state.role):roles;
    const rows=[['Страна','Пиццерия','Группа','Снимок','Программа','Показатель','Результат','Назначено','Процент','Состояние']];
    for(const place of matrixRows()) for(const role of cols) {
      const t=sum(selected({country:place.country,unit:place.unit,role:role.id}));
      const empty=status(place.country,role.id,t);
      rows.push([countryTitle(place.country),place.unit?unitTitle(place.unit):'',cohorts[state.cohort],state.snapshot,role.title,metrics[state.metric],empty?'':t[state.metric],empty?'':t.assigned,empty?'':percent(t[state.metric],t.assigned),empty]);
    }
    const csv='\uFEFF'+rows.map(r=>r.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(';')).join('\r\n');
    const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
    const a=document.createElement('a');a.href=url;a.download=`Обучение-прототип-${state.snapshot}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    $('announcement').textContent='CSV с текущей выборкой подготовлен.';
  }
  $('country').onchange=e=>change({country:e.target.value,unit:''});
  $('unit').onchange=e=>change({unit:e.target.value});
  $('role').onchange=e=>change({role:e.target.value});
  $('snapshot').onchange=e=>change({snapshot:e.target.value});
  $('metric').onchange=e=>change({metric:e.target.value});
  $('reset').onclick=()=>change({...defaults});
  $('help').onclick=()=>openMethod();$('rules').onclick=()=>openMethod();$('mapping').onclick=()=>openMethod(true);
  $('mapping-country').onchange=renderMapping;
  $('export').onclick=exportCSV;
  document.addEventListener('click',e=>{
    const target=e.target.closest('button');if(!target)return;
    if(target.hasAttribute('data-cohort')) change({cohort:target.dataset.cohort});
    if(target.hasAttribute('data-set-cohort')) change({cohort:target.dataset.setCohort});
    if(target.hasAttribute('data-select-unknown')) change({cohort:'unknown'});
    if(target.hasAttribute('data-country')) change({country:target.dataset.country,unit:''});
    if(target.hasAttribute('data-detail-role')) openDetail(target.dataset.detailCountry,target.dataset.detailUnit,target.dataset.detailRole);
    if(target.hasAttribute('data-close')) $(target.dataset.close).close();
    if(target.hasAttribute('data-theme-toggle')) {
      const dark=document.documentElement.dataset.theme!=='dark';document.documentElement.dataset.theme=dark?'dark':'light';
      document.querySelector('.theme-button span').textContent=dark?'Светлая тема':'Тёмная тема';
    }
  });
  for(const dialog of document.querySelectorAll('dialog')) dialog.addEventListener('click',e=>{
    if(e.target!==dialog)return;const r=dialog.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();
  });
  window.addEventListener('popstate',()=>{for(const d of document.querySelectorAll('dialog[open]'))d.close();readHash();render();});
  window.addEventListener('hashchange',()=>{readHash();render();});
  readHash();render();
  // Read-only access for targeted prototype verification, with no network or storage.
  window.trainingPrototype={get state(){return {...state};},get records(){return records.map(r=>({...r}));},selected:()=>selected().map(r=>({...r}))};
})();
