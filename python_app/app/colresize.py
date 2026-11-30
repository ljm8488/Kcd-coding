"""모든 화면의 표 · 목록 공통 — 화면 폭에 맞추고, 넘치는 글은 줄을 바꾸며, 열 넓이는 사용자가 끌어서 조절한다.

· 표(검색 결과 · 코딩 이력 · KCD 데이터 목록 · AI 지침의 표)는 자동으로 적용된다.
· 격자로 만든 목록은 바깥 요소에 data-kcm-grid="이름", 줄에 class kcm-gr, 머리글 줄에 kcm-gh 를 붙인다.
  (좁은 화면에서 세로로 쌓는 목록은 data-kcm-min="폭"을 주면 그 폭 이상에서만 조절한 넓이를 쓴다)
· 조절한 넓이는 이 브라우저에만 기억한다. 경계를 두 번 누르면 처음(자동) 넓이로 돌아간다.
· 인쇄 문서에는 적용하지 않는다.
"""

CSS = """
.q-table__middle table{width:100%}
.q-table th,.q-table td{white-space:normal!important;overflow-wrap:break-word;word-break:keep-all;padding-left:8px!important;padding-right:8px!important}
.q-table td{height:auto!important;padding-top:7px!important;padding-bottom:7px!important;line-height:1.45}
.q-table th{vertical-align:middle}
.q-table td .q-btn{margin:1px 0}
.q-table td .q-btn__content{white-space:nowrap}
.kcm-actcell{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:0 2px;min-width:68px}
.q-table__middle{container-type:inline-size}
@container (min-width:860px){.kcm-actcell{min-width:146px;flex-wrap:nowrap}table[data-kcm-fixed] .kcm-actcell{min-width:0;flex-wrap:wrap}}
.kcm-kt td{overflow-wrap:break-word;word-break:keep-all}
table[data-kcm-fixed] th,table[data-kcm-fixed] td{white-space:normal!important;overflow-wrap:anywhere;min-width:0!important}
table[data-kcm-cols]:not(.kcm-kt) thead th{position:relative}
table[data-kcm-cols] thead th:not(:last-child)::after,
[data-kcm-grid] .kcm-gh>*:not(:last-child)::after,[data-kcm-grid] .kcm-sd-h>*:not(:last-child)::after{
  content:"";position:absolute;right:0;top:22%;height:56%;width:3px;border-radius:2px;background:var(--color-accent);opacity:.38;pointer-events:none}
[data-kcm-grid] .kcm-gh>*:not(:last-child),[data-kcm-grid] .kcm-sd-h>*:not(:last-child){position:relative;min-height:16px}
[data-kcm-grid] .kcm-gr>*,[data-kcm-grid] .kcm-sd>*{min-width:0;overflow-wrap:anywhere;word-break:keep-all}
.kcm-colhover,.kcm-colhover *{cursor:col-resize!important}
.kcm-colhover *{user-select:none!important}
"""

JS = r"""
(function(){
  if(window.__kcmCols) return; window.__kcmCols=1;
  var TABLES='.q-table__middle table, table.kcm-kt, .nicegui-markdown table';
  var HEAD='.kcm-gh, .kcm-sd-h', MIN=40, drag=null, eatClick=false, timer=null;
  function load(k){try{var v=JSON.parse(localStorage.getItem('kcm_cols:'+k)||'null');return Array.isArray(v)?v:null}catch(e){return null}}
  function save(k,v){try{v?localStorage.setItem('kcm_cols:'+k,JSON.stringify(v)):localStorage.removeItem('kcm_cols:'+k)}catch(e){}}
  function hash(s){var h=5381;for(var i=0;i<s.length;i++)h=((h<<5)+h+s.charCodeAt(i))|0;return 'k'+(h>>>0).toString(36)}
  function rule(id,css){var el=document.getElementById('kcm-colcss-'+id);
    if(!css){if(el)el.remove();return}
    if(!el){el=document.createElement('style');el.id='kcm-colcss-'+id;document.head.appendChild(el)}
    if(el.textContent!==css)el.textContent=css}
  function pct(w){var t=w.reduce(function(a,b){return a+b},0)||1;return w.map(function(x){return Math.round(x/t*10000)/100})}
  function width(el){return el.getBoundingClientRect().width}

  /* ── 표 ── */
  function ths(t){var r=t.tHead&&t.tHead.rows[0]||t.rows[0];return r?[].slice.call(r.cells):[]}
  function tableKey(t){var names=ths(t).map(function(th){var c=th.cloneNode(true);[].forEach.call(c.querySelectorAll('.q-icon'),function(i){i.remove()});return c.textContent.trim()});
    return hash(location.pathname+'|'+names.join('|'))}
  function setTable(t,k,w){
    var sel='table[data-kcm-w="'+k+'"]', css=sel+'{table-layout:fixed!important;width:100%!important}';
    pct(w).forEach(function(p,i){css+=sel+' tr>th:nth-child('+(i+1)+'){width:'+p+'%!important;min-width:0!important}'});
    rule('t'+k,css); t.setAttribute('data-kcm-w',k); t.setAttribute('data-kcm-fixed','1')}
  function freeTable(t){t.removeAttribute('data-kcm-w');t.removeAttribute('data-kcm-fixed')}
  function fitTable(t){
    var cells=ths(t), box=t.parentElement; if(!cells.length||!box||!box.clientWidth) return;
    var k=tableKey(t), sig=k+'@'+box.clientWidth+'#'+t.rows.length;
    if(t.__kcmSig===sig && t.getAttribute('data-kcm-cols')===k) return;
    t.__kcmSig=sig; t.setAttribute('data-kcm-cols',k);
    var saved=load(k);
    if(saved&&saved.length===cells.length){setTable(t,k,saved);return}
    freeTable(t);
    if(t.offsetWidth>box.clientWidth+1){          /* 자동 배치로도 넘치면: 넓은 열부터 줄여 폭에 맞춘다 */
      var w=cells.map(width), total=w.reduce(function(a,b){return a+b},0);
      w=w.map(function(x){return Math.max(44,Math.min(x,total*0.24))});
      setTable(t,k+'-auto',w)}
  }

  /* ── 격자 목록 ── */
  function gridCss(g,k,w){
    var cols=pct(w).map(function(p){return 'minmax(0,'+p+'fr)'}).join(' ');
    var sel='[data-kcm-grid="'+k+'"] ', css=sel+'.kcm-gr,'+sel+'.kcm-sd{grid-template-columns:'+cols+'!important}';
    var min=g.getAttribute('data-kcm-min');
    return min?'@media (min-width:'+min+'px){'+css+'}':css}
  function fitGrid(g){var k=g.getAttribute('data-kcm-grid'), saved=load('g:'+k), head=g.querySelector(HEAD);
    if(saved&&head&&saved.length===head.children.length) rule('g'+k,gridCss(g,k,saved))}
  function gridWidths(g,head){                     /* 실제 내용 줄의 칸 넓이를 기준으로 (머리글의 빈 칸은 폭이 0일 수 있다) */
    var rows=g.querySelectorAll('.kcm-gr, .kcm-sd'), n=head.children.length;
    for(var i=0;i<rows.length;i++){var r=rows[i]; if(r!==head&&!r.matches(HEAD)&&r.children.length===n&&r.offsetWidth) return [].map.call(r.children,width)}
    return [].map.call(head.children,width)}

  function applyAll(){
    [].forEach.call(document.querySelectorAll(TABLES),fitTable);
    [].forEach.call(document.querySelectorAll('[data-kcm-grid]'),fitGrid)}
  function later(){clearTimeout(timer);timer=setTimeout(applyAll,120)}

  /* ── 경계 찾기 ── */
  function hit(e){
    var el=e.target; if(!el||!el.closest) return null;
    var th=el.closest('th'), t=th&&th.closest('table[data-kcm-cols]');
    if(t){var cells=ths(t), i=cells.indexOf(th); if(i<0) return null; var r=th.getBoundingClientRect();
      if(i<cells.length-1&&r.right-e.clientX<=9) return {t:t,i:i};
      if(i>0&&e.clientX-r.left<=7) return {t:t,i:i-1};
      return null}
    var head=el.closest(HEAD), g=head&&head.closest('[data-kcm-grid]');
    if(g){var kids=head.children;
      for(var j=0;j<kids.length-1;j++){var a=kids[j].getBoundingClientRect(), b=kids[j+1].getBoundingClientRect();
        if(e.clientX>=a.right-8&&e.clientX<=Math.max(b.left+5,a.right+8)) return {g:g,head:head,i:j}}}
    return null}

  document.addEventListener('pointerdown',function(e){
    if(e.button!==0) return; var h=hit(e); if(!h) return;
    e.preventDefault(); e.stopPropagation(); eatClick=true;
    h.w=h.t?ths(h.t).map(width):gridWidths(h.g,h.head); h.x=e.clientX; h.moved=false;
    h.k=h.t?h.t.getAttribute('data-kcm-cols'):h.g.getAttribute('data-kcm-grid'); drag=h;
    document.body.classList.add('kcm-colhover')},true);
  document.addEventListener('pointermove',function(e){
    if(!drag){document.body.classList.toggle('kcm-colhover',!!hit(e));return}
    var d=e.clientX-drag.x; if(!drag.moved&&Math.abs(d)<2) return; drag.moved=true;
    var w=drag.w.slice(), i=drag.i, both=w[i]+w[i+1], lo=Math.min(MIN,both/2);
    w[i]=Math.min(both-lo,Math.max(lo,w[i]+d)); w[i+1]=both-w[i]; drag.now=w;
    if(drag.t) setTable(drag.t,drag.k,w); else rule('g'+drag.k,gridCss(drag.g,drag.k,w))},true);
  function end(){
    if(!drag) return;
    if(drag.moved&&drag.now) save((drag.t?'':'g:')+drag.k,pct(drag.now));
    drag=null; document.body.classList.remove('kcm-colhover'); setTimeout(function(){eatClick=false},50); later()}
  document.addEventListener('pointerup',end,true);
  document.addEventListener('pointercancel',end,true);
  document.addEventListener('click',function(e){ if(eatClick){e.preventDefault();e.stopPropagation()} },true);   /* 경계를 끈 뒤 정렬이 바뀌지 않게 */
  document.addEventListener('dblclick',function(e){
    var h=hit(e); if(!h) return; e.preventDefault(); e.stopPropagation();
    if(h.t){var k=h.t.getAttribute('data-kcm-cols'); save(k,null); rule('t'+k,''); freeTable(h.t); h.t.__kcmSig=''}
    else{var gk=h.g.getAttribute('data-kcm-grid'); save('g:'+gk,null); rule('g'+gk,'')}
    later()},true);

  new MutationObserver(later).observe(document.documentElement,{childList:true,subtree:true});
  window.addEventListener('resize',later);
  document.addEventListener('click',function(){setTimeout(later,250)});
  later();
})();
"""
