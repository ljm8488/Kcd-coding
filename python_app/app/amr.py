"""내성균 약어 점검 (초안 · 병원 승인 전)

· 약어를 AI 없이 찾고, 둘레의 말로 상태(감염 · 보균 · 의심 · 음성 · 과거력 · 확인 필요)를 나눈다.
· 코드 후보는 아래 초안 표에서만 나오고, 화면에는 KCD 데이터에 있는 코드만 데이터의 이름으로 보여 준다.
· 감염이 분명할 때와 보균이 분명할 때만 후보를 낸다. 의심 · 음성 · 과거력은 코드를 내지 않고, 불분명하면 담당자 확인으로 남긴다.
· 표의 조합은 KCD 코딩지침 대조 · 담당자 승인이 끝나지 않았다.
"""
from __future__ import annotations

import re

TITLE = "내성균 약어 점검"
DRAFT = "초안 · 확인 필요"
SOURCE = "출처: 앱에 넣은 내성균 약어표 초안(병원 승인 전, KCD 코딩지침 대조 필요) · 상병명은 KCD 데이터"
CARRIER_CODE = "Z22.3"

# 약어 → (한글 뜻, 영문, 균 코드, 내성 코드, 덧붙일 확인 사항)
TABLE = {
    "MRSA": ("메티실린 내성 황색포도알균", "methicillin-resistant Staphylococcus aureus", ["B95.6"], ["U82.1"], ""),
    "VRE": ("반코마이신 내성 장알균", "vancomycin-resistant Enterococcus", ["B95.2"], ["U83.0"], ""),
    "MRPA": ("다제내성 녹농균", "multidrug-resistant Pseudomonas aeruginosa", ["B96.5"], ["U83.7"], "감수성 결과로 다제내성인지 확인하세요."),
    "MRAB": ("다제내성 아시네토박터 바우마니", "multidrug-resistant Acinetobacter baumannii", ["B96.80"], ["U83.7"], "감수성 결과로 다제내성인지 확인하세요."),
    "CRPA": ("카바페넴 내성 녹농균", "carbapenem-resistant Pseudomonas aeruginosa", ["B96.5"], ["U82.80"], ""),
    "CRE": ("카바페넴 내성 장내세균속균", "carbapenem-resistant Enterobacteriaceae", ["B96.81"], ["U82.80"],
            "분해효소 생성(CPE)이면 U82.81 을 검토하고, 균종이 확인되면 균 코드를 확인하세요."),
    "ESBL": ("광범위 베타락탐 분해효소(ESBL) 내성", "extended-spectrum beta-lactamase", [], ["U82.2"], ""),
}
# 표에 아직 없는 표기 — 코드 없이 알려 주기만 한다
UNLISTED = {"CRAB": "카바페넴 내성 아시네토박터 바우마니", "VRSA": "반코마이신 내성 황색포도알균",
            "MRSE": "메티실린 내성 표피포도알균", "MDRO": "다제내성균", "CPE": "카바페넴 분해효소 생성 장내세균"}


def _abbr(*words: str) -> str:
    return r"(?<![A-Za-z0-9])(?:" + "|".join(words) + r")(?![A-Za-z0-9])"


_ALIASES: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in (
    ("MRSA", _abbr("MRSA")),
    ("MRSA", r"methicillin[\s\-]*resistant\s+(?:staphylococcus|staph\.?|s\.)\s*aureus"),
    ("MRSA", r"메티실린\s*내성\s*황색\s*포도\s*(?:알균|상구균)"),
    ("VRE", _abbr("VRE")),
    ("VRE", r"vancomycin[\s\-]*resistant\s+enterococc(?:us|i)"),
    ("VRE", r"반코마이신\s*내성\s*(?:장\s*알균|장\s*구균|장내\s*구균|장내\s*알균)"),
    ("MRPA", _abbr("MRPA", r"MDR[\s\-]?PA")),
    ("MRPA", r"multi[\s\-]*drug[\s\-]*resistant\s+(?:pseudomonas|p\.)\s*aeruginosa"),
    ("MRPA", r"다(?:제|약제)\s*내성\s*녹농균"),
    ("MRAB", _abbr("MRAB", r"MDR[\s\-]?AB")),
    ("MRAB", r"multi[\s\-]*drug[\s\-]*resistant\s+(?:acinetobacter|a\.)\s*baumannii"),
    ("MRAB", r"다(?:제|약제)\s*내성\s*아시네토박터(?:\s*바우마니)?"),
    ("CRPA", _abbr("CRPA")),
    ("CRPA", r"carbapenem[\s\-]*resistant\s+(?:pseudomonas|p\.)\s*aeruginosa"),
    ("CRPA", r"카바페넴\s*내성\s*녹농균"),
    ("CRE", r"carbapenem[\s\-]*resistant\s+enterobacter(?:iaceae|ales)"),
    ("CRE", r"카바페넴\s*내성\s*장내\s*세균(?:속균)?"),
    ("ESBL", _abbr("ESBL")),
)]
# 대문자로 쓴 것만 약어로 본다 — 'Cre'(크레아티닌)를 내성균으로 읽지 않게
_ALIASES += [("CRE", re.compile(_abbr("CRE")))]
_ALIASES += [(k, re.compile(_abbr(k))) for k in UNLISTED]

_SPLIT = re.compile(r"[\n;]|(?<!\b[A-Za-z])\.(?=\s|$)")           # 문장 나누기 — 'E. coli' 의 점에서는 자르지 않는다
_JOIN = re.compile(r"[\s/·&()\[\]:,]*(?:(?:and|or|및|와|과)[\s/·&()\[\]:,]*)?")      # 'MRSA, VRE 음성' 처럼 나란히 적은 것

_SUSPECT = re.compile(r"(?<![a-z])r/o(?![a-z])|rule[\s\-]*out(?!d)|suspect|suspicious|suspicion|probable|possible|pending|"
                      r"screen(?:ing)?|의심|감별|추정|가능성|검사\s*중|결과\s*대기|선별|배제\s*(?:못|필요|할\s*수\s*없)")
_HISTORY = re.compile(r"(?<![a-z])(?:h/o|p?hx)(?![a-z])|history|\bpast\b|previous|\bprior\b|과거|기왕력|이전")
_NEG = re.compile(r"(?<!gram )(?<!gram-)negative|\bneg\b|\(\s*[-−–]\s*\)|not\s+(?:detected|isolated)|no\s+growth|ruled[\s\-]*out|"
                  r"음성|음전|불검출|검출\s*(?:안|되지)|분리되지|아님|없음|없었|배제(?:됨|되었|함)")
_NEG_BEFORE = re.compile(r"(?:\bno\b|\bnot\b|free\s+of|negative\s+for)\s*(?:evidence\s+of\s*)?$")
_CARRIER = re.compile(r"coloni[sz]|carrier|carriage|보균|집락|정착균|상재")
_INFECT = re.compile(r"pneumonia(?!e)|pneumonitis|(?<![a-z])(?:uti|apn|ssi)(?![a-z])|urinary\s+tract\s+infec|bacter(?:a)?emia|sepsis|septic|"
                     r"infection(?!\s+(?:control|precaution))|infected|cellulitis|abscess|osteomyelitis|peritonitis|endocarditis|meningitis|"
                     r"cystitis|pyelonephritis|폐렴(?!\s*(?:막대균|간균|연쇄|구균))|감염(?!\s*(?:관리|내과|예방|주의|격리))|균혈증|패혈증|농양|골수염|"
                     r"복막염|심내막염|수막염|방광염|신우신염|봉와직염|연조직염")
_ORGANISMS = (("B96.2", re.compile(r"e\.?\s?coli|escherichia\s+coli|대장균")),
              ("B96.1", re.compile(r"(?:klebsiella|k\.)\s*pneumoniae|폐렴\s*(?:막대균|간균)")),
              ("B96.4", re.compile(r"(?:proteus|p\.)\s*mirabilis|프로테우스")))

STATUS = {"infection": "감염", "carrier": "보균", "suspect": "의심 · 확인 전", "negative": "음성", "history": "과거력",
          "unclear": "확인 필요", "unlisted": "약어표에 없음"}
_ORDER = {k: i for i, k in enumerate(("infection", "carrier", "unclear", "unlisted", "suspect", "history", "negative"))}


def _status(before: str, after: str) -> str:
    b, a = before.lower(), after.lower()
    both = b + " " + a
    if _SUSPECT.search(both) or a.lstrip().startswith("?"):
        return "suspect"
    if _HISTORY.search(both):
        return "history"
    neg = bool(_NEG.search(both) or _NEG_BEFORE.search(b))
    carrier = bool(_CARRIER.search(both))
    infect = bool(_INFECT.search(both))
    if neg:
        return "unclear" if carrier else "negative"
    if carrier:
        return "unclear" if infect else "carrier"
    return "infection" if infect else "unclear"


def _mentions(segment: str) -> list[tuple[int, int, str]]:
    hits = sorted(((m.start(), m.end(), k) for k, rx in _ALIASES for m in rx.finditer(segment)), key=lambda h: (h[0], h[0] - h[1]))
    out: list[tuple[int, int, str]] = []
    for s, e, k in hits:
        if out and s < out[-1][1]:
            continue
        # 검사 수치의 CRE(크레아티닌): 'BUN/CRE', 'CRE 1.2'
        if segment[s:e] == "CRE" and (re.search(r"(?:BUN|Cr)\s*[/\-]\s*$", segment[:s], re.I) or re.match(r"\s*[:=]?\s*\d", segment[e:])):
            continue
        out.append((s, e, k))
    return out


def detect(text: str) -> list[dict]:
    """본문에서 내성균 약어를 찾는다 → [{key, term, status, organism, resist, clause}] (같은 약어 · 상태 · 균은 한 번만)"""
    found: dict[tuple, dict] = {}
    for segment in _SPLIT.split(str(text or "")):
        ms = _mentions(segment)
        groups: list[list[tuple[int, int, str]]] = []
        for m in ms:
            if groups and _JOIN.fullmatch(segment[groups[-1][-1][1]:m[0]]):
                groups[-1].append(m)
            else:
                groups.append([m])
        for i, group in enumerate(groups):
            start, end = group[0][0], group[-1][1]
            left = groups[i - 1][-1][1] if i else 0
            right = groups[i + 1][0][0] if i + 1 < len(groups) else len(segment)
            before = re.split(r"[,，]", segment[left:start])[-1]
            after = re.split(r"[,，]", segment[end:right])[0]
            status = _status(before, after)
            around = (before + " " + segment[start:end] + " " + after).lower()
            for s, e, key in group:
                st = "unlisted" if key in UNLISTED else status
                organism, resist = [], []
                if key in TABLE:
                    _, _, organism, resist, _ = TABLE[key]
                    if key == "ESBL":                       # 균 코드는 같은 구절에 균 이름이 하나만 있을 때만
                        named = [code for code, rx in _ORGANISMS if rx.search(around)]
                        organism = named if len(named) == 1 else []
                found.setdefault((key, st, tuple(organism)), {
                    "key": key, "term": segment[s:e], "status": st, "organism": list(organism), "resist": list(resist),
                    "clause": (before + segment[start:end] + after).strip()[:120]})
    return sorted(found.values(), key=lambda f: _ORDER[f["status"]])


def mentions_any(text: str) -> bool:
    """이 표현 안에 내성균 약어(또는 그 풀어 쓴 말)가 들어 있는지"""
    return bool(_mentions(str(text or "")))


def drop_ai_terms(items: list[dict]) -> list[dict]:
    """AI 해석 가운데 내성균 약어가 든 표현은 버린다 — AI가 'MRPA UTI'처럼 묶어 틀린 뜻(메티실린 …)을 붙이면
    긴 표현이 약어표의 뜻을 덮기 때문. 내성균 약어의 뜻은 약어표의 것만 쓴다."""
    return [a for a in items if not mentions_any(a.get("term", ""))]


def meaning(key: str) -> str:
    return TABLE[key][0] if key in TABLE else UNLISTED.get(key, "")


def advise(f: dict) -> dict:
    """한 건의 코드 후보와 안내 — {codes: 지금 후보, pending: 확인되면 쓸 초안 조합, notes: [확인 사항]}"""
    st, key = f["status"], f["key"]
    combo = f["organism"] + f["resist"]
    extra = TABLE[key][4] if key in TABLE else ""
    no_org = "균 이름을 확인하지 못해 균 코드는 넣지 않았습니다." if key == "ESBL" and not f["organism"] else ""
    codes, pending, notes = [], [], []
    if st == "infection":
        codes = combo
        notes = ["감염 부위의 질병코드를 먼저 정하고, 아래는 부가코드로 검토합니다 (주진단 불가).",
                 "균까지 담은 감염 코드가 있는 경우는 지침을 확인하세요.", no_org, extra]
    elif st == "carrier":
        codes = [CARRIER_CODE]
        notes = ["보균은 감염 코드를 붙이지 않습니다.", "내성(U) 코드를 함께 적을지는 지침 확인이 필요합니다."]
    elif st == "unclear":
        pending = combo
        notes = ["감염인지 보균인지 본문만으로는 알 수 없습니다. 담당자가 확인해 주세요.", no_org, extra]
    elif st == "unlisted":
        notes = ["초안 약어표에 없는 표기라 코드를 제안하지 않습니다. 담당자가 확인해 주세요."]
    else:
        notes = [{"suspect": "의심 · 검사 중이라 코드를 제안하지 않습니다.", "negative": "음성으로 적혀 있어 코드를 제안하지 않습니다.",
                  "history": "과거력으로 적혀 있어 코드를 제안하지 않습니다."}[st]]
    return {"codes": codes, "pending": pending, "notes": [n for n in notes if n]}


def term_rows(findings: list[dict]) -> list[dict]:
    """② 원문 해석 문서 · 용어 표에 넣는 줄"""
    out: dict[str, dict] = {}
    for f in findings:
        k = f["term"].lower()
        if k not in out:
            out[k] = {"term": f["term"], "kind": "약어", "meaning": meaning(f["key"]),
                      "english": TABLE[f["key"]][1] if f["key"] in TABLE else "", "note": "", "src": "내성균 약어표(초안)", "n": 1}
    return list(out.values())


def ai_hint(findings: list[dict]) -> str:
    """AI 코드 후보를 요청할 때 함께 보내는 판정과 규칙 (본문 글은 넣지 않는다)"""
    if not findings:
        return ""
    lines = ["[내성균 약어 점검 결과와 코딩 규칙 — 반드시 따를 것]"]
    for f in findings:
        a = advise(f)
        head = f"- {f['term']} = {meaning(f['key'])} / 상태: {STATUS[f['status']]}"
        if f["status"] == "infection":
            head += f" → 감염 부위 질병코드를 따로 내고, 부가코드 {', '.join(a['codes'])} 를 각각 부진단으로 낼 것"
        elif f["status"] == "carrier":
            head += f" → 감염으로 코딩하지 말고 보균 코드 {CARRIER_CODE} 를 검토할 것"
        elif f["status"] in ("suspect", "negative", "history"):
            head += " → 이 균 · 내성에 대한 코드를 내지 말 것"
        else:
            head += " → 감염으로 단정하지 말고, 낼 때는 confidence 를 낮추고 근거에 확인이 필요하다고 쓸 것"
        lines.append(head)
    lines.append("- B95~B98, U80~U89 코드는 주진단으로 정하지 말 것")
    return "\n".join(lines)


def _additional_only(code: str) -> bool:
    return code.startswith(("B95", "B96", "B97", "B98", "U8"))


def review_ai(codes: list[dict], findings: list[dict]) -> list[dict]:
    """AI 후보 점검 — 부가코드는 주진단에서 내리고, 음성 · 의심 · 과거력으로 본 균의 코드에는 확인 표시를 붙인다."""
    supported: set[str] = set()
    doubted: dict[str, str] = {}
    for f in findings:
        combo = f["organism"] + f["resist"] + [CARRIER_CODE]
        if f["status"] in ("infection", "unclear"):
            supported.update(f["organism"] + f["resist"])
        elif f["status"] == "carrier":
            supported.add(CARRIER_CODE)
        elif f["status"] in ("suspect", "negative", "history"):
            for c in combo:
                doubted.setdefault(c, f"{TITLE}: ‘{f['term']}’을(를) ‘{STATUS[f['status']]}’(으)로 판단했습니다. 이 코드가 맞는지 확인하세요.")
    out = []
    for c in codes:
        c = dict(c)
        code = str(c.get("code", ""))
        if _additional_only(code) and (c.get("primary") or c.get("role") == "주진단"):
            c["primary"], c["role"] = False, "부진단"
        if code in doubted and code not in supported:
            c["amr_warn"] = doubted[code]
        out.append(c)
    return out
