"""9단계 — 응급의료기관 조회 화면 (시험판 · 시스템 관리자만)

참고용 화면이다. ‘이송 전 전화 확인’을 항상 보여 주고, 조회 버튼을 눌렀을 때만 API를 호출한다.
"""
from __future__ import annotations

import asyncio
import html
import math
import re
from statistics import median
from urllib.parse import quote

from nicegui import run, ui

from . import er, sidobox
from .main import layout, my_menus, require_login, user

_CSS = """.kcm-er-warn{border:2px solid var(--bad);border-radius:10px;padding:12px 16px;width:100%;box-sizing:border-box;line-height:1.6}
.kcm-er-warn b{color:var(--bad);font-size:16px}
.kcm-er{width:100%;border-collapse:collapse;font-size:14px}
.kcm-er th{text-align:left;font-size:12.5px;color:var(--muted);padding:9px 10px;border-bottom:1px solid var(--color-divider);background:var(--surface-2)}
.kcm-er td{padding:9px 10px;border-bottom:1px solid var(--color-divider);vertical-align:top;line-height:1.45}
.kcm-er td.nm{font-weight:700;font-size:18px;line-height:1.4}
.kcm-er .n{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums}
.kcm-er .zero{color:var(--bad)}.kcm-er .none{color:var(--muted);font-size:12.5px;font-weight:400}
.kcm-er .old{color:var(--warn);font-weight:700}
.kcm-er a{color:var(--accent-hi);font-weight:700;white-space:nowrap}
.kcm-erwrap{width:100%;overflow-x:auto;border:1px solid var(--color-divider);border-radius:10px;background:var(--surface)}
.kcm-erwrap.stale tbody{opacity:.4}
.kcm-ermap{width:100%;height:min(440px,58vh);border:1px solid var(--color-divider);border-radius:10px;overflow:hidden;position:relative;z-index:0}
.kcm-ermap.stale .leaflet-overlay-pane,.kcm-ermap.stale .leaflet-popup-pane{opacity:.35}
/* 화면 확대 비율이 100%가 아닐 때 지도 조각 사이에 생기는 줄 방지 — 색 겹침을 끄고(흰 줄), 조각을 1px 키워 서로 겹친다(옅은 줄. 0.5px는 125%에서 남았다) */
.kcm-ermap img.leaflet-tile{mix-blend-mode:normal!important;width:257px!important;height:257px!important}
.kcm-ermap .leaflet-popup-content{font-size:13px;line-height:1.6;color:#1b1f24;min-width:210px}
.kcm-ermap .leaflet-popup-content a{color:#0b57b7;font-weight:700}
.kcm-er-dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin:0 5px 0 12px;vertical-align:-1px}
.kcm-er-pin{font:inherit;font-size:12px;margin-top:4px;padding:2px 10px;border:1px solid var(--color-accent);border-radius:6px;background:transparent;color:var(--color-accent);cursor:pointer}
@media (max-width:700px){.kcm-ermap{height:340px}}
.kcm-er tr.sel{background:var(--surface-2);box-shadow:inset 4px 0 0 var(--color-accent)}
.kcm-er-split{display:flex;flex-direction:column;gap:12px;width:100%}
.kcm-er-split>.kcm-er-mappane{order:-1;min-width:0}
.kcm-er-bigonly{display:none!important}
.kcm-er-mapbox{position:relative;width:100%;display:flex;flex-direction:column}
.kcm-er-mapbox>.q-btn.kcm-er-bigbtn{position:absolute;top:10px;right:10px;z-index:1000;box-shadow:0 2px 10px rgba(0,0,0,.45)}
.kcm-er-bar{display:none}
.kcm-er-mappane.big{position:fixed!important;inset:0;z-index:7000;background:var(--surface);padding:10px 14px;box-sizing:border-box;display:flex;flex-direction:column;flex-wrap:nowrap}
.kcm-er-mappane.big .kcm-er-bigonly.on{display:block!important}
.kcm-er-mappane.big .kcm-er-mapbox{flex:1 1 0;min-height:0}
.kcm-er-mappane.big .kcm-ermap{flex:1 1 0;height:auto!important;min-height:0}
/* 넓은 화면: 목록은 왼쪽, 지도는 오른쪽 — 목록은 안에서 스크롤하고, 병원마다 카드로 보여 준다 */
@media (min-width:1100px){
 .kcm-er-split:not(.nomap){display:grid;grid-template-columns:minmax(320px,var(--kcm-er-left,42%)) 14px minmax(360px,1fr);column-gap:2px;align-items:stretch;height:var(--kcm-er-h,520px)}
 .kcm-er-split:not(.nomap)>.kcm-er-bar{display:flex;grid-column:2;grid-row:1;align-items:center;justify-content:center;cursor:col-resize;touch-action:none;user-select:none;border-radius:7px}
 .kcm-er-split:not(.nomap)>.kcm-er-bar::before{content:"";width:5px;height:64px;border-radius:3px;background:color-mix(in srgb,var(--muted) 55%,transparent)}
 .kcm-er-split:not(.nomap)>.kcm-er-bar:hover::before,.kcm-er-split:not(.nomap)>.kcm-er-bar:focus-visible::before,.kcm-er-split>.kcm-er-bar.drag::before{background:var(--color-accent);height:110px}
 .kcm-er-split:not(.nomap)>.kcm-er-mappane{order:0;grid-column:3;grid-row:1;height:100%;min-height:0;flex-wrap:nowrap}
 .kcm-er-split:not(.nomap)>.kcm-erwrap{grid-column:1;grid-row:1;height:100%;min-height:0;overflow-y:auto;overflow-x:hidden;box-sizing:border-box;container-type:inline-size}
 .kcm-er-split:not(.nomap) .kcm-er-mapbox{flex:1 1 0;min-height:200px}
 .kcm-er-split:not(.nomap) .kcm-ermap{flex:1 1 0;height:auto!important;min-height:0}
}"""


_CSS += """
.kcm-er-foot{width:100%}
@media (min-width:1100px) and (min-height:540px){
 .kcm-er-top{position:sticky;top:var(--kcm-er-stick,92px);z-index:20;background:var(--color-bg);padding:6px 0 4px;margin-top:-6px}
}
@media (min-width:1100px){
 .kcm-er-top{gap:6px!important}
 .kcm-er-top .kcm-h1{font-size:24px;line-height:1.25;margin:0}
 .kcm-er-top .kcm-er-warn{padding:5px 12px;line-height:1.45;font-size:13px}
 .kcm-er-top .kcm-er-warn b{font-size:14px}
 .kcm-er-top .kcm-card{padding:8px 14px}
}
@media (min-width:1100px) and (max-height:780px){
 .kcm-er-top .kcm-h1{display:none}
 .kcm-er-split:not(.nomap) .kcm-er-mappane{gap:2px!important}
}"""
# 목록 · 지도 칸의 높이 = 화면에서 위쪽을 뺀 나머지 (300 ~ 620px). 앱의 ‘화면 크기’(CSS zoom)도 반영한다.
_FIT_JS = """<script>if(!window.__kcmErFit){window.__kcmErFit=1;(function(){
var root=document.documentElement,last=0,timer=0;
function fit(){var top=document.querySelector('.kcm-er-top');if(!top)return;
 var Z=top.currentCSSZoom||parseFloat(getComputedStyle(document.body).zoom)||1,head=document.querySelector('.kcm-header');
 if(head)root.style.setProperty('--kcm-er-stick',Math.floor(head.getBoundingClientRect().height/Z)+'px');
 var split=document.querySelector('.kcm-er-split');if(!split||split.classList.contains('nomap')||innerWidth<1100)return;
 var r=split.getBoundingClientRect(),foot=document.querySelector('.kcm-er-foot'),below=0;
 if(foot){var pad=0;for(var p=foot.parentElement;p&&p!==document.documentElement;p=p.parentElement){var c=getComputedStyle(p);
   pad+=(parseFloat(c.paddingBottom)||0)+(parseFloat(c.marginBottom)||0);}
  below=foot.getBoundingClientRect().bottom-r.bottom+pad*Z;}
 var h=Math.floor(Math.min(Math.max((innerHeight-(r.top+scrollY)-below)/Z-2,300),620));
 if(h!==last){last=h;root.style.setProperty('--kcm-er-h',h+'px');setTimeout(function(){window.dispatchEvent(new Event('resize'));},40);}}
function soon(){clearTimeout(timer);timer=setTimeout(fit,90);}
window.addEventListener('resize',soon);
function start(){new MutationObserver(soon).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['class','style']});soon();}
document.body?start():document.addEventListener('DOMContentLoaded',start);
})();}</script>"""


def _card_css(p: str) -> str:
    """병원 카드 모양 — 이름 / [지도에서 보기 · 대표전화 · 입력 시각] 한 줄 / 병상 박스. p 는 적용할 범위"""
    box = ("border:1.5px solid color-mix(in srgb,var(--bc) 80%,transparent);border-radius:8px;"
           "background:color-mix(in srgb,var(--bc) 17%,var(--surface))")
    return "".join(f"{p} {sel}{{{body}}}" for sel, body in [
        (".kcm-er,P .kcm-er tbody", "display:block!important;width:100%!important"),
        (".kcm-er thead,P .kcm-er colgroup", "display:none!important"),
        (".kcm-er tr", "display:flex;flex-wrap:wrap;align-items:center;column-gap:6px;row-gap:5px;padding:8px 10px;border-bottom:2px solid var(--color-divider)"),
        (".kcm-er tr::after", 'content:"";order:2;flex:0 0 100%;height:0;margin-top:-5px'),     # 병상 박스는 새 줄에서
        (".kcm-er td", "display:block;width:auto!important;min-width:0;border:0;padding:0"),
        (".kcm-er td.nm", "display:contents"),
        (".kcm-er td.nm .nmtxt", "order:0;flex:0 0 100%;line-height:1.35"),
        (".kcm-er td.nm br", "display:none"),
        (".kcm-er td.nm .kcm-er-pin", "order:1;margin:0 6px 0 0;line-height:1.5"),
        (".kcm-er td.wide", "order:1;flex:0 0 auto;margin-right:3px;font-size:13px;line-height:1.5"),
        (".kcm-er td.wide br", "display:none"),
        (".kcm-er td.wide::before", "content:attr(data-l);margin-right:5px;font-size:11.5px;color:var(--muted)"),
        (".kcm-er td.bed", f"order:3;flex:1 1 0;position:relative;align-self:stretch;min-height:54px;padding:4px 8px 5px;{box}"),
        (".kcm-er td.bed::before", "content:attr(data-l);display:block;font-size:13px;font-weight:700;line-height:1.3;color:var(--color-text);word-break:keep-all"),
        (".kcm-er td.bed .n", "font-size:21px;font-weight:800;line-height:1.3"),
        (".kcm-er td.bed .n:not(.zero)", "color:var(--color-text)"),
        (".kcm-er td.bed .none", "font-size:13.5px;font-weight:600;color:var(--color-text);opacity:.78"),
        (".kcm-er td.bed .kcm-er-ic", "display:block;position:absolute;right:6px;bottom:4px;font-size:22px;color:color-mix(in srgb,var(--bc) 72%,var(--color-text));pointer-events:none"),
    ]).replace(",P ", f",{p} ")


_WIDE = ".kcm-er-split:not(.nomap)"
_NARROW_BEDS = " .kcm-er td.bed{flex:1 1 calc(50% - 6px)}"          # 폭이 좁으면 병상 박스를 두 칸씩
# 항목 색 — 어느 항목인지 구분하는 색일 뿐 병상 상태를 뜻하지 않는다 (상태로 읽히는 빨강 · 초록은 쓰지 않는다)
BED_COLOR = {"hvec": "#3b82f6", "hvoc": "#8b5cf6", "hvicc": "#0ea5b7", "hvgc": "#b7862f"}
_CSS += ("".join(f".kcm-er td.b-{k}{{--bc:{c}}}" for k, c in BED_COLOR.items()) + ".kcm-er-ic{display:none}"
         "@media (max-width:700px){" + _card_css("body") + "body" + _NARROW_BEDS + "}"
         "@media (min-width:1100px){" + _card_css(_WIDE) + "@container (max-width:440px){" + _WIDE + _NARROW_BEDS + "}}")


def _bed(v: int | None) -> str:
    if v is None:
        return '<span class="none">정보 없음</span>'
    return f'<span class="n{" zero" if v <= 0 else ""}">{v}</span>'


def _entered(at, now) -> str:
    mins = er.age_minutes(at, now)
    if mins is None:
        return '<span class="old">입력 시각 확인 불가</span>'
    ago = f"{mins}분 전" if mins < 60 else (f"{mins // 60}시간 전" if mins < 1440 else f"{mins // 1440}일 전")
    mark = f'<span class="old">{ago} · 오래된 정보</span>' if mins >= er.OLD_MIN else html.escape(ago)
    return f'{at:%m-%d %H:%M}<br> {mark}'          # 카드에서는 줄바꿈을 숨겨 한 줄로 이어지므로 빈칸을 둔다


def _tel(tel: str) -> str:
    if not tel:
        return '<span class="none">번호 없음</span>'
    if not re.fullmatch(r"[0-9() \-]{7,20}", tel):
        return html.escape(tel)
    return f'<a href="tel:{re.sub(r"[^0-9]", "", tel)}">{html.escape(tel)}</a>'


# 병상 박스의 그림 (Material Icons) — 항목을 구분하는 장식일 뿐, 상태를 뜻하지 않는다
BED_ICON = {"hvec": "emergency", "hvoc": "content_cut", "hvicc": "monitor_heart", "hvgc": "hotel"}
DOT = {"ok": "#1e6fd9", "zero": "#d93025", "unknown": "#7d858f"}
_PIN_JS = """<script>if(!window.__kcmErPin){window.__kcmErPin=1;document.addEventListener('click',function(e){
var b=e.target.closest&&e.target.closest('[data-erpin]');if(!b)return;
document.querySelectorAll('.kcm-er tr.sel').forEach(function(r){r.classList.remove('sel')});var tr=b.closest('tr');if(tr)tr.classList.add('sel');
emitEvent('kcm_er_pin',b.getAttribute('data-erpin'));});
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&document.querySelector('.kcm-er-mappane.big'))emitEvent('kcm_er_esc',1);});}</script>"""


_BAR_JS = """<script>if(!window.__kcmErBar){window.__kcmErBar=1;(function(){
var KEY='kcm_er_left',root=document.documentElement,raf=0;
function apply(p){root.style.setProperty('--kcm-er-left',p.toFixed(1)+'%');}
function save(p){try{p===null?localStorage.removeItem(KEY):localStorage.setItem(KEY,p.toFixed(1))}catch(e){}}
function redraw(){if(raf)return;raf=requestAnimationFrame(function(){raf=0;window.dispatchEvent(new Event('resize'));});}
function clamp(px,w){return Math.min(Math.max(px,320),Math.max(320,w-376))/w*100;}
try{var v=parseFloat(localStorage.getItem(KEY));if(v>0&&v<100)apply(v);}catch(e){}
document.addEventListener('pointerdown',function(e){var bar=e.target.closest&&e.target.closest('.kcm-er-bar');if(!bar||e.button)return;
 e.preventDefault();var box=bar.parentElement,last=null;bar.classList.add('drag');try{bar.setPointerCapture(e.pointerId)}catch(x){}
 function move(ev){var r=box.getBoundingClientRect();last=clamp(ev.clientX-r.left-8,r.width);apply(last);redraw();}
 function up(){document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',up);document.removeEventListener('pointercancel',up);
  bar.classList.remove('drag');if(last!==null)save(last);redraw();}
 document.addEventListener('pointermove',move);document.addEventListener('pointerup',up);document.addEventListener('pointercancel',up);});
document.addEventListener('dblclick',function(e){if(e.target.closest&&e.target.closest('.kcm-er-bar')){root.style.removeProperty('--kcm-er-left');save(null);redraw();}});
document.addEventListener('keydown',function(e){var bar=e.target.closest&&e.target.closest('.kcm-er-bar');
 if(!bar||(e.key!=='ArrowLeft'&&e.key!=='ArrowRight'))return;e.preventDefault();var box=bar.parentElement,r=box.getBoundingClientRect();
 var p=clamp(box.querySelector('.kcm-erwrap').getBoundingClientRect().width+(e.key==='ArrowLeft'?-32:32),r.width);apply(p);save(p);redraw();});
})();}</script>"""


def dot_kind(x: dict, now) -> str:
    """지도 점 색 — 값이 없거나 병원 입력이 오래됐으면 병상 수와 상관없이 회색"""
    mins = er.age_minutes(x["at"], now)
    if x["hvec"] is None or mins is None or mins >= er.OLD_MIN:
        return "unknown"
    return "ok" if x["hvec"] > 0 else "zero"


def popup_html(x: dict, place: dict, now) -> str:
    lat, lon = place["pos"]
    label = quote(x["name"].replace(",", " "), safe="")
    links = " · ".join(f'<a href="https://map.kakao.com/link/{kind}/{label},{lat},{lon}" target="_blank" rel="noopener noreferrer">{text}</a>'
                       for kind, text in [("map", "카카오맵에서 보기"), ("to", "길찾기")])
    bed = "정보 없음" if x["hvec"] is None else str(x["hvec"])
    mins = er.age_minutes(x["at"], now)
    when = "입력 시각 확인 불가" if mins is None else f'{x["at"]:%m-%d %H:%M} 입력' + (" · 오래된 정보" if mins >= er.OLD_MIN else "")
    return (f'<b>{html.escape(x["name"])}</b><br>{html.escape(place["addr"])}<br>'
            f'{er.BEDS[0][1]}: <b>{bed}</b> ({when})<br>{er.TEL_LABEL}: {_tel(x["tel"])}<br>{links}')


def _km(a: tuple, b: tuple) -> float:
    return math.hypot((a[0] - b[0]) * 111.0, (a[1] - b[1]) * 111.0 * math.cos(math.radians((a[0] + b[0]) / 2)))


def bounds(points: list) -> list:
    return [[min(p[0] for p in points), min(p[1] for p in points)], [max(p[0] for p in points), max(p[1] for p in points)]]


def core_points(points: list) -> list:
    """처음 화면에 크게 보여 줄 ‘모인 곳’ — 섬처럼 멀리 떨어진 곳 때문에 지도가 작아질 때만 일부를 고른다.
    그렇게 해도 지도가 크게 달라지지 않으면 전체를 돌려준다."""
    if len(points) < 4:
        return points
    center = (median(p[0] for p in points), median(p[1] for p in points))
    dist = [_km(p, center) for p in points]
    limit = max(median(dist) * 3, 10.0)
    core = [p for p, d in zip(points, dist) if d <= limit]
    if len(core) < max(3, len(points) * 0.6) or _km(*bounds(core)) > _km(*bounds(points)) * 0.6:
        return points
    return core


def table_html(items: list, now, places: dict | None = None) -> str:
    """좁은 화면에서는 CSS가 병원별 카드로 바꾼다 — 칸 이름은 data-l 로 함께 넣는다"""
    titles = ["의료기관", er.TEL_LABEL, *[t for _, t in er.BEDS], "병원 입력 시각"]
    head = "".join(f"<th>{t}</th>" for t in titles)
    body = ""
    for x in items:
        pin = (f'<br><button type="button" class="kcm-er-pin" data-erpin="{html.escape(x["id"], quote=True)}">지도에서 보기</button>'
               if places and x["id"] in places else "")
        cells = [f'<span class="nmtxt">{html.escape(x["name"])}</span>{pin}', _tel(x["tel"]), *[_bed(x[k]) + f'<span class="material-icons kcm-er-ic" aria-hidden="true">{BED_ICON[k]}</span>' for k, _ in er.BEDS], _entered(x["at"], now)]
        kinds = {0: ' class="nm"', 1: ' class="wide"', len(cells) - 1: ' class="wide"',
                 **{i + 2: f' class="bed b-{k}"' for i, (k, _) in enumerate(er.BEDS)}}
        short = {len(cells) - 1: "입력"}          # 카드에서 한 줄에 들어가게 (표 머리글은 그대로)
        body += "<tr>" + "".join(f'<td{kinds.get(i, "")} data-l="{short.get(i, titles[i])}">{c}</td>' for i, c in enumerate(cells)) + "</tr>"
    return f'<table class="kcm-er"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


@ui.page("/er")
def er_page() -> None:
    if not require_login():          # 시스템 관리자, 또는 시스템 관리자가 ‘응급의료기관’을 따로 허용한 계정 (perms.can_open)
        return
    layout("er")
    ui.add_css(_CSS)
    ui.add_head_html(_PIN_JS)
    ui.add_head_html(_BAR_JS)
    ui.add_head_html(_FIT_JS)
    st = {"got": None, "busy": False, "seq": 0, "map": None, "pins": {}, "bigbtn": None, "bigstale": None, "sido": None}

    with ui.column().classes("w-full gap-3").style("max-width:1600px"):
        with ui.column().classes("kcm-er-top w-full gap-3"):
            ui.label("응급의료기관 조회 (시험판)").classes("kcm-h1")
            ui.html('<div class="kcm-er-warn"><b>이송 · 전원 전에는 반드시 해당 응급실에 전화로 확인하세요.</b><br>'
                    '화면의 번호는 <b>기관 대표전화</b>입니다. 전화해서 응급실 연결을 요청하세요. '
                    '참고용 시험 화면이며 실제 병상 상황과 다를 수 있습니다. '
                    '위급한 상황은 <b>119</b>에 연락하세요.</div>').classes("w-full")
            with ui.column().classes("kcm-card w-full gap-2"):
                with ui.row().classes("w-full items-center gap-2"):
                    sidobox.create()
                    gugun = ui.input("시 · 군 · 구 (선택)", placeholder="예: 강남구").props("outlined dense maxlength=20").style("min-width:220px")
                    btn = ui.button("조회", icon="search", on_click=lambda: search()).props("no-caps unelevated color=primary")
                    note = ui.label("").classes("text-muted").style("font-size:12px;flex:1 1 300px;line-height:1.45")
                if not er.api_key():
                    ui.label("인증키가 설정되지 않아 조회할 수 없습니다. 서버 환경변수 DATA_GO_KR_KEY를 설정하세요.") \
                        .style("color:var(--bad);font-size:13px")
                    btn.disable()
            msg = ui.label("시 · 도를 선택하고 ‘조회’를 누르세요.").classes("text-muted")
            stale = ui.label("").style("color:var(--bad);font-weight:700;font-size:15px")
            stale.set_visibility(False)
        split = ui.element("div").classes("kcm-er-split nomap")          # 결과가 없을 때는 좌우 배치 · 조절 막대를 쓰지 않는다
        with split:
            wrap = ui.element("div").classes("kcm-erwrap")
            wrap.set_visibility(False)
            ui.element("div").classes("kcm-er-bar").props('role="separator" aria-orientation="vertical" tabindex="0" '
                                                          'aria-label="목록과 지도의 폭 조절" title="좌우로 끌어 폭 조절 · 두 번 눌러 처음 폭"')
            maparea = ui.column().classes("kcm-er-mappane w-full gap-1")
            maparea.set_visibility(False)
        with ui.element("div").classes("kcm-er-foot"):
            ui.label("0 이하의 값은 빨간색으로 표시합니다. 음수의 뜻은 활용가이드에 설명이 없으니 전화로 확인하세요.") \
                .classes("text-muted").style("font-size:12px")
            ui.label(f"출처: {er.SOURCE} · 항목 이름 기준: {er.GUIDE}").classes("text-muted").style("font-size:12px")

    def show_count() -> None:
        note.set_text(f"조회 결과는 저장하지 않습니다. 같은 지역은 {er.CACHE_SEC}초 동안 받아 둔 결과를 보여 줍니다. "
                      f"오늘 이 서버의 API 호출 {er.calls_today()}회 (서버를 다시 켜면 0부터)")

    def clear(text: str, bad: bool = False) -> None:
        st.update(got=None, map=None, pins={}, bigbtn=None, bigstale=None)
        maparea.clear()
        maparea.classes(remove="big")
        maparea.set_visibility(False)
        split.classes(add="nomap")
        wrap.clear()
        wrap.set_visibility(False)
        stale.set_visibility(False)
        msg.set_text(text)
        msg.style("color:var(--bad);font-weight:700" if bad else "color:var(--muted);font-weight:400")

    def region_changed() -> None:                  # 다른 지역의 결과가 남아 있지 않게
        st["seq"] += 1
        clear("‘조회’를 누르세요.")

    def pick_sido(e) -> None:
        value = e.args if e.args in er.SIDO else None              # 목록에 있는 정식 이름만 받는다
        if value != st["sido"]:
            st["sido"] = value
            region_changed()
    ui.on("kcm_sido", pick_sido)
    gugun.on_value_change(lambda _: region_changed())

    async def search() -> None:
        if st["busy"]:
            return
        u = user()
        if not u or "er" not in my_menus(u):        # 화면을 열어 둔 사이에 권한이 꺼졌으면 조회하지 않는다
            clear("응급의료기관 조회 권한이 없습니다. 시스템 관리자에게 문의하세요.", True)
            return
        st["busy"] = True
        btn.disable()
        seq = st["seq"]
        sido = st["sido"]
        area = f"{sido or ''} {(gugun.value or '').strip()}".strip()
        clear("조회 중입니다…")
        try:
            got = await run.io_bound(er.fetch, sido, gugun.value)
            if seq != st["seq"]:
                return
            if not got["items"]:
                clear(f"{area}: 결과가 없습니다. 시 · 군 · 구 이름을 확인하세요. 결과가 없다고 응급의료기관이 없다는 뜻은 아닙니다.")
                return
            places, map_error = {}, ""
            try:                       # 위치를 못 받아도 병상 목록은 보여 준다
                places = await run.io_bound(er.fetch_places, sido, gugun.value)
            except er.ErError as ex:
                map_error = str(ex)
            if seq != st["seq"]:
                return
            st["got"] = got
            more = f" (전체 {got['total']}곳 중 일부만 표시)" if got["total"] > len(got["items"]) else ""
            msg.set_text(f"{area} · {len(got['items'])}곳{more} · 조회 시각 {got['fetched_at']:%Y-%m-%d %H:%M:%S}")
            msg.style("color:var(--color-text);font-weight:700")
            with wrap:
                ui.html(table_html(got["items"], er.now_kst(), places))
            wrap.set_visibility(True)
            check_age()
            await draw_map(got["items"], places, map_error, seq)
        except er.ErError as ex:
            if seq == st["seq"]:
                clear(f"조회하지 못했습니다. {ex}", bad=True)
        finally:
            st["busy"] = False
            if er.api_key():
                btn.enable()
            show_count()

    async def draw_map(items: list, places: dict, error: str, seq: int) -> None:
        maparea.clear()
        located = [x for x in items if x["id"] in places]
        maparea.set_visibility(True)
        split.classes(remove="nomap") if located else split.classes(add="nomap")
        with maparea:
            if not located:
                ui.label("지도에 표시할 위치가 없습니다. " + (f"위치 조회 실패: {error} " if error else "") + "아래 목록은 사용할 수 있습니다.") \
                    .style("color:var(--warn);font-size:13px;font-weight:700")
                return
            ui.label("이송 · 전원 전에는 반드시 전화로 확인하세요. (‘작게 보기’ 또는 Esc 키로 닫기)") \
                .classes("kcm-er-bigonly on").style("color:var(--bad);font-weight:700;font-size:14px")
            st["bigstale"] = ui.label("").classes("kcm-er-bigonly").style("color:var(--bad);font-weight:700;font-size:15px")
            ui.html('<div style="font-size:12.5px;line-height:1.8">점 색은 <b>응급실 일반병상</b> 값입니다.'
                    + "".join(f'<span class="kcm-er-dot" style="background:{DOT[k]}"></span>{t}' for k, t in [
                        ("ok", "1 이상"), ("zero", "0 이하"), ("unknown", f"정보 없음 · 입력한 지 {er.OLD_MIN}분 이상")])
                    + " &nbsp; <b>점 색만 보고 이송을 판단하지 마세요.</b>"
                    + (f" 위치 정보가 없는 {len(items) - len(located)}곳은 지도에 없고 목록에만 있습니다." if len(located) < len(items) else "")
                    + "</div>")
            points = [places[x["id"]]["pos"] for x in located]
            core = core_points(points)
            if len(core) < len(points):             # 일부를 크게 보여 줄 때는 나머지가 있다는 것을 반드시 알린다
                with ui.row().classes("w-full items-center gap-2"):
                    ui.button("모인 곳 크게 보기", icon="zoom_in", on_click=lambda: fit(core)).props("outline dense no-caps size=sm")
                    ui.button(f"전체 보기 ({len(points)}곳)", icon="zoom_out_map", on_click=lambda: fit(points)).props("outline dense no-caps size=sm")
                    ui.label(f"처음 화면은 병원이 모인 곳입니다. 떨어진 {len(points) - len(core)}곳은 ‘전체 보기’로 확인하세요.") \
                        .style("font-size:12.5px;font-weight:700;color:var(--warn)")
            with ui.element("div").classes("kcm-er-mapbox"):
                m = ui.leaflet(center=core[0], zoom=11).classes("kcm-ermap")
                st["bigbtn"] = ui.button("지도 크게 보기", icon="fullscreen", on_click=lambda: set_big("big" not in maparea.classes)) \
                    .props("unelevated no-caps size=sm color=primary").classes("kcm-er-bigbtn")
            m.clear_layers()                       # 기본 배경 대신 OpenStreetMap이 안내하는 주소를 쓴다
            m.tile_layer(url_template="https://tile.openstreetmap.org/{z}/{x}/{y}.png", options={
                "maxZoom": 19, "attribution": '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'})
            now = er.now_kst()
            pins = {}
            for x in located:
                color = DOT[dot_kind(x, now)]
                layer = m.generic_layer(name="circleMarker", args=[list(places[x["id"]]["pos"]), {
                    "radius": 9, "color": "#ffffff", "weight": 2, "fillColor": color, "fillOpacity": 0.95}])
                pins[x["id"]] = (layer, places[x["id"]]["pos"], popup_html(x, places[x["id"]], now))
        try:
            await m.initialized()
        except Exception:  # noqa: BLE001      # 화면을 벗어난 경우 등
            return
        if seq != st["seq"]:
            return
        st.update(map=m, pins=pins)
        for layer, _, content in pins.values():
            layer.run_method("bindPopup", content, {"maxWidth": 260, "autoPanPaddingTopLeft": [54, 64], "autoPanPaddingBottomRight": [12, 24]})
        fit(core)
        check_age()

    def fit(points: list) -> None:
        if st["map"]:
            st["map"].run_map_method("fitBounds", bounds(points), {"padding": [30, 30], "maxZoom": 15, "animate": False})

    def show_pin(e) -> None:
        m, hit = st["map"], st["pins"].get(str(e.args))
        if not m or not hit:
            return
        layer, pos, _ = hit
        m.run_map_method("invalidateSize")          # 폭을 바꾼 뒤에도 지금 크기를 기준으로 가운데에 오게
        m.run_map_method("setView", list(pos), 16, {"animate": False})
        layer.run_method("closePopup")              # 열려 있던 말풍선도 지금 지도 크기에 맞춰 자리를 다시 잡게
        layer.run_method("openPopup")
        ui.run_javascript(f"document.getElementById('{m.html_id}')?.scrollIntoView({{behavior:'smooth',block:'nearest'}})")
    ui.on("kcm_er_pin", show_pin)

    async def set_big(on: bool) -> None:
        m, button = st["map"], st["bigbtn"]
        if not m or not button:
            return
        maparea.classes(add="big") if on else maparea.classes(remove="big")
        button.set_text("작게 보기" if on else "지도 크게 보기")
        button.props(f"icon={'fullscreen_exit' if on else 'fullscreen'}")
        await asyncio.sleep(0.25)                  # 크기가 바뀐 뒤에 지도에 알려야 빈 곳 없이 그려진다
        m.run_map_method("invalidateSize")
    ui.on("kcm_er_esc", lambda: set_big(False))

    def check_age() -> None:
        got = st["got"]
        old = bool(got) and (er.now_kst() - got["fetched_at"]).total_seconds() >= er.RESULT_SEC
        stale.set_text(f"조회한 지 {er.RESULT_SEC // 60}분이 넘은 결과입니다. 다시 조회하세요." if old else "")
        stale.set_visibility(old)
        if st["bigstale"]:                         # 크게 보기에서는 위의 경고가 가려지므로 지도 위에도 띄운다
            st["bigstale"].set_text(stale.text)
            st["bigstale"].classes(add="on") if old else st["bigstale"].classes(remove="on")
        wrap.classes(add="stale") if old else wrap.classes(remove="stale")
        if st["map"]:
            st["map"].classes(add="stale") if old else st["map"].classes(remove="stale")

    gugun.on("keydown.enter", lambda: search())
    ui.timer(10, check_age)
    show_count()
