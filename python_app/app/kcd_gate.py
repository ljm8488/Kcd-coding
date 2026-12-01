"""KCD 검증 관문 — 화면·인쇄·파일에 나가는 상병코드는 모두 여기를 거친다.

원칙
1. 적재된 KCD 데이터(공용 DB · store.kcd_master)에 **똑같이 있는 코드만** 표시한다.
   표기만 다른 것(j189 → J18.9)은 같은 코드로 보지만, 상위·하위·비슷한 코드로 바꿔 넣지 않는다.
2. 상병명은 KCD 데이터의 이름만 쓴다 (AI가 붙인 이름은 쓰지 않는다).
3. 코드와 함께 출처(어느 데이터인지, 어떻게 찾았는지)를 알려 준다.
"""
from __future__ import annotations

import re

from . import store

# 글 속의 상병코드 모양. 앞뒤에 영문·숫자가 붙은 것(CA19-9, S100)은 코드가 아니다.
_TOKEN = re.compile(r"(?<![A-Za-z0-9])(?<![A-Za-z]-)([A-Za-z]\d{2}(?:\.\d{1,3})?)(?![A-Za-z0-9])")
_NOT_CODE_BEFORE = re.compile(r"(비타민|vitamin|vit\.?)\s*$", re.I)          # 비타민 B12 는 코드가 아니다
REMOVED = "[KCD 미확인 코드 삭제]"
NOT_IN_DATA = "KCD 데이터에 없는 코드"


def source_label(meta: dict | None = None) -> str:
    """지금 적재된 KCD 데이터의 출처 — 적재 정보에 기록된 내용만 그대로 보여 준다."""
    m = store.kcd_master() if meta is None else meta
    name = str(m.get("name") or "").strip()
    if not name:
        return "KCD 데이터가 적재되어 있지 않습니다"
    parts = [f"KCD 상병마스터 · {name}"]
    en = str(m.get("en_source") or "").strip()
    if not en:
        hit = re.match(r"영문명 병합\((.+)\)\s*$", str(m.get("by") or ""))
        en = hit.group(1) if hit else ""
    if en:
        parts.append(f"영문명: {en}")
    if m.get("at"):
        parts.append(f"반영 {m['at']}")
    return " · ".join(parts)


class Gate:
    """KCD 행(search.Row) 목록으로 만든 대조표"""

    def __init__(self, rows):
        self.rows = {r.code.strip().upper(): r for r in rows}
        self._nodot = {k.replace(".", ""): k for k in self.rows}

    def resolve(self, code) -> str:
        """KCD 데이터의 코드 표기를 돌려준다. 데이터에 없으면 빈 문자열."""
        c = str(code or "").strip().upper().rstrip("*†+ ")
        if c in self.rows:
            return c
        return self._nodot.get(c, "") if "." not in c else ""

    def has(self, code) -> bool:
        return bool(self.resolve(code))

    def name(self, code) -> str:
        c = self.resolve(code)
        return self.rows[c].ko if c else ""

    def filter(self, items) -> tuple[list[dict], int]:
        """AI가 낸 코드 목록 → (KCD 데이터에 있는 항목만, 제외한 건수). 코드와 상병명은 데이터의 것으로 바꾼다."""
        kept: list[dict] = []
        seen: set[str] = set()
        dropped = 0
        for it in items or []:
            if not isinstance(it, dict):
                continue
            c = self.resolve(it.get("code"))
            if not c:
                dropped += 1
                continue
            if c in seen:
                continue
            seen.add(c)
            row = {**it, "code": c, "name_ko": self.rows[c].ko}
            if row.get("reason"):
                row["reason"] = self.scrub(row["reason"])
            kept.append(row)
        return kept, dropped

    def scrub(self, text, keep: str = "") -> str:
        """AI가 쓴 글에서 KCD 데이터에 없는 코드를 지운다. keep(사용자 원문)에 이미 적힌 코드는 그대로 둔다."""
        s = str(text or "")
        if not s:
            return s
        kept = {m.group(1).upper() for m in _TOKEN.finditer(keep or "")}

        def sub(m: re.Match) -> str:
            tok = m.group(1)
            if self.resolve(tok) or tok.upper() in kept:
                return tok
            if tok.upper() == "B12" and _NOT_CODE_BEFORE.search(s[:m.start()]):
                return tok
            return REMOVED

        return _TOKEN.sub(sub, s)

    def codes_in(self, text) -> list[str]:
        """글에 나온 코드 중 KCD 데이터에 있는 것 (나온 순서, 중복 없이)"""
        out: dict[str, None] = {}
        for m in _TOKEN.finditer(str(text or "")):
            c = self.resolve(m.group(1))
            if c:
                out[c] = None
        return list(out)


def gate_ai(gate: Gate, res: dict | None) -> dict:
    """AI 코드 후보 묶음을 검증한다. 주진단 후보가 빠져도 다른 코드를 주진단으로 올리지 않는다."""
    res = res or {}
    items = list(res.get("codes") or [])
    kept, dropped = gate.filter(items)
    lost_primary = any(isinstance(c, dict) and (c.get("primary") or c.get("role") == "주진단") and not gate.has(c.get("code")) for c in items)
    return {"codes": kept, "caution": gate.scrub(res.get("caution", "")),
            "excluded": dropped + int(res.get("excluded") or 0),
            "primary_dropped": bool(lost_primary or res.get("primary_dropped"))}


def excluded_note(res: dict) -> str:
    """제외 안내 문구 — 없는 코드 자체는 적지 않는다"""
    n = int((res or {}).get("excluded") or 0)
    if not n:
        return ""
    msg = f"AI가 낸 항목 중 {n}건은 {NOT_IN_DATA}라서 표시하지 않았습니다."
    if res.get("primary_dropped"):
        msg += " 제외된 항목에 주진단 후보가 있어 주진단이 지정되지 않았습니다."
    return msg


_GATE: dict = {}


def get_gate(idx) -> Gate:
    """같은 KCD 색인이면 대조표를 다시 만들지 않는다"""
    g = _GATE.get(id(idx))
    if g is None or g[0] is not idx:
        _GATE.clear()
        g = _GATE[id(idx)] = (idx, Gate(idx.rows))
    return g[1]


def match_basis(row, query: str, expanded: bool = False, relaxed: bool = False) -> str:
    """검색 결과 한 건이 어떻게 찾아졌는지"""
    from .search import norm
    q = (query or "").strip()
    qc = q.upper().replace(".", "")
    if re.fullmatch(r"[A-Z]\d{0,5}", qc) and row.code.upper().replace(".", "").startswith(qc):
        return "코드 일치"
    qn = norm(q)
    main, syn = row.keys[:row.main], row.keys[row.main:]
    if qn and qn in main:
        return "명칭 일치"
    if qn and qn in syn:
        return "동의어 일치"
    if qn and any(qn in k for k in main):
        return "명칭에 포함"
    if qn and any(qn in k for k in syn):
        return "동의어에 포함"
    if relaxed:
        return "일부 단어만 일치(참고)"
    tokens = [norm(t) for t in q.split() if norm(t)]
    if len(tokens) > 1 and all(any(t in k for k in row.keys) for t in tokens):
        return "단어 모두 포함"
    return "용어 사전 풀이" if expanded else "단어 일치"
