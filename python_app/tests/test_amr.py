"""내성균 약어 점검 · 용어 사전 연결 · 용어 사전 권한 — 모두 가상 문장"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import amr, kcd_gate, perms, terms  # noqa: E402
from app.search import KcdIndex  # noqa: E402


def one(text):
    got = amr.detect(text)
    assert len(got) == 1, got
    return got[0]


@pytest.mark.parametrize("text,key,status", [
    ("MRSA pneumonia", "MRSA", "infection"),
    ("MRSA 폐렴으로 치료", "MRSA", "infection"),
    ("Pneumonia d/t MRSA", "MRSA", "infection"),
    ("methicillin-resistant Staphylococcus aureus bacteremia", "MRSA", "infection"),
    ("VRE colonization", "VRE", "carrier"),
    ("VRE 보균, 접촉주의", "VRE", "carrier"),
    ("MRPA UTI", "MRPA", "infection"),
    ("MDR-AB 균혈증", "MRAB", "infection"),
    ("반코마이신 내성 장알균 감염", "VRE", "infection"),
    ("VRE(+)", "VRE", "unclear"),
    ("CRE 감염 관리 위해 격리", "CRE", "unclear"),
    ("MRSA 보균이며 폐렴 치료 중", "MRSA", "unclear"),
    ("MRSA(-)", "MRSA", "negative"),
    ("MRSA culture negative", "MRSA", "negative"),
    ("VRE 음성", "VRE", "negative"),
    ("no MRSA", "MRSA", "negative"),
    ("negative for VRE", "VRE", "negative"),
    ("MRSA ruled out", "MRSA", "negative"),
    ("r/o MRSA pneumonia", "MRSA", "suspect"),
    ("rule out VRE", "VRE", "suspect"),
    ("CRE 선별검사 결과 대기", "CRE", "suspect"),
    ("h/o MRSA infection", "MRSA", "history"),
    ("과거 VRE 보균", "VRE", "history"),
])
def test_status_from_context(text, key, status):
    f = one(text)
    assert (f["key"], f["status"]) == (key, status)


def test_codes_only_when_infection_or_carrier_is_clear():
    assert amr.advise(one("MRSA pneumonia"))["codes"] == ["B95.6", "U82.1"]
    assert amr.advise(one("VRE colonization"))["codes"] == ["Z22.3"]
    unclear = amr.advise(one("VRE(+)"))
    assert unclear["codes"] == [] and unclear["pending"] == ["B95.2", "U83.0"]
    for text in ("MRSA(-)", "r/o MRSA", "h/o MRSA"):
        a = amr.advise(one(text))
        assert a["codes"] == [] and a["pending"] == []


def test_several_abbreviations_keep_their_own_status():
    got = {f["key"]: f["status"] for f in amr.detect("Dx) MRSA pneumonia, VRE colonization, CRE(-)\nr/o MRPA UTI")}
    assert got == {"MRSA": "infection", "VRE": "carrier", "CRE": "negative", "MRPA": "suspect"}
    assert {f["key"]: f["status"] for f in amr.detect("MRSA, VRE 음성")} == {"MRSA": "negative", "VRE": "negative"}
    # 부호가 따로 붙은 것은 서로의 상태를 나눠 갖지 않는다
    assert {f["key"]: f["status"] for f in amr.detect("MRSA(+), VRE(-)")} == {"MRSA": "unclear", "VRE": "negative"}


def test_same_abbreviation_with_different_results_shows_both():
    got = [(f["key"], f["status"]) for f in amr.detect("MRSA bacteremia. 추적 MRSA 음성")]
    assert got == [("MRSA", "infection"), ("MRSA", "negative")]


@pytest.mark.parametrize("text", ["BUN/Cre 20/1.1", "BUN/CRE 20/1.1", "CRE 1.2 상승", "Cre 정상", "MSSA bacteremia", "MRSAX", "acre"])
def test_look_alikes_are_not_resistant_bacteria(text):
    assert amr.detect(text) == []


def test_esbl_organism_only_when_named_once():
    f = one("ESBL(+) E. coli UTI")
    assert f["status"] == "infection" and amr.advise(f)["codes"] == ["B96.2", "U82.2"]
    k = one("ESBL producing Klebsiella pneumoniae")          # 균 이름의 pneumoniae 는 폐렴이 아니다
    assert k["status"] == "unclear" and amr.advise(k)["pending"] == ["B96.1", "U82.2"]
    u = one("ESBL 양성 요로감염")
    assert amr.advise(u)["codes"] == ["U82.2"] and any("균 이름" in n for n in amr.advise(u)["notes"])


def test_unlisted_abbreviation_gets_no_code():
    f = one("CRAB pneumonia")
    assert f["status"] == "unlisted" and amr.advise(f)["codes"] == [] and amr.advise(f)["pending"] == []


def test_ai_hint_never_offers_codes_for_negative_or_suspect():
    hint = amr.ai_hint(amr.detect("MRSA(-)\nr/o VRE"))
    assert "음성" in hint and "내지 말 것" in hint and "U82.1" not in hint and "U83.0" not in hint
    assert "U82.1" in amr.ai_hint(amr.detect("MRSA pneumonia"))
    assert amr.ai_hint([]) == ""


def test_review_demotes_additional_codes_and_flags_doubted_ones():
    codes = [{"code": "U82.1", "primary": True, "role": "주진단"}, {"code": "U83.0", "role": "부진단"}, {"code": "J18.9", "role": "부진단"}]
    out = {c["code"]: c for c in amr.review_ai(codes, amr.detect("MRSA pneumonia\nVRE 음성"))}
    assert out["U82.1"]["role"] == "부진단" and not out["U82.1"]["primary"] and "amr_warn" not in out["U82.1"]
    assert "음성" in out["U83.0"]["amr_warn"] and "amr_warn" not in out["J18.9"]
    assert codes[0]["primary"] is True                                   # 원본은 바꾸지 않는다


def _gate():
    return kcd_gate.Gate(KcdIndex([["B95.6", "황색포도알균", "", ""], ["U82.1", "메티실린 내성", "", ""]]).rows)


def test_user_dictionary_reaches_ai_coding_only_when_entered_by_hand():
    entries = {"CRAB": {"alts": ["시험 풀이", "U82.1", "Z99.99"], "src": "수동"},
               "XYZ": {"alts": ["AI가 풀어 준 말"], "src": "AI 해석"},
               "ca": {"alts": ["암"], "src": "수동"}, "욕창발적": {"alts": ["B95.6"], "src": "수동"}}
    rows = {r["term"]: r for r in terms.dict_terms("crab 감염, XYZ, ca 치료, 욕창발적 확인", entries, _gate())}
    assert rows["crab"]["meaning"] == "시험 풀이 / U82.1 메티실린 내성"          # 데이터에 없는 코드는 빠진다
    assert "XYZ" not in rows and rows["ca"]["meaning"] == "암" and rows["욕창발적"]["meaning"] == "B95.6 황색포도알균"
    assert terms.dict_terms("Ca 8.5, scab", {"ca": entries["ca"], "CAB": {"alts": ["x"], "src": "수동"}}, _gate()) == []


def test_ai_phrases_never_override_resistance_abbreviations():
    ai = [{"term": "MRPA UTI", "meaning": "메티실린 내성 녹농균 요로감염"}, {"term": "vre", "meaning": "x"},
          {"term": "UTI", "meaning": "요로감염"}, {"term": "BUN/Cre", "meaning": "검사"}]
    assert [a["term"] for a in amr.drop_ai_terms(ai)] == ["UTI", "BUN/Cre"]


def test_first_wins_keeps_order_of_trust():
    got = terms.first_wins([{"term": "VRE", "src": "a"}], [{"term": "vre", "src": "b"}, {"term": "HTN", "src": "b"}])
    assert [(r["term"], r["src"]) for r in got] == [("VRE", "a"), ("HTN", "b")]


def test_dictionary_menu_is_off_until_granted_separately():
    for role in ("user", "orgadmin"):
        assert "dict" not in perms.allowed(role, None) and "dict" not in perms.allowed(role, {})
        got = perms.allowed(role, {"menuGrant": ["dict"]})
        assert "dict" in got and perms.can_open("/dict", got)
    # 따로 허용으로 열리는 것은 정해진 메뉴뿐
    got = perms.allowed("user", {"menuGrant": ["kcd", "users", "er", "dash"]})
    assert not got & {"kcd", "users", "er", "dash"}
    assert perms.allowed("sysadmin", {"menuGrant": []}) == set(perms.ALL)
