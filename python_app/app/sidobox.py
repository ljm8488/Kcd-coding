"""시 · 도 입력 칸 — 입력해서 찾거나 눌러서 고른다.

Quasar 선택 부품은 한글을 조합하는 중에 화면을 다시 그리면 입력하던 글자가 지워져서 쓰지 않는다.
여기서는 브라우저의 기본 입력칸을 그대로 두고, **스크립트는 입력 중인 글자를 바꾸지 않고** 아래 목록만 거른다.
글자는 자모로 풀어 비교하므로 조합 중인 글자(ㅊ → 추 → 충)에서도 목록이 좁혀진다.
고른 값은 'kcm_sido' 알림으로 서버에 보낸다 (고르지 않은 상태는 빈 문자열).
"""
from __future__ import annotations

import html

from nicegui import ui

from . import er

# 줄인 이름이 정식 이름 속에 이어지지 않는 곳은 목록에 줄인 이름을 함께 보여 줘야 찾아진다.
SHORT = {"충청북도": "충북", "충청남도": "충남", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남"}
OPTIONS = {s: f"{s} ({SHORT[s]})" if s in SHORT else s for s in er.SIDO}


def markup() -> str:
    items = "".join(
        f'<li role="option" aria-selected="false" data-v="{html.escape(v)}" data-k="{html.escape(v)}|{SHORT.get(v, "")}">{html.escape(label)}</li>'
        for v, label in OPTIONS.items())
    return ('<div class="kcm-combo">'
            '<input type="text" role="combobox" aria-expanded="false" aria-autocomplete="list" aria-label="시 · 도" '
            'placeholder="시 · 도 (입력하거나 눌러서 선택)" autocomplete="off" spellcheck="false">'
            '<button type="button" tabindex="-1" aria-label="시 · 도 목록 열기">▾</button>'
            f'<ul role="listbox" hidden>{items}</ul><div class="none" hidden>맞는 시 · 도가 없습니다.</div></div>')


CSS = """.kcm-combo{position:relative;width:270px;max-width:100%}
.kcm-combo input{width:100%;height:40px;box-sizing:border-box;padding:0 36px 0 12px;font:inherit;font-size:15px;color:var(--color-text);
 background:transparent;border:1px solid var(--color-divider);border-radius:8px;outline:none;caret-color:var(--color-text)}
.kcm-combo input::placeholder{color:var(--muted);font-size:13.5px}
.kcm-combo input:focus{border:2px solid var(--color-accent);padding-left:11px}
.kcm-combo>button{position:absolute;right:2px;top:2px;width:32px;height:36px;border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:15px}
.kcm-combo ul,.kcm-combo .none{position:absolute;z-index:3000;left:0;right:0;top:44px;margin:0;padding:4px 0;list-style:none;background:var(--surface);
 border:1px solid var(--color-accent);border-radius:8px;box-shadow:0 12px 30px rgba(0,0,0,.45)}
.kcm-combo ul{max-height:300px;overflow-y:auto}
.kcm-combo li{padding:8px 12px;font-size:14.5px;cursor:pointer;color:var(--color-text)}
.kcm-combo li:hover,.kcm-combo li.act{background:var(--surface-2);box-shadow:inset 3px 0 0 var(--color-accent)}
.kcm-combo .none{padding:9px 12px;font-size:13px;color:var(--muted)}
.kcm-combo [hidden]{display:none!important}"""

JS = r"""<script>if(!window.__kcmSido){window.__kcmSido=1;(function(){
var CHO='ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ',
JUNG=['ㅏ','ㅐ','ㅑ','ㅒ','ㅓ','ㅔ','ㅕ','ㅖ','ㅗ','ㅗㅏ','ㅗㅐ','ㅗㅣ','ㅛ','ㅜ','ㅜㅓ','ㅜㅔ','ㅜㅣ','ㅠ','ㅡ','ㅡㅣ','ㅣ'],
JONG=['','ㄱ','ㄲ','ㄱㅅ','ㄴ','ㄴㅈ','ㄴㅎ','ㄷ','ㄹ','ㄹㄱ','ㄹㅁ','ㄹㅂ','ㄹㅅ','ㄹㅌ','ㄹㅍ','ㄹㅎ','ㅁ','ㅂ','ㅂㅅ','ㅅ','ㅆ','ㅇ','ㅈ','ㅊ','ㅋ','ㅌ','ㅍ','ㅎ'];
// 글자를 자모로 풀고, 각 글자가 시작하는 자리를 함께 돌려준다 (글자 중간부터 맞는 것은 제외하기 위해)
function split(s){var out='',starts=[];for(var i=0;i<s.length;i++){var ch=s[i];if(ch===' ')continue;starts.push(out.length);var c=ch.charCodeAt(0)-0xAC00;
 out+=(c>=0&&c<11172)?CHO[Math.floor(c/588)]+JUNG[Math.floor(c%588/28)]+JONG[c%28]:ch;}return{t:out,starts:starts};}
function match(keys,q){var n=split(q).t;if(!n)return true;return keys.split('|').some(function(k){var h=split(k);
 return h.starts.some(function(p){return h.t.indexOf(n,p)===p;});});}
function parts(box){return{input:box.querySelector('input'),list:box.querySelector('ul'),none:box.querySelector('.none'),items:[].slice.call(box.querySelectorAll('li'))};}
function visible(p){return p.items.filter(function(li){return!li.hidden;});}
function active(p,li){p.items.forEach(function(x){x.classList.toggle('act',x===li);x.setAttribute('aria-selected',x===li?'true':'false');});
 if(li)li.scrollIntoView({block:'nearest'});}
function send(box,v){if((box.dataset.sent||'')!==v){box.dataset.sent=v;emitEvent('kcm_sido',v);}}
function show(box,q){var p=parts(box),n=0;p.items.forEach(function(li){li.hidden=!match(li.dataset.k,q);if(!li.hidden)n++;});
 p.list.hidden=!n;p.none.hidden=!!n;p.input.setAttribute('aria-expanded','true');active(p,q&&n?visible(p)[0]:null);}
function hide(box){var p=parts(box);p.list.hidden=true;p.none.hidden=true;p.input.setAttribute('aria-expanded','false');active(p,null);}
function choose(box,li){var p=parts(box);p.input.value=li.textContent;box.dataset.label=li.textContent;hide(box);send(box,li.dataset.v);}
function typed(box){var v=box.querySelector('input').value;return v===(box.dataset.label||'')?'':v;}
function boxOf(e){return e.target.closest&&e.target.closest('.kcm-combo');}
document.addEventListener('input',function(e){var box=boxOf(e);if(!box)return;box.dataset.label='';send(box,'');show(box,e.target.value);});
document.addEventListener('focusin',function(e){var box=boxOf(e);if(!box||e.target.tagName!=='INPUT')return;show(box,typed(box));
 if(box.dataset.label)setTimeout(function(){e.target.select();},0);});
document.addEventListener('focusout',function(e){var box=boxOf(e);if(!box||box.contains(e.relatedTarget))return;var q=typed(box);
 if(q){show(box,q);var v=visible(parts(box));if(v.length===1)choose(box,v[0]);}          // 한 곳만 맞으면 그곳으로
 hide(box);});
document.addEventListener('mousedown',function(e){var box=boxOf(e);if(!box)return;var li=e.target.closest('li');
 if(li){e.preventDefault();choose(box,li);return;}
 if(e.target.closest('button')){e.preventDefault();var p=parts(box);if(!p.list.hidden){hide(box);}else{p.input.focus();show(box,'');}return;}
 if(e.target.tagName==='INPUT'&&parts(box).list.hidden&&document.activeElement===e.target)show(box,typed(box));
 if(e.target.closest('ul'))e.preventDefault();});
document.addEventListener('keydown',function(e){var box=boxOf(e);if(!box)return;var p=parts(box),v=visible(p),i=v.indexOf(box.querySelector('li.act'));
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(p.list.hidden){show(box,typed(box));return;}
  if(v.length)active(p,v[(i+(e.key==='ArrowDown'?1:-1)+v.length)%v.length]);}
 else if(e.key==='Enter'){e.preventDefault();
  // 한글 조합 중의 Enter는 글자가 확정된 뒤에 처리한다
  setTimeout(function(){var li=box.querySelector('li.act:not([hidden])');if(li&&!parts(box).list.hidden)choose(box,li);},30);}
 else if(e.key==='Escape'){hide(box);}});
})();}</script>"""


def create() -> None:
    """화면에 칸을 만든다. 고른 값은 ui.on('kcm_sido', …) 로 받는다."""
    ui.add_css(CSS)
    ui.add_head_html(JS)
    ui.html(markup())
