"""검색창 — 브라우저의 기본 입력창을 그대로 쓴다 (검색 · 코드 생성 / 3권 색인 / KCD 데이터 목록 검색).

화면 라이브러리가 값을 관리하는 입력창은 한글 조합 중에 값이 늦게 전달되고, 화면이 갱신될 때 예전 값을 다시 써넣어
치던 글자가 사라질 수 있다. 여기서는 입력창에 값을 묶지 않는다:
· 앱은 글자를 ‘읽기만’ 한다 (input · compositionupdate 이벤트 — 조합 중인 글자도 바로 전달).
· 앱이 글자를 바꾸는 것은 사용자가 단추를 눌렀을 때(예시 · 지우기)뿐이다.
"""
from __future__ import annotations

import json
import re

from nicegui import ui

CSS = (
    ".kcm-sx{display:flex;align-items:center;gap:8px;min-width:0;border:1px solid var(--color-divider);border-radius:8px;background:var(--surface);padding:0 6px 0 12px;height:40px}"
    ".kcm-sx:focus-within{border-color:var(--color-accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--color-accent) 30%,transparent)}"
    ".kcm-sx input{flex:1 1 auto;min-width:0;height:100%;border:0;outline:0;background:transparent;color:var(--color-text);font:inherit;font-size:14.5px}"
    ".kcm-sx input::placeholder{color:var(--muted);opacity:.85}"
    ".kcm-sx>.q-icon{color:var(--color-accent);font-size:22px;flex:none}"
    ".kcm-sx .q-btn{color:var(--muted);flex:none;visibility:hidden}"
    ".kcm-sx:has(input:not(:placeholder-shown)) .q-btn{visibility:visible}"
)

JS = """(function(){if(window.__kcmLive)return;window.__kcmLive=1;var timers={};
['input','compositionupdate','compositionend'].forEach(function(n){document.addEventListener(n,function(e){
 var el=e.target;if(!el||el.tagName!=='INPUT'||!el.hasAttribute('data-kcm-live'))return;var k=el.getAttribute('data-kcm-live');
 setTimeout(function(){clearTimeout(timers[k]);timers[k]=setTimeout(function(){emitEvent('kcm_live_'+k,{v:el.value})},180)},0);},true);});})();"""


def settled(text: str) -> str:
    """조합 중이라 끝에 남은 낱자(당ㄴ → 당)를 뗀 검색어"""
    return re.sub(r"[ㄱ-ㅣ]+$", "", str(text or "").strip()).strip()


class SearchBox:
    def __init__(self, name: str, placeholder: str, on_text, classes: str = "", autofocus: bool = False):
        """on_text(글자): 사용자가 입력하는 동안 불린다 (async 함수도 가능)"""
        self.value = ""
        self._on_text = on_text
        with ui.element("div").classes(("kcm-sx " + classes).strip()) as self.root:
            ui.icon("search")
            self.el = ui.element("input").mark(f"sbox-{name}")
            self.el.searchbox = self                       # 자동 시험에서 쓴다
            self.el._props.update({"type": "text", "placeholder": placeholder, "data-kcm-live": name,
                                   "autocomplete": "off", "spellcheck": "false", "aria-label": placeholder})
            if autofocus:
                self.el._props["autofocus"] = True
            ui.button(icon="cancel", on_click=lambda: self._clear()).props("flat round dense size=sm").tooltip("지우기")
        ui.on(f"kcm_live_{name}", self._typed)

    def _typed(self, e):
        self.value = str((e.args or {}).get("v", ""))
        return self._on_text(self.value)

    def _clear(self):
        self.set("")
        return self._on_text("")

    def set(self, text: str) -> None:
        """단추를 눌러 검색어를 바꿀 때만 쓴다 — 입력창의 글자를 직접 바꾼다"""
        self.value = text
        self.el.client.run_javascript(
            f"var e=document.getElementById('{self.el.html_id}'); if(e){{e.value={json.dumps(text)}; e.focus();}}")
