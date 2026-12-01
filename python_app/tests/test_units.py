"""순수 기능 단위 테스트 (네트워크·DB 없이 실행) — python_app 폴더에서:  python -m pytest tests -q"""
import io
import json
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import er, export, kcd_gate, kcd_sync, perms, pii, store, terms, work  # noqa: E402
from app.phase8 import browse, digit_options, exact_code  # noqa: E402
from app.search import KcdIndex  # noqa: E402


# ───────── 개인정보 가림 ─────────
def test_pii_masks_identifiers():
    t, c = pii.mask("성명: 홍길동 주민등록번호 900101-1234567 연락처 010-1234-5678\n주소: 서울특별시 강남구 테헤란로 123")
    assert "900101" not in t and "010-1234" not in t and "홍길동" not in t and "테헤란로" not in t
    assert c["rrn"] == 1 and c["tel"] == 1 and c["name"] == 1 and c["addr"] == 1


def test_pii_keeps_clinical_text():
    s = "환자는 multifocal pressure ulcer를 주소로 입원하여 보호자 면담 시행. CRP 15.2, BP 120/80, 2026-11-20"
    assert pii.mask(s)[0] == s            # '주소로'(주호소) · '보호자 면담' 은 개인정보가 아니다


def test_pii_idempotent():
    once = pii.mask("성명: 홍길동 010-1234-5678 생년월일: 1954.03.02")[0]
    assert pii.mask(once)[0] == once


# ───────── 용어 해석 ─────────
ROWS = [{"term": "ESRD", "kind": "약어", "meaning": "말기 신장병", "english": ""},
        {"term": "HD", "kind": "약어", "meaning": "혈액투석", "english": ""},
        {"term": "multifocal pressure ulcer", "kind": "용어", "meaning": "다발성 욕창", "english": ""}]


def test_josa_after_substitution():
    out = terms.substitute_line("환자는 multifocal pressure ulcer를 주소로 입원", ROWS)
    assert "다발성 욕창을" in out and "욕창를" not in out


def test_wrapped_lines_become_one_sentence():
    text = "#. h/o NSTEMI\n환자는 multifocal pressure ulcer를 주소로 입원하여 치료 중이며 영상검사에서\n보이나 상태 불량하여 수술적 처치를 못한 상태로 중환자실 입\n원치료 진행하였습니다.\n\n#. ESRD on HD"
    bl = terms.blocks(text)
    assert ["#. h/o NSTEMI"] in bl and ["#. ESRD on HD"] in bl
    para = next(b for b in bl if len(b) == 3)
    assert "입원치료" in terms.block_text(para)           # '입' + '원치료' 를 이어 붙인다


def test_annotate_html_escapes():
    html = terms.annotate_html("<b>ESRD</b> on HD", ROWS)
    assert "<b>" not in html.replace("<span", "").replace("</span>", "") or "&lt;b&gt;" in html
    assert "말기 신장병" in html and "혈액투석" in html


# ───────── 작업 보관 ─────────
def test_work_expiry_and_logout():
    work.put("u1|b1", {"text": "a"})
    work.put("u1|b2", {"text": "b"})
    work.put("u2|b1", {"text": "c"})
    work.clear_user("u1")
    assert work.get("u1|b1") is None and work.get("u2|b1") is not None
    old = work.TTL
    work.TTL = 0.05
    time.sleep(0.1)
    assert work.get("u2|b1") is None
    work.TTL = old


# ───────── 내려받기 파일 ─────────
def _ctx():
    return {"title": "의무기록(소견서) 판독 결과", "meta": ["출력 2026-11-23"], "text": "#. ESRD on HD\n<주소> & 'x'",
            "annotated": terms.pairs_plain(terms.doc_pairs("#. ESRD on HD", ROWS)), "terms": ROWS,
            "codes": [{"code": "N18.5", "name_ko": "만성 신장병", "role": "주진단", "confidence": 95, "reason": "ESRD on HD"},
                      {"code": "Z99.99", "name_ko": "지어낸 이름", "role": "부진단", "confidence": 90, "reason": ""}],
            "caution": "", "sel": {"c1": True, "c2": True, "c2b": True, "c3": True}, "names": {"N18.5": "만성 신장병(5기)"},
            "source": "KCD 상병마스터 · 시험파일.csv", "excluded_note": ""}


def test_hwpx_is_well_formed_with_real_tables():
    z = zipfile.ZipFile(io.BytesIO(export.build_hwpx(_ctx())))
    assert z.namelist()[0] == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED
    for n in z.namelist():
        if n.endswith((".xml", ".hpf")):
            ET.fromstring(z.read(n))
    sec = z.read("Contents/section0.xml").decode("utf8")
    assert sec.count("<hp:tbl ") == 2 and "&lt;주소&gt;" in sec
    hdr = z.read("Contents/header.xml").decode("utf8")
    assert 'borderFills itemCnt="4"' in hdr and 'charProperties itemCnt="11"' in hdr


def test_xlsx_opens():
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(export.build_xlsx(_ctx())))
    assert any("AI" in n for n in wb.sheetnames)
    cells = " ".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)
    assert "만성 신장병(5기)" in cells and "시험파일.csv" in cells and "KCD 데이터 대조 확인" in cells
    assert "Z99.99" not in cells and "지어낸 이름" not in cells       # KCD 데이터에 없는 코드는 파일에 나가지 않는다


# ───────── KCD 검증 관문 ─────────
def _gate():
    return kcd_gate.Gate(KcdIndex(SAMPLE).rows)


def test_gate_only_exact_codes():
    g = _gate()
    assert g.resolve("J18.9") == "J18.9" and g.resolve("j189") == "J18.9" and g.resolve(" J18 ") == "J18"
    for bad in ("J18.8", "J18.99", "J1", "J188", "Z99.9", "", None):      # 상위·비슷한 코드로 바꿔 넣지 않는다
        assert g.resolve(bad) == ""


def test_gate_ai_uses_data_names_and_keeps_no_primary_substitute():
    res = kcd_gate.gate_ai(_gate(), {"codes": [
        {"code": "J99.99", "name_ko": "지어낸 폐질환", "role": "주진단", "primary": True},
        {"code": "j189", "name_ko": "AI가 붙인 이름", "role": "부진단", "reason": "J99.99 와 J18 감별"}], "caution": "S72 및 E99.9 확인"})
    assert [c["code"] for c in res["codes"]] == ["J18.9"] and res["codes"][0]["name_ko"] == "상세불명의 폐렴"
    assert res["codes"][0]["role"] == "부진단" and res["excluded"] == 1 and res["primary_dropped"]
    assert "J99.99" not in str(res) and "E99.9" not in str(res) and "지어낸" not in str(res) and "J18" in res["codes"][0]["reason"]
    again = kcd_gate.gate_ai(_gate(), res)                               # 다시 확인해도 안내가 남는다
    assert again["excluded"] == 1 and again["primary_dropped"]


def test_gate_scrub_keeps_non_codes_and_user_text():
    g = _gate()
    assert g.scrub("비타민 B12 결핍, CA19-9 상승, HLA-B27, S100 단백") == "비타민 B12 결핍, CA19-9 상승, HLA-B27, S100 단백"
    assert g.scrub("원문의 Q11.1 소견", keep="dx: Q11.1") == "원문의 Q11.1 소견"
    assert kcd_gate.REMOVED in g.scrub("Q11.1 검토")


def test_source_label_from_load_record():
    s = kcd_gate.source_label({"name": "상병마스터_20250930.csv", "by": "영문명 병합(HIRA 상병마스터 2026.3)", "at": "2026-11-20 16:06"})
    assert "상병마스터_20250930.csv" in s and "영문명: HIRA 상병마스터 2026.3" in s and "2026-11-20" in s
    assert "영문명" not in kcd_gate.source_label({"name": "a.csv", "by": "admin", "at": ""})


# ───────── KCD 데이터 목록 보기 ─────────
def test_kcd_list_shows_only_stored_text():
    assert [r[0] for r in browse(SAMPLE, "J18")] == ["J18", "J18.9"] and [r[0] for r in browse(SAMPLE, "j189")] == ["J18.9"]
    assert [r[0] for r in browse(SAMPLE, "pneumonia", "en")] == ["J18", "J18.9"]
    assert browse(SAMPLE, "전립선암") == []                      # 사전 풀이를 하지 않는다
    assert [r[0] for r in browse(SAMPLE, "전립선 악성")] == ["C61"]
    assert all(r[0].startswith("C") for r in browse(SAMPLE, "", letter="C"))
    assert [r[0] for r in browse(SAMPLE, "J18", digits=3)] == ["J18"] and [r[0] for r in browse(SAMPLE, "", digits=4)] == ["J18.9", "T93.1"]
    opts = digit_options(SAMPLE + [["A00.00", "x"]])
    assert list(opts) == [0, 3, 4, 5] and opts[3] == "3자리 (A00) · 7건" and "A00.00" in opts[5]
    assert exact_code(SAMPLE, "j189")[1][0] == "J18.9" and exact_code(SAMPLE, "J18.8") == (True, None) and exact_code(SAMPLE, "폐렴") == (False, None)


# ───────── 검색 ─────────
SAMPLE = [["J18", "폐렴, 상세불명", "Pneumonia, unspecified", ""], ["J18.9", "상세불명의 폐렴", "Pneumonia, unspecified", ""],
          ["J43", "폐기종", "Emphysema", ""], ["J44", "기타 만성 폐쇄성 폐질환", "COPD", "만성폐쇄성폐질환"],
          ["C61", "전립선의 악성 신생물", "Malignant neoplasm of prostate", ""], ["C23", "담낭의 악성 신생물", "Malignant neoplasm of gallbladder", ""],
          ["C67", "방광의 악성 신생물", "Malignant neoplasm of bladder", ""], ["T93.1", "대퇴골골절의 후유증", "Sequelae of fracture of femur", ""],
          ["S72", "대퇴골의 골절", "Fracture of femur", ""]]


def test_search_code_forms():
    ix = KcdIndex(SAMPLE)
    for q in ("J18.9", "j189", "J189"):
        assert ix.search(q)[0].code == "J18.9"


def test_search_generic_cancer_rules():
    ix = KcdIndex(SAMPLE)
    assert ix.search("전립선암")[0].code == "C61"           # OO암 → OO의 악성 신생물
    assert ix.search("prostate cancer")[0].code == "C61"
    assert ix.search("bladder cancer")[0].code == "C67"     # gallbladder 속 bladder 는 제외


def test_search_short_english_needs_a_word():
    ix = KcdIndex(SAMPLE + [["R68", "기타 전신 증상", "Other symptoms and forms", ""]])
    assert ix.search("ms") == []                      # symptoms · forms 속 ms 는 결과가 아니다
    assert ix.search("copd")[0].code == "J44"


def test_master_loader_keeps_extra_names_as_synonyms():
    recs = [{"상병기호": "N185", "한글명": "만성 콩팥병(5기)", "영문명": "Chronic kidney disease, stage 5"},
            {"상병기호": "N185", "한글명": "신장성 망막염(H32.8*)", "영문명": "Renal retinitis(H32.8*)"},
            {"상병기호": "N185", "한글명": "만성 콩팥병(5기)", "영문명": "Chronic kidney disease, stage 5"},
            {"상병기호": "H328", "한글명": "달리 분류된 질환에서의 기타 맥락망막장애", "영문명": "Other chorioretinal disorders"}]
    rows = kcd_sync.rows_from_records(recs)
    assert [r[0] for r in rows] == ["N18.5", "H32.8"]
    assert rows[0][1] == "만성 콩팥병(5기)" and rows[0][2] == "Chronic kidney disease, stage 5"      # 첫 줄이 대표 명칭
    assert rows[0][3] == "신장성 망막염(H32.8*)|Renal retinitis(H32.8*)" and rows[0][4]["sp"] == 1      # 같은 짝은 한 번만, 짝 유지
    ix = KcdIndex(rows)
    hit = ix.search("신장성 망막염")[0]
    assert hit.code == "N18.5" and kcd_gate.match_basis(hit, "신장성 망막염") in ("동의어에 포함", "동의어 일치")
    got = terms.english_terms("dx: renal retinitis", rows)
    assert got and got[0]["meaning"].startswith("신장성 망막염")          # 동의어는 같은 줄의 한글로 풀고 대표명으로 바꾸지 않는다


def test_compare_before_replace():
    d = kcd_sync.compare_rows([["A00", "콜레라"], ["B04", "원숭이두창"], ["U18", "x"]], [["A00", "콜레라"], ["B04", "엠폭스"], ["V01", "y"]])
    assert d["added"] == ["V01"] and d["removed"] == ["U18"] and d["renamed"] == ["B04"] and d["old"] == d["new"] == 3


def test_search_official_name_before_synonym():
    ix = KcdIndex([["K60", "항문 누공", "Anal fistula", ""], ["K61", "항문 농양", "Anal abscess", "치루를 동반한 항문 누공 농양|"],
                   ["K77.0", "기타 간장애", "Liver disorders", "|Viral hepatitis B25.1†"], ["B16", "급성 B형간염", "Acute hepatitis B", ""]])
    assert ix.search("항문 누공")[0].code == "K60"
    assert ix.search("hepatitis b")[0].code == "B16"


def test_search_sequela_ranked_late_and_long_input_fast():
    ix = KcdIndex(SAMPLE)
    assert ix.search("대퇴골 골절")[0].code == "S72"
    t = time.time()
    ix.search("가" * 500)
    assert time.time() - t < 1.0


# ───────── KCD 나눠 저장 · 전환 (가짜 DB) ─────────
class _FakeDB:
    def __init__(self, legacy):
        self.rows = {("global", "kcdMaster"): legacy}
        self.fail_on = None            # 이 글자가 들어간 key 를 쓰면 실패
        self.corrupt = None            # 이 글자가 들어간 key 를 읽으면 내용이 달라짐
        self.down = False

    def write(self, scope, key, data, by=""):
        if self.down or (self.fail_on and self.fail_on in key):
            raise RuntimeError("write failed")
        self.rows[(scope, key)] = json.loads(json.dumps(data))

    def read(self, scope, key):
        if self.down:
            raise RuntimeError("down")
        got = json.loads(json.dumps(self.rows.get((scope, key))))
        if got and self.corrupt and self.corrupt in key:
            got["rows"] = got["rows"][:-1]
        return got


def _use(monkeypatch, db):
    def fetch(scope, key, default):
        val = db.read(scope, key)
        val = default if val is None else val
        store._cache[(scope, key)] = (time.time(), val)
        return val
    monkeypatch.setattr(store, "configured", lambda: True)
    monkeypatch.setattr(store, "_write", db.write)
    monkeypatch.setattr(store, "_read_row", db.read)
    monkeypatch.setattr(store, "_fetch", fetch)
    monkeypatch.setattr(store, "_cache", {})
    monkeypatch.setattr(store, "_fail", {})
    monkeypatch.setattr(store, "_kcd", {"data": None})


def _big(tag, n=300):
    return {"name": tag, "at": "2026-12-01 10:00", "rows": [[f"A{i:02d}.{i % 10}", f"{tag} 병명 {i}", "name", "", {"b": 1, "a": 2}] for i in range(n)]}


def test_split_rows_respects_size():
    parts = store.split_rows(_big("x")["rows"], 2000)
    assert len(parts) > 3 and sum(len(p) for p in parts) == 300
    assert all(len(json.dumps(p, ensure_ascii=False).encode()) <= 2100 for p in parts)


def test_split_save_switches_only_after_verification(monkeypatch):
    legacy = _big("예전", 50)
    db = _FakeDB(legacy)
    _use(monkeypatch, db)
    monkeypatch.setattr(store, "PART_BYTES", 2000)
    monkeypatch.setattr(store, "split_rows", lambda rows, limit=2000, _f=store.split_rows: _f(rows, 2000))
    assert store.kcd_master()["name"] == "예전"
    for attr, val in (("fail_on", ".002"), ("corrupt", ".001")):          # 저장 실패 · 읽은 내용이 다름 → 전환하지 않는다
        setattr(db, attr, val)
        try:
            store.save_kcd_master(_big("새"), "t")
            raise AssertionError("실패해야 한다")
        except RuntimeError:
            pass
        setattr(db, attr, None)
        assert ("global", store.MANIFEST) not in db.rows and store.kcd_master(fresh=True)["name"] == "예전"
    man = store.save_kcd_master(_big("새"), "t")
    assert len(man["parts"]) > 3 and db.rows[("global", "kcdMaster")] == legacy      # 예전 줄은 그대로
    store._kcd["data"] = None                                              # 다른 서버처럼 처음부터 읽기
    got = store.kcd_master(fresh=True)
    assert got["name"] == "새" and got["rows"] == _big("새")["rows"] and got["ver"] == man["ver"]
    second = store.save_kcd_master(_big("더새"), "t")
    assert store.rollback_kcd_master("t")["ver"] == man["ver"] and store.kcd_master(fresh=True)["name"] == "새"
    assert second["ver"] != man["ver"]


def test_rollback_to_legacy_and_outage_keeps_last_data(monkeypatch):
    db = _FakeDB(_big("예전", 50))
    _use(monkeypatch, db)
    store.save_kcd_master(_big("새"), "t")
    assert store.kcd_master(fresh=True)["name"] == "새"
    db.down = True
    assert store.kcd_master(fresh=True)["name"] == "새"                     # DB가 끊겨도 쓰던 데이터를 유지
    db.down = False
    store._fail.clear()
    assert store.rollback_kcd_master("t")["off"] and store.kcd_master(fresh=True)["name"] == "예전"


def test_broken_parts_never_give_partial_data(monkeypatch):
    db = _FakeDB(_big("예전", 50))
    _use(monkeypatch, db)
    man = store.save_kcd_master(_big("새"), "t")
    del db.rows[("global", man["parts"][0])]
    store._kcd["data"] = None
    assert store.kcd_master(fresh=True)["rows"] == []                       # 일부만 읽은 데이터는 쓰지 않는다


# ───────── 사용자별 메뉴 권한 ─────────
def test_menu_permissions_only_restrict_within_role():
    user = perms.allowed("user", None)
    assert "search" in user and "nlp" in user and not user & {"dash", "users", "kcd", "dict"}
    # 계정 설정으로 권한 밖 메뉴가 열리지는 않는다
    assert "dict" not in perms.allowed("user", {"menuDeny": [], "menus": ["dict"]})
    cut = perms.allowed("user", {"menuDeny": ["nlp", "search"]})
    assert "nlp" not in cut and "search" not in cut and "cond" not in cut and "index" in cut
    assert perms.allowed("sysadmin", {"menuDeny": list(perms.ALL)}) == set(perms.ALL)          # 시스템 관리자는 잠기지 않는다


def test_menu_permissions_guard_pages():
    menus = perms.allowed("user", {"menuDeny": ["search", "nlp"]})
    assert not perms.can_open("/search", menus) and not perms.can_open("/nlp", menus) and perms.can_open("/index", menus)
    assert perms.can_open("/detail", menus) and perms.can_open("/password", menus)
    assert not perms.can_open("/detail", {"history"})
    assert perms.first_page(menus) == "/index" and perms.first_page(set()) == ""


# ───────── 응급의료기관 조회 (시험판) — 가짜 응답만 쓴다 ─────────
_ER_OK = """<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header><body><items>
<item><hpid>T2</hpid><dutyName>시험병원 나</dutyName><dutyTel3>02-000-0002</dutyTel3><hvidate>20261201090000</hvidate><hvec>-2</hvec></item>
<item><hpid>T1</hpid><dutyName>시험병원 &lt;가&gt;</dutyName><hvidate></hvidate><hvec>5</hvec><hvoc>0</hvoc></item>
</items><totalCount>2</totalCount></body></response>""".encode("utf-8")


class _ErResp:
    def __init__(self, status, content):
        self.status_code, self.content = status, content


def _er_reset(monkeypatch, reply):
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(params)
        if isinstance(reply[0], Exception):
            raise reply[0]
        return reply[0]
    monkeypatch.setattr(er.httpx, "get", fake_get)
    monkeypatch.setenv("DATA_GO_KR_KEY", "SECRET-KEY%3D%3D")
    er._cache.clear(), er._fail.clear(), er._locks.clear()
    return calls


def test_er_parse_keeps_missing_values_unknown():
    got = er.parse(_ER_OK)
    first, second = got["items"]
    assert got["total"] == 2 and first["name"] == "시험병원 <가>" and first["hvec"] == 5 and first["hvoc"] == 0
    assert first["hvgc"] is None and first["at"] is None and second["hvec"] == -2          # 없는 값은 0이 아니다
    from app.phase9 import table_html
    out = table_html(got["items"], er.now_kst())
    assert "&lt;가&gt;" in out and "<가>" not in out and "정보 없음" in out and "입력 시각 확인 불가" in out
    for title in ["기관 대표전화", "응급실 일반병상", "수술실", "일반 중환자실", "일반 입원실"]:       # 활용가이드의 항목 이름
        assert f"<th>{title}</th>" in out
    assert "응급실 전화" not in out


def test_er_cache_and_no_stale_result_after_failure(monkeypatch):
    reply = [_ErResp(200, _ER_OK)]
    calls = _er_reset(monkeypatch, reply)
    er.fetch("서울특별시", "강남구")
    er.fetch("서울특별시", " 강남구 ")
    assert len(calls) == 1 and calls[0]["serviceKey"] == "SECRET-KEY==" and calls[0]["STAGE2"] == "강남구"
    er._cache[("서울특별시", "강남구")] = (time.monotonic() - er.CACHE_SEC - 1, er._cache[("서울특별시", "강남구")][1])
    reply[0] = _ErResp(500, b"")
    for _ in range(2):                                    # 실패하면 이전 결과를 주지 않고, 잠깐은 다시 호출하지도 않는다
        try:
            er.fetch("서울특별시", "강남구")
            raise AssertionError("이전 결과를 돌려주면 안 된다")
        except er.ErError:
            pass
    assert len(calls) == 2


def test_er_errors_never_expose_key(monkeypatch):
    bad_xml = b"<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>X</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
    for reply in [RuntimeError("https://apis.data.go.kr/x?serviceKey=SECRET-KEY"), _ErResp(401, b"SECRET-KEY"),
                  _ErResp(200, b"Unauthorized SECRET-KEY"), _ErResp(200, bad_xml)]:
        _er_reset(monkeypatch, [reply])
        try:
            er.fetch("서울특별시")
            raise AssertionError("실패해야 한다")
        except er.ErError as ex:
            assert "SECRET" not in str(ex) and ex.__cause__ is None
    calls = _er_reset(monkeypatch, [_ErResp(200, _ER_OK)])
    monkeypatch.setenv("DATA_GO_KR_KEY", "")
    try:
        er.fetch("서울특별시")
        raise AssertionError("키가 없으면 호출하지 않는다")
    except er.ErError:
        assert not calls


def test_er_trial_is_off_until_granted_separately():
    assert "er" in perms.allowed("sysadmin", None)
    assert "er" not in perms.allowed("orgadmin", None) and "er" not in perms.allowed("user", None)
    assert not perms.can_open("/er", perms.allowed("user", None))
    for role in ("user", "orgadmin"):
        got = perms.allowed(role, {"menuGrant": ["er"]})
        assert "er" in got and "dict" not in got and perms.can_open("/er", got)


def test_er_places_only_valid_coordinates_and_cached(monkeypatch):
    xml = """<response><header><resultCode>00</resultCode></header><body><items>
<item><hpid>T1</hpid><dutyAddr>시험주소 &lt;1&gt;</dutyAddr><wgs84Lat>37.5</wgs84Lat><wgs84Lon>127.0</wgs84Lon></item>
<item><hpid>T2</hpid><wgs84Lat>0</wgs84Lat><wgs84Lon>0</wgs84Lon></item>
<item><hpid>T3</hpid><wgs84Lat></wgs84Lat><wgs84Lon>127.1</wgs84Lon></item></items></body></response>""".encode("utf-8")
    calls = _er_reset(monkeypatch, [_ErResp(200, xml)])
    er._places.clear()
    got = er.fetch_places("서울특별시", "강남구")
    er.fetch_places("서울특별시", "강남구")
    assert list(got) == ["T1"] and got["T1"]["pos"] == (37.5, 127.0)
    assert len(calls) == 1 and calls[0]["Q0"] == "서울특별시" and calls[0]["Q1"] == "강남구" and "STAGE1" not in calls[0]


def test_er_map_colors_popup_and_pin():
    from app.phase9 import dot_kind, popup_html, table_html
    now = er.now_kst()
    x = {"id": "T1", "name": "시험병원 <script>, 가", "tel": "02-000-0000", "at": now, "hvec": 3, "hvoc": 1, "hvicc": None, "hvgc": 2}
    assert dot_kind(x, now) == "ok" and dot_kind({**x, "hvec": -1}, now) == "zero" and dot_kind({**x, "hvec": None}, now) == "unknown"
    assert dot_kind({**x, "at": None}, now) == "unknown"
    assert dot_kind({**x, "at": now - __import__("datetime").timedelta(minutes=er.OLD_MIN)}, now) == "unknown"
    out = popup_html(x, {"addr": "<b>주소</b>", "pos": (37.5, 127.0)}, now)
    assert "<script>" not in out and "<b>주소</b>" not in out and "map.kakao.com/link/to/" in out and "기관 대표전화" in out
    assert 'data-erpin="T1"' in table_html([x], now, {"T1": {}}) and "data-erpin" not in table_html([x], now, {})


def test_er_map_focuses_cluster_only_when_far_points_shrink_it():
    from app.phase9 import bounds, core_points
    city = [(37.45 + i * 0.008, 126.65 + (i % 4) * 0.02) for i in range(10)]
    island = (37.958, 124.714)
    core = core_points(city + [island])
    assert island not in core and set(city) <= set(core)
    assert core_points(city) == city                                      # 고르게 모여 있으면 전체
    spread = [(35.0 + i * 0.25, 126.8 + (i % 5) * 0.3) for i in range(12)]
    assert core_points(spread) == spread                                  # 넓게 퍼진 지역도 전체
    assert core_points([city[0], island]) == [city[0], island]
    assert bounds([island, city[0]]) == [[37.45, 124.714], [37.958, 126.65]]


def test_ai_guide_cache_expires_and_is_bounded(monkeypatch):
    from app import detail_view as dv
    dv._ai_cache.clear()
    dv.ai_cache_put(("A00.9", "ko", "en"), {"text": "지침", "at": "12-01 10:00"})
    assert dv.ai_cache_get(("A00.9", "ko", "en"))["text"] == "지침"
    assert dv.ai_cache_get(("A00.9", "바뀐 이름", "en")) is None               # KCD 데이터의 이름이 바뀌면 새로 만든다
    now = time.monotonic()
    monkeypatch.setattr(dv.time, "monotonic", lambda: now + dv.AI_TTL + 5)
    assert dv.ai_cache_get(("A00.9", "ko", "en")) is None
    monkeypatch.undo()
    monkeypatch.setattr(dv, "AI_MAX", 3)
    for i in range(6):
        dv.ai_cache_put((str(i),), {"text": "x"})
    assert len(dv._ai_cache) == 3 and dv.ai_cache_get(("5",))
    dv._ai_cache.clear()


def test_er_province_box_lists_official_names_and_short_names():
    from app import sidobox
    assert list(sidobox.OPTIONS) == er.SIDO                                # 서버에 보내는 값은 정식 이름 그대로
    out = sidobox.markup()
    assert all(f'data-v="{s}"' in out for s in er.SIDO) and out.count('role="option"') == len(er.SIDO)
    assert 'data-k="충청남도|충남"' in out and "충청남도 (충남)</li>" in out
    assert "e.target.value=" not in sidobox.JS                              # 입력 중인 글자를 스크립트가 덮어쓰지 않는다
