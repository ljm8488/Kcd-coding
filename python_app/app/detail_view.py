"""정밀 분석 — 현재 화면 위에 팝업으로 띄운다 (뒤 화면의 검색어 · 결과 · 스크롤은 그대로).

· open_detail(code): 어느 화면에서나 부른다. 팝업 안에서 다른 코드를 누르면 같은 창의 내용만 바뀌고 ‘이전 코드’로 돌아온다.
· Body: 팝업과 /detail 직접 접속 화면이 같은 내용을 쓴다.
"""
from __future__ import annotations

import datetime as _dt
import time

from nicegui import background_tasks, run, ui

from . import gemini, kcd_gate, rules

# 팝업 창 공통 모양 (인쇄 · 미리보기 창과 정밀 분석 창이 함께 쓴다) — 배경과 구분되는 테두리 · 그림자 · 색 있는 제목줄, 가장자리 크기 조절 손잡이
POPUP_CSS = (
    ".kcm-printdlg{width:min(1060px,96vw);height:min(84vh,800px);min-width:min(600px,98vw);min-height:440px;max-width:98vw!important;max-height:96vh!important;"
    "overflow:hidden;display:flex;flex-direction:column;gap:10px;padding:0 18px 16px;border:2px solid var(--color-accent);border-radius:14px;"
    "background:color-mix(in srgb,var(--surface) 90%,var(--color-accent) 10%)!important;"
    "box-shadow:0 28px 80px rgba(0,0,0,.7),0 0 0 6px color-mix(in srgb,var(--color-accent) 22%,transparent)!important}"
    ".q-dialog:has(.kcm-printdlg) .q-dialog__backdrop{background:rgba(4,7,11,.74)!important;backdrop-filter:blur(2px)}"
    ".kcm-printhead{margin:0 -18px;padding:12px 18px;background:var(--a200);border-bottom:1px solid var(--a300);color:var(--a900);"
    "cursor:move;user-select:none;touch-action:none}"
    ".kcm-rz{position:absolute;z-index:6;touch-action:none}"
    ".kcm-rz-n{top:0;left:14px;right:14px;height:7px;cursor:ns-resize}.kcm-rz-s{bottom:0;left:14px;right:14px;height:7px;cursor:ns-resize}"
    ".kcm-rz-e{right:0;top:14px;bottom:14px;width:7px;cursor:ew-resize}.kcm-rz-w{left:0;top:14px;bottom:14px;width:7px;cursor:ew-resize}"
    ".kcm-rz-ne{top:0;right:0;width:16px;height:16px;cursor:nesw-resize}.kcm-rz-sw{bottom:0;left:0;width:16px;height:16px;cursor:nesw-resize}"
    ".kcm-rz-nw{top:0;left:0;width:16px;height:16px;cursor:nwse-resize}.kcm-rz-se{bottom:0;right:0;width:16px;height:16px;cursor:nwse-resize}"
    # 정밀 분석 창
    ".q-card.kcm-detaildlg{width:min(1120px,94vw);height:min(90vh,920px)}"
    ".kcm-detailbody{flex:1 1 0;min-height:0;overflow:auto;width:100%;padding:2px 4px 6px 0}"
    ".kcm-detailbody>*{flex:none}"
    ".kcm-dgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:12px;width:100%;align-items:start}"
    ".kcm-dline{display:grid;grid-template-columns:76px minmax(0,1fr);gap:10px;align-items:baseline;width:100%;padding:3px 4px;border-radius:6px;cursor:pointer}"
    ".kcm-dline:hover{background:var(--surface-2)}"
    # ‘정밀 분석’ 입체 버튼 — 검색 결과(카드 · 목록)와 KCD 데이터 목록에서 같은 모양
    ".q-btn.kcm-3d,button.kcm-3d,button.kcm-sb[data-kact=detail]{display:inline-flex;align-items:center;justify-content:center;white-space:nowrap;cursor:pointer;"
    "min-height:28px;padding:2px 12px!important;border-radius:7px!important;font-weight:600;color:#fff!important;"
    "border:1px solid color-mix(in srgb,var(--color-accent) 86%,#000)!important;"
    "background:linear-gradient(180deg,color-mix(in srgb,var(--color-accent) 96%,#fff) 0%,color-mix(in srgb,var(--color-accent) 92%,#000) 100%)!important;"
    "box-shadow:inset 0 1px 0 rgba(255,255,255,.14),0 1px 2px rgba(0,0,0,.28)!important;transition:transform .08s,box-shadow .08s,filter .12s}"
    ".q-btn.kcm-3d::before{box-shadow:none!important}"
    ".q-btn.kcm-3d:hover,button.kcm-3d:hover,button.kcm-sb[data-kact=detail]:hover{filter:brightness(1.08);box-shadow:inset 0 1px 0 rgba(255,255,255,.14),0 2px 4px rgba(0,0,0,.3)!important}"
    ".q-btn.kcm-3d:active,button.kcm-3d:active,button.kcm-sb[data-kact=detail]:active{transform:translateY(1px);box-shadow:inset 0 1px 2px rgba(0,0,0,.28)!important}"
    ".q-btn.kcm-3d:focus-visible,button.kcm-3d:focus-visible,button.kcm-sb[data-kact=detail]:focus-visible{outline:2px solid var(--color-accent);outline-offset:2px}"
    # 청구 가능 여부 — 코드 옆에 크게
    ".kcm-bill{display:inline-flex;align-items:center;gap:10px;padding:8px 18px 8px 14px;border-radius:12px;border:2px solid var(--ok);"
    "background:color-mix(in srgb,var(--ok) 18%,var(--surface));color:var(--color-text);line-height:1.3}"
    ".kcm-bill .q-icon{font-size:30px;color:var(--ok)}"
    ".kcm-bill b{display:block;font-size:19px;font-weight:800;letter-spacing:-.01em}"
    ".kcm-bill small{display:block;font-size:11.5px;opacity:.8}"
    ".kcm-bill.no{border-color:var(--warn);background:color-mix(in srgb,var(--warn) 18%,var(--surface))}.kcm-bill.no .q-icon{color:var(--warn)}"
)


# AI 지침은 창을 열면 자동으로 만든다. 같은 코드를 다시 열 때마다 AI를 부르지 않도록 서버 메모리에 하루 보관한다
# (보내는 것은 코드와 KCD 상병명뿐이라 사용자끼리 함께 써도 된다).
AI_DELAY = 0.7            # 이 시간 안에 다른 코드로 넘어가거나 창을 닫으면 AI를 부르지 않는다
AI_TTL = 86400
AI_MAX = 500
_ai_cache: dict[tuple, tuple[float, dict]] = {}


def ai_cache_get(key: tuple) -> dict | None:
    hit = _ai_cache.get(key)
    return dict(hit[1]) if hit and time.monotonic() - hit[0] < AI_TTL else None


def ai_cache_put(key: tuple, state: dict) -> None:
    _ai_cache.pop(key, None)
    while len(_ai_cache) >= AI_MAX:
        _ai_cache.pop(next(iter(_ai_cache)))
    _ai_cache[key] = (time.monotonic(), dict(state))


def _ai_key(code: str, row) -> tuple:
    return code, row.ko, row.en


class Body:
    """한 코드의 정밀 분석 내용을 그린다. AI 지침은 자동으로 만들고, 만든 것은 보관해 다시 요청하지 않는다."""

    def __init__(self, go):
        self.go = go                       # 하위 · 같은 계열 코드를 눌렀을 때 부를 함수
        self.ai: dict[str, dict] = {}      # 코드 → {"busy"} | {"text"} | {"error"}
        self.code = ""
        self.ai_box = None

    def render(self, asked: str) -> None:
        from .main import get_index
        from .phase4 import tree_paths
        idx = get_index()
        fam = rules.get_family(idx)
        gate = kcd_gate.get_gate(idx)
        code = gate.resolve(asked)
        row = gate.rows.get(code)
        self.code = code
        if not row:
            with ui.column().classes("kcm-card w-full gap-1"):
                ui.label(f"요청한 항목은 {kcd_gate.NOT_IN_DATA}입니다. 코드를 표시하지 않습니다.").style("color:var(--warn);font-weight:700")
                ui.label(f"기준 데이터: {kcd_gate.source_label()}").classes("text-sm text-muted")
            return

        with ui.column().classes("kcm-card w-full gap-1"):
            leaf = not fam.has_child(code)
            with ui.row().classes("w-full items-center gap-4").style("flex-wrap:wrap"):
                ui.label(code).classes("text-3xl font-bold").style("color:var(--accent-hi)")
                with ui.element("div").classes("kcm-bill" + ("" if leaf else " no")).props('role="status"'):
                    ui.icon("check_circle" if leaf else "warning")
                    with ui.element("div"):
                        ui.html("<b>최말단 코드 — 청구 가능</b>" if leaf else "<b>하위 세분류 필요 — 이 코드로는 청구 불가</b>")
                        ui.html("<small>KCD 데이터에 하위 코드가 없는 것을 기준으로 판단합니다</small>" if leaf
                                else "<small>최말단 코드까지 지정해야 청구할 수 있습니다 (아래 ‘하위 세분류’에서 선택)</small>")
            ui.label(row.ko).classes("text-lg font-semibold")
            if row.en:
                ui.label(row.en).classes("text-sm text-muted")
            if row.syn:
                with ui.expansion(f"KCD 데이터의 동의어 · 포함 용어 {len(row.syn)}개", value=len(row.syn) <= 6).props("dense").classes("w-full text-sm"):
                    for s_ in row.syn:
                        ui.label("· " + s_).classes("text-sm text-muted")
            ui.label(f"출처: {kcd_gate.source_label()}").classes("text-sm").style("color:var(--ok)")

            def to_favs() -> None:
                from .phase3 import add_fav
                ui.notify("코드집에 담았습니다." if add_fav(code, row.ko) else "이미 코드집에 있습니다.")

            def to_hist() -> None:
                from .phase3 import add_history
                add_history(code, code, row.ko, "", "정밀 분석")
                ui.notify("이력에 기록했습니다.", type="positive")
            with ui.row().classes("gap-2 pt-2"):
                ui.button("코드집에 담기", icon="star", on_click=to_favs).props("no-caps outline")
                ui.button("이력에 기록", icon="history", on_click=to_hist).props("no-caps outline")

        with ui.column().classes("kcm-card w-full gap-2"):
            ui.label("AI 코딩 지침").classes("font-semibold")
            self.ai_box = ui.column().classes("w-full gap-2")
            if code not in self.ai:
                kept = ai_cache_get(_ai_key(code, row))
                if kept:
                    self.ai[code] = kept
                else:                              # 이 타이머는 다른 코드로 넘어가면 함께 지워진다
                    ui.timer(AI_DELAY, lambda c=code: background_tasks.create(self._ask(gate, c)), once=True)
        self._draw_ai(gate)

        def code_list(title: str, sub: str, codes: list[str], empty: str) -> None:
            with ui.column().classes("kcm-card gap-1").style("min-width:0"):
                ui.label(title).classes("font-semibold")
                ui.label(sub).classes("text-muted").style("font-size:11px")
                if not codes:
                    ui.label(empty).classes("text-sm text-muted")
                for k in codes:
                    with ui.element("div").classes("kcm-dline").on("click", lambda _, k=k: self.go(k)):
                        ui.label(k).classes("font-bold").style("color:var(--accent-hi)")
                        ui.label(fam.names.get(k, "")).classes("text-sm")

        with ui.element("div").classes("kcm-dgrid"):
            code_list("하위 세분류", "KCD 데이터에서 이 코드로 시작하는 항목", fam.children(code)[:60], "하위 코드가 없습니다.")
            root = code[:3]
            code_list("같은 계열 코드", "KCD 데이터에서 앞 3자리가 같은 항목",
                      [k for k in fam.keys if k.startswith(root) and k != code and not fam.has_child(k)][:40], "같은 계열 코드가 없습니다.")

        # 사용 규칙
        with ui.column().classes("kcm-card w-full gap-2"):
            ui.label("사용 규칙 점검").classes("font-semibold")
            notes = []
            for pre, _need, note in rules.RULE_SEX:
                if any(code.startswith(p) for p in pre):
                    notes.append(f"성별 — {note}")
            for pre, _lo, _hi, note in rules.RULE_AGE:
                if any(code.startswith(p) for p in pre):
                    notes.append(f"연령 — {note}")
            np_ = rules.no_primary(code)
            if np_:
                notes.append(f"주진단 불가 — {np_}")
            for a, b, note in rules.RULE_EXCLUSIVE:
                if any(code.startswith(p) for p in a + b):
                    notes.append(f"배타 관계 — {note}")
            if not notes:
                ui.label("해당하는 사전 점검 규칙이 없습니다 (성별·연령 제한 없음, 주진단 가능).").classes("text-sm text-muted")
            for n in notes:
                ui.label("· " + gate.scrub(n)).classes("text-sm")
            ui.label("출처: 앱에 내장된 사전 점검 규칙 (KCD 데이터가 아니므로 심사 기준 원문으로 확인하세요)").classes("text-muted").style("font-size:11px")

        with ui.column().classes("kcm-card w-full gap-1"):
            ui.label("3권 색인에서의 위치").classes("font-semibold")
            ui.label("출처: 등록된 3권 색인 데이터 · 코드는 KCD 데이터에 있는 것만").classes("text-muted").style("font-size:11px")
            paths = tree_paths(code, gate)
            if not paths:
                ui.label("3권 색인에서 이 코드를 찾지 못했습니다.").classes("text-sm text-muted")
            for p in paths:
                ui.label(p).classes("text-sm")

    def _draw_ai(self, gate) -> None:
        code, box = self.code, self.ai_box
        state = self.ai.get(code) or {}
        box.clear()
        with box:
            if state.get("busy") or not state:
                ui.label("AI가 분석 중입니다…").classes("text-sm text-muted")
                ui.linear_progress(show_value=False).props("indeterminate")
                return
            if "text" in state:
                ui.markdown(state["text"]).classes("text-sm")
                found = gate.codes_in(state["text"])
                if found:
                    ui.label(f"글에 나온 코드의 KCD 데이터 상병명 — 출처: {kcd_gate.source_label()}").classes("text-muted").style("font-size:12px;font-weight:600")
                    for c_ in found:
                        ui.label(f"{c_}  {gate.name(c_)}").classes("text-sm")
                ui.label("AI가 쓴 설명은 참고용이며 KCD 데이터가 아닙니다 — 상병명은 위의 KCD 데이터 이름으로 확인하세요.").classes("text-sm text-muted")
                with ui.row().classes("items-center gap-2"):
                    ui.label(f"AI가 만든 시각 {state.get('at', '')}").classes("text-muted").style("font-size:11.5px")
                    ui.button("다시 생성", icon="refresh", on_click=lambda c=code: self._ask(gate, c)).props("flat dense no-caps size=sm")
                return
            ui.label(f"실패 — {state.get('error', '')}").classes("text-sm text-muted")
            ui.button("다시 시도", icon="refresh", on_click=lambda c=code: self._ask(gate, c)).props("no-caps outline")

    async def _ask(self, gate, code: str) -> None:
        if (self.ai.get(code) or {}).get("busy") or self.ai_box is None or self.ai_box.is_deleted:
            return
        row = gate.rows[code]
        self.ai[code] = {"busy": True}
        if self.code == code:
            self._draw_ai(gate)
        sysmsg = ("당신은 한국 병원 심사·코딩 전문가입니다. 주어진 KCD 코드에 대해 코딩 시 주의점을 한국어로 간결히 정리합니다. "
                  "형식: 1) 이 코드가 쓰이는 상황 2) 흔한 오류·삭감 사유 3) 함께/대신 고려할 코드. 각 항목 2~3줄 이내, 불확실하면 확인이 필요하다고 쓰세요.")
        try:
            # 답이 중간에 끊기지 않게 길이 한도를 넉넉히(생각하는 모델은 한도를 생각에도 쓴다), 빠른 모델부터 쓴다
            txt = await run.io_bound(gemini.generate_race, sysmsg, [{"text": f"코드: {code}\n명칭: {row.ko}\n영문: {row.en}"}], 8192)
            self.ai[code] = {"text": gate.scrub(txt),          # AI가 쓴 글에서 KCD 데이터에 없는 코드는 지운다
                             "at": _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).strftime("%m-%d %H:%M")}
            if txt.strip():
                ai_cache_put(_ai_key(code, row), self.ai[code])
        except Exception as ex:  # noqa: BLE001
            self.ai[code] = {"error": str(ex)}
        if self.code == code and self.ai_box is not None and not self.ai_box.is_deleted:
            self._draw_ai(gate)                                # 그 사이 다른 코드를 보고 있으면 보관만 해 둔다


def open_detail(code: str) -> None:
    """현재 화면 위에 정밀 분석 팝업을 연다"""
    from .phase2 import PRINT_DRAG_JS
    stack = [str(code)]
    # 결과 목록이 다시 그려져도 창이 함께 지워지지 않도록 화면의 맨 바깥에 만든다
    with ui.context.client.content:
        with ui.dialog().props("no-backdrop-dismiss") as dlg, ui.card().classes("kcm-printdlg kcm-detaildlg"):
            with ui.row().classes("w-full items-center justify-between no-wrap kcm-printhead").props('title="제목줄을 끌어 창을 옮길 수 있습니다"'):
                with ui.row().classes("items-center gap-3 no-wrap").style("min-width:0"):
                    ui.label("정밀 분석").style("font-family:var(--font-heading);font-weight:700;font-size:18px;white-space:nowrap")
                    back = ui.button("이전 코드", icon="arrow_back", on_click=lambda: step_back()).props("outline dense no-caps").style("flex:none")
                    trail = ui.label("").classes("mono").style("font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0")
                with ui.row().classes("items-center gap-3 no-wrap").style("flex:none"):
                    ui.label("끌어서 이동 · 가장자리로 크기 조절").classes("gt-sm").style("font-size:11.5px;opacity:.8")
                    ui.button(icon="close", on_click=dlg.close).props("flat round dense").tooltip("닫기 (Esc) — 원래 화면으로 돌아갑니다")
            holder = ui.column().classes("kcm-detailbody gap-3 no-wrap")

    def draw() -> None:
        holder.clear()
        with holder:
            body.render(stack[-1])
        back.set_visibility(len(stack) > 1)
        trail.set_text(("… › " if len(stack) > 5 else "") + " › ".join(stack[-5:]))
        # 누른 항목은 위에서 지워졌으므로 ui.run_javascript 대신 창의 접속(client)으로 보낸다
        holder.client.run_javascript(f"var e=document.getElementById('{holder.html_id}'); if(e) e.scrollTop=0")

    def go(k: str) -> None:
        stack.append(k)
        draw()

    def step_back() -> None:
        if len(stack) > 1:
            stack.pop()
            draw()

    body = Body(go)
    dlg.on("hide", dlg.delete)          # 닫으면 지운다 (화면에 창이 쌓이지 않게)
    draw()
    dlg.open()
    with holder:                        # 창이 열린 뒤 이동 · 크기 조절을 붙인다
        ui.timer(0.5, lambda: ui.run_javascript("if(innerWidth>700)" + PRINT_DRAG_JS), once=True)
