"""8단계 — KCD 데이터 목록 검색 (검증용 · ‘조회’의 독립 메뉴)

‘KCD 데이터’ 화면에서 적재해 공용 DB(store.kcd_master)에 저장된 내용을 **그대로** 보여 주고 직접 찾아보게 한다.
용어 사전 풀이 · AI · 비슷한 말 찾기는 쓰지 않는다 — 저장된 글자에 검색어가 들어 있는 항목만 나온다.
"""
from __future__ import annotations

import re

from nicegui import run, ui

from . import detail_view, kcd_gate, store
from .main import layout, require_login
from .search import norm
from .searchbox import SearchBox, settled

PER_PAGE = (50, 100, 200)
FIELDS = {"all": "전체 (코드 · 한글명 · 영문명 · 동의어)", "code": "코드", "ko": "한글명", "en": "영문명"}
_CODE_Q = re.compile(r"[A-Z]\d{0,2}(\.?\d{0,3})?")


def _cell(row: list, i: int) -> str:
    return str(row[i]) if len(row) > i and isinstance(row[i], str) else ""


def digits_of(code) -> int:
    """코드 자릿수 — 알파벳을 포함하고 점은 빼고 센다 (A00 = 3 · A00.0 = 4 · A00.00 = 5)"""
    return len(str(code).strip().rstrip("*†+").replace(".", ""))


def digit_options(rows: list) -> dict[int, str]:
    """데이터에 실제로 있는 자릿수만 고를 수 있게 — {자릿수: 안내 문구}"""
    count: dict[int, int] = {}
    for r in rows:
        count[digits_of(r[0])] = count.get(digits_of(r[0]), 0) + 1
    out = {0: "전체"}
    for n in sorted(count):
        shape = "A" + "0" * min(n - 1, 2) + ("." + "0" * (n - 3) if n > 3 else "")
        out[n] = f"{n}자리 ({shape}) · {count[n]:,}건"
    return out


def browse(rows: list, q: str = "", field: str = "all", letter: str = "", digits: int = 0) -> list[list]:
    """저장된 행에서 조건에 맞는 것만 (저장된 순서 그대로).
    코드는 앞에서부터 일치(점은 있어도 없어도 같음), 이름은 띄어 쓴 낱말이 모두 들어 있어야 한다."""
    out = [r for r in rows if (not letter or str(r[0]).upper().startswith(letter)) and (not digits or digits_of(r[0]) == digits)]
    q = (q or "").strip()
    if not q:
        return out
    qc = q.upper().replace(".", "").replace(" ", "")
    code_like = bool(_CODE_Q.fullmatch(q.upper().replace(" ", "")))
    if field == "code" or (field == "all" and code_like):
        return [r for r in out if str(r[0]).upper().replace(".", "").startswith(qc)]
    words = [norm(w) for w in q.split() if norm(w)]
    if not words:
        return []
    cols = {"ko": (1,), "en": (2,)}.get(field, (0, 1, 2, 3))

    def hit(r: list) -> bool:
        texts = [norm(_cell(r, i)) for i in cols]
        return all(any(w in t for t in texts) for w in words)
    return [r for r in out if hit(r)]


def exact_code(rows: list, q: str) -> tuple[bool, list | None]:
    """검색어가 코드 모양이면 (True, 똑같은 코드의 행 또는 None) — 코드 존재 여부 확인용"""
    c = (q or "").strip().upper()
    if not re.fullmatch(r"[A-Z]\d{2}(\.?\d{1,3})?", c):
        return False, None
    nd = c.replace(".", "")
    return True, next((r for r in rows if str(r[0]).upper() == c or ("." not in c and str(r[0]).upper().replace(".", "") == nd)), None)


@ui.page("/kcd/list")
def kcd_list_page() -> None:
    if not require_login():
        return
    layout("kcdlist")
    data = {"m": store.kcd_master()}
    st = {"q": "", "field": "all", "letter": "", "digits": 0, "page": 1, "per": PER_PAGE[0], "hits": []}

    ui.add_css(""".kcm-kt{width:100%;border-collapse:collapse;font-size:13.5px}
.kcm-kt th{position:sticky;top:0;background:var(--surface-2);text-align:left;font-size:12px;color:var(--muted);padding:8px 10px;border-bottom:1px solid var(--color-divider)}
.kcm-kt td{padding:7px 10px;border-bottom:1px solid var(--color-divider);vertical-align:top;line-height:1.45}
.kcm-kt tbody tr:hover{background:var(--surface-2)}
.kcm-kt .no{color:var(--muted);text-align:right;width:62px}.kcm-kt .cd{font-family:ui-monospace,Menlo,monospace;font-weight:700;color:var(--accent-hi);white-space:nowrap;width:96px}
.kcm-kt .en,.kcm-kt .sy{color:var(--muted)}
.kcm-kt .kcm-3d{font:inherit;font-size:12.5px;font-weight:700}
.kcm-ktwrap{width:100%;overflow:auto;max-height:62vh;border:1px solid var(--color-divider);border-radius:10px;background:var(--surface)}
/* 페이지 이동 — 둥근 화살표(처음 · 이전 | 번호 | 다음 · 마지막), 번호는 네모 단추, 지금 쪽은 주황 테두리 */
.kcm-pager{--pg-line:#a8486a;--pg-on:#e8893b}
.kcm-pager,.kcm-pager .q-pagination__content,.kcm-pager .q-pagination__middle{align-items:center;gap:6px;flex-wrap:nowrap}
.kcm-pager .q-btn{margin:0!important;padding:0!important;min-width:0}
.kcm-pager .q-btn::before{box-shadow:none!important;border:0!important}
.kcm-pager .q-btn:not(.q-pagination__middle .q-btn){width:40px;height:40px;min-height:40px;border-radius:50%!important;
 border:1.5px solid var(--pg-line)!important;background:transparent!important;color:var(--pg-line)!important}
.kcm-pager .q-btn.disabled{opacity:.38!important}
.kcm-pager .q-pagination__middle{margin:0 6px;padding:0 12px;border-left:1.5px solid var(--color-divider);border-right:1.5px solid var(--color-divider)}
.kcm-pager .q-pagination__middle .q-btn{width:auto;min-width:42px!important;height:42px;min-height:42px;padding:0 6px!important;border-radius:9px!important;font-weight:700;font-size:14.5px;
 border:2px solid color-mix(in srgb,var(--muted) 55%,transparent)!important;background:var(--surface-2)!important;color:var(--color-text)!important}
.kcm-pager .q-pagination__middle .q-btn[aria-current]{border-color:var(--pg-on)!important;
 background:color-mix(in srgb,var(--pg-on) 20%,var(--surface))!important;box-shadow:0 0 0 1px var(--pg-on)}
.kcm-pager .q-btn:not(.disabled):hover{filter:brightness(1.18)}
@media (max-width:520px){.kcm-pager,.kcm-pager .q-pagination__content,.kcm-pager .q-pagination__middle{gap:3px}
 .kcm-pager .q-btn:not(.q-pagination__middle .q-btn){width:30px;height:30px;min-height:30px}
 .kcm-pager .q-pagination__middle{margin:0 2px;padding:0 4px}
 .kcm-pager .q-pagination__middle .q-btn{min-width:29px!important;height:34px;min-height:34px;padding:0 2px!important;font-size:13px}}""")

    with ui.column().classes("w-full max-w-6xl gap-3"):
        ui.label("KCD 데이터 목록 검색").classes("kcm-h1")
        ui.label("저장된 KCD 데이터에서 코드와 상병명을 직접 찾아 확인합니다.").classes("text-muted").style("font-size:13px;margin-top:-8px")

        with ui.column().classes("kcm-card w-full gap-2"):
            with ui.row().classes("w-full items-center gap-2"):
                SearchBox("kcdlist", "코드 또는 이름으로 찾기  (예: J18, J18.9, 폐렴, pneumonia)", lambda v: typing(v),
                          classes="grow", autofocus=True).root.style("min-width:260px")
                field_sel = ui.select(FIELDS, value="all", label="찾을 항목").props("outlined dense").style("min-width:230px")
                letter_sel = ui.select({"": "전체"}, value="", label="코드 첫 글자").props("outlined dense").style("min-width:120px")
                digit_sel = ui.select({0: "전체"}, value=0, label="자릿수").props("outlined dense").style("min-width:220px")
                per_sel = ui.select({n: f"{n}줄씩" for n in PER_PAGE}, value=PER_PAGE[0]).props("outlined dense").style("min-width:100px")
            ui.label("저장된 글자에 검색어가 그대로 들어 있는 항목만 나옵니다. 용어 사전 풀이 · AI 해석 · 비슷한 말 찾기는 사용하지 않습니다.") \
                .classes("text-muted").style("font-size:11.5px")
            ui.label("자릿수는 알파벳을 포함하고 점(.)은 빼고 셉니다.").classes("text-muted").style("font-size:11.5px;margin-top:-6px")
        with ui.row().classes("w-full items-center gap-2"):      # 출처는 검색 칸 아래 한 줄로
            with ui.column().classes("gap-0 grow").style("min-width:260px"):
                src_lbl = ui.label("").classes("text-muted").style("font-size:12px;line-height:1.5")
                cnt_lbl = ui.label("").classes("text-muted").style("font-size:12px")
            ui.button("다시 불러오기", icon="refresh", on_click=lambda: reload()).props("flat dense no-caps size=sm").tooltip("저장된 KCD 데이터를 다시 읽습니다")
        verify_box = ui.column().classes("w-full gap-0")
        with ui.row().classes("w-full items-center justify-between"):
            total_lbl = ui.label("").style("font-size:13px;font-weight:600")
            pager = ui.pagination(1, 1, direction_links=True).classes("kcm-pager").props(
                'max-pages=5 boundary-links :boundary-numbers="false" :ellipses="false" '
                'icon-first=keyboard_double_arrow_left icon-prev=chevron_left icon-next=chevron_right icon-last=keyboard_double_arrow_right')
        table_box = ui.element("div").classes("w-full")

    def rows() -> list:
        return data["m"].get("rows") or []

    def head() -> None:
        r = rows()
        src_lbl.set_text("출처: " + kcd_gate.source_label(data["m"]))
        cnt_lbl.set_text(f"전체 {len(r):,}건 · 한글명 {sum(1 for x in r if _cell(x, 1)):,}건 · 영문명 {sum(1 for x in r if _cell(x, 2)):,}건")
        letters = sorted({str(x[0])[:1].upper() for x in r if x and x[0]})
        letter_sel.set_options({"": "전체", **{c: c for c in letters}}, value=st["letter"] if st["letter"] in letters else "")
        opts = digit_options(r)
        digit_sel.set_options(opts, value=st["digits"] if st["digits"] in opts else 0)

    def draw() -> None:
        hits, per = st["hits"], st["per"]
        pages = max(1, -(-len(hits) // per))
        st["page"] = min(max(1, st["page"]), pages)
        start = (st["page"] - 1) * per
        pager.max = pages
        pager.set_value(st["page"])
        pager.set_visibility(pages > 1)
        part = hits[start:start + per]
        total_lbl.set_text(f"조회 {len(hits):,}건" + (f" 중 {start + 1:,} ~ {start + len(part):,}번째" if part else "")
                           + (f" · {st['page']:,} / {pages:,}쪽" if pages > 1 else ""))
        table_box.clear()
        with table_box:
            if not part:
                ui.label("저장된 KCD 데이터에 조건에 맞는 항목이 없습니다." if rows() else "적재된 KCD 데이터가 없습니다.").classes("text-muted").style("padding:14px")
                return
            has_syn = any(_cell(r, 3) for r in part)

            def syn_html(r: list) -> str:          # 이름이 많으면 앞의 몇 개만 보이고 나머지는 펼쳐 본다 (저장된 내용은 모두 확인 가능)
                names = [x for x in _cell(r, 3).split("|") if x]
                if len(names) <= 4:
                    return "<br>".join(_esc(x) for x in names)
                return ("<br>".join(_esc(x) for x in names[:2]) + f"<details><summary>외 {len(names) - 2}개 펼치기</summary>"
                        + "<br>".join(_esc(x) for x in names[2:]) + "</details>")
            body = []
            for n, r in enumerate(part, start + 1):
                code = str(r[0])
                body.append(f'<tr><td class="no">{n:,}</td><td class="cd">{_esc(code)}</td><td>{_esc(_cell(r, 1))}</td><td class="en">{_esc(_cell(r, 2))}</td>'
                            + (f'<td class="sy">{syn_html(r)}</td>' if has_syn else "")
                            + f'<td style="white-space:nowrap;width:110px;text-align:center"><button type="button" class="kcm-3d" data-kact="detail" data-code="{_esc(code)}">정밀 분석</button></td></tr>')
            ui.html('<div class="kcm-ktwrap"><table class="kcm-kt"><thead><tr><th style="text-align:right">번호</th><th>코드</th><th>한글명</th><th>영문명</th>'
                    + ("<th>동의어</th>" if has_syn else "") + "<th></th></tr></thead><tbody>" + "".join(body) + "</tbody></table></div>").classes("w-full")

    def verify() -> None:
        verify_box.clear()
        is_code, row = exact_code(rows(), st["q"])
        if not is_code:
            return
        with verify_box:
            color = "var(--ok)" if row else "var(--warn)"
            with ui.column().classes("w-full gap-0").style(f"padding:10px 14px;border:1px solid {color};border-left:6px solid {color};border-radius:8px;background:var(--surface)"):
                if row:
                    ui.label(f"✔ 코드 확인: {row[0]} 은(는) KCD 데이터에 있습니다 — {_cell(row, 1)}").style(f"font-weight:700;color:{color}")
                else:
                    ui.label(f"✖ 코드 확인: ‘{st['q'].strip().upper()}’ 은(는) KCD 데이터에 없는 코드입니다.").style(f"font-weight:700;color:{color}")

    async def apply() -> None:
        st["rid"] = rid = st.get("rid", 0) + 1
        hits = await run.io_bound(browse, rows(), st["q"], st["field"], st["letter"], st["digits"])
        if st["rid"] != rid:
            return
        st["hits"], st["page"] = hits, 1
        verify()
        draw()

    async def reload() -> None:
        data["m"] = await run.io_bound(store.kcd_master, True)
        head()
        await apply()
        ui.notify("저장된 KCD 데이터를 다시 불러왔습니다.", type="positive")

    def setter(key: str):
        async def f(e) -> None:
            v = e.value if e.value is not None else ""
            if st[key] != v:
                st[key] = v
                await apply()
        return f

    def on_page(e) -> None:
        if e.value and e.value != st["page"]:
            st["page"] = int(e.value)
            draw()

    ui.on("kcm_act", lambda e: detail_view.open_detail(str((e.args or {}).get("code", ""))) if (e.args or {}).get("act") == "detail" else None)
    async def typing(value: str) -> None:
        value = settled(value)
        if st["q"] != value:
            st["q"] = value
            await apply()

    head()
    field_sel.on_value_change(setter("field"))
    letter_sel.on_value_change(setter("letter"))
    digit_sel.on_value_change(setter("digits"))
    per_sel.on_value_change(setter("per"))
    pager.on_value_change(on_page)
    st["hits"] = rows()
    draw()


def _esc(s: str) -> str:
    from html import escape
    return escape(str(s))
