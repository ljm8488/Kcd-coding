"""응급실 실시간 가용병상 조회 (시험판) — 국립중앙의료원_전국 응급의료기관 정보 조회 서비스 (data.go.kr 15000563).

· 결과는 DB · 파일에 저장하지 않는다. 같은 지역을 여러 번 눌러도 CACHE_SEC 안에는 한 번만 호출한다(서버 메모리).
· 조회에 실패하면 이전 결과를 돌려주지 않는다 — 오래된 병상 수가 지금 정보처럼 보이지 않게.
· 인증키는 서버 환경변수 DATA_GO_KR_KEY 만 쓴다. 요청 주소에 키가 들어가므로, 예외 내용을 화면·로그에 그대로 내보내지 않는다.
· 항목 이름은 공식 활용가이드 6.0판(2026-08-27)의 ‘응급실 실시간 가용병상정보 조회’ 표를 따른다.
  hvec 일반(응급실일반병상) · hvoc [기타] 수술실 · hvicc [중환자실] 일반 · hvgc [입원실] 일반 · hvidate 입력일시
  · dutyTel3 **기관대표전화**(이 조회에서는 응급실 직통이 아니다). 가이드에 음수 값의 설명은 없다.
· 지도 위치는 같은 서비스의 ‘응급의료기관 목록정보 조회’(Q0 · Q1 → hpid · dutyAddr · wgs84Lat · wgs84Lon)에서 받아
  기관코드(hpid)로만 연결한다. 이름이 비슷하다고 짝짓지 않는다. **이용자의 위치는 받지도 쓰지도 않는다.**
"""
from __future__ import annotations

import datetime as _dt
import logging
import os
import threading
import time
import xml.etree.ElementTree as ET

import httpx

from .kcd_sync import clean_key

logging.getLogger("httpx").setLevel(logging.WARNING)          # INFO 로그에는 요청 주소(인증키 포함)가 남는다

URL = "https://apis.data.go.kr/B552657/ErmctInfoInqireService/getEmrrmRltmUsefulSckbdInfoInqire"
PLACE_URL = "https://apis.data.go.kr/B552657/ErmctInfoInqireService/getEgytListInfoInqire"
SOURCE = "국립중앙의료원 · 전국 응급의료기관 정보 조회 서비스 (공공데이터포털 15000563)"
SIDO = ["서울특별시", "부산광역시", "대구광역시", "인천광역시", "광주광역시", "대전광역시", "울산광역시", "세종특별자치시",
        "경기도", "강원특별자치도", "충청북도", "충청남도", "전북특별자치도", "전라남도", "경상북도", "경상남도", "제주특별자치도"]
BEDS = [("hvec", "응급실 일반병상"), ("hvoc", "수술실"), ("hvicc", "일반 중환자실"), ("hvgc", "일반 입원실")]
TEL_LABEL = "기관 대표전화"
GUIDE = "OpenAPI 활용가이드 6.0판 (2026-08-27)"
ROWS = 500
CACHE_SEC = 60          # 같은 지역은 이 시간 안에는 다시 호출하지 않는다
FAIL_SEC = 10           # 실패한 지역은 잠깐 다시 호출하지 않는다
OLD_MIN = 30            # 병원이 입력한 지 이만큼 지나면 ‘오래된 정보’로 표시
RESULT_SEC = 180        # 화면에 띄운 결과가 이만큼 지나면 다시 조회하라고 알린다
PLACE_CACHE_SEC = 86400   # 병원 주소 · 좌표는 자주 바뀌지 않아 하루 동안 다시 부르지 않는다
KST = _dt.timezone(_dt.timedelta(hours=9))


class ErError(RuntimeError):
    """화면에 그대로 보여 줘도 되는 안내 문구만 담는다"""


_cache: dict[tuple[str, str], tuple[float, dict]] = {}
_fail: dict[tuple[str, str], tuple[float, str]] = {}
_locks: dict[tuple[str, str], threading.Lock] = {}
_places: dict[tuple[str, str], tuple[float, dict]] = {}
_guard = threading.Lock()
_calls = {"day": "", "n": 0}


def api_key() -> str:
    return clean_key(os.environ.get("DATA_GO_KR_KEY", ""))


def now_kst() -> _dt.datetime:
    return _dt.datetime.now(KST)


def calls_today() -> int:
    return _calls["n"] if _calls["day"] == now_kst().strftime("%Y%m%d") else 0


def _count() -> None:
    with _guard:
        day = now_kst().strftime("%Y%m%d")
        if _calls["day"] != day:
            _calls.update(day=day, n=0)
        _calls["n"] += 1


def _int(text: str | None) -> int | None:
    try:
        return int((text or "").strip())
    except ValueError:
        return None             # 값이 없으면 0이 아니라 ‘정보 없음’


def _time(text: str | None) -> _dt.datetime | None:
    try:
        return _dt.datetime.strptime((text or "").strip(), "%Y%m%d%H%M%S").replace(tzinfo=KST)
    except ValueError:
        return None


def age_minutes(at: _dt.datetime | None, now: _dt.datetime | None = None) -> int | None:
    """병원이 정보를 입력한 지 몇 분 — 시각이 없거나 미래(5분 넘게)면 알 수 없음"""
    if not at:
        return None
    sec = ((now or now_kst()) - at).total_seconds()
    return None if sec < -300 else max(0, int(sec // 60))


def _root(content: bytes) -> ET.Element:
    """응답 XML 확인 — 정상 응답이 아니면 ErError"""
    if len(content) > 5_000_000 or b"<!DOCTYPE" in content or b"<!ENTITY" in content:
        raise ErError("응답 형식이 예상과 다릅니다.")
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        raise ErError("응답을 읽지 못했습니다. 활용신청이 승인됐는지 확인하세요.") from None
    reason = (root.findtext(".//returnReasonCode") or "").strip()
    code = (root.findtext(".//resultCode") or "").strip()
    if reason or code != "00":
        c = reason or code
        hint = {"20": "이 API를 사용할 수 없는 인증키입니다. 활용신청 상태를 확인하세요.",
                "22": "오늘 호출 한도를 넘었습니다.",
                "23": "짧은 시간에 너무 많이 호출했습니다. 잠시 후 다시 시도하세요.",
                "30": "등록되지 않은 인증키입니다. 이 API의 활용신청과 인증키를 확인하세요.",
                "31": "인증키의 사용 기간이 지났습니다."}.get(c, "API가 정상 응답을 주지 않았습니다.")
        raise ErError(f"{hint} (응답 코드 {c if c.isdigit() else '확인 불가'})")
    return root


def parse(content: bytes) -> dict:
    """가용병상 응답 → {"items": [...], "total": n}"""
    root = _root(content)
    items = []
    for it in root.iter("item"):
        name = (it.findtext("dutyName") or "").strip()
        if not name:
            continue
        items.append({"id": (it.findtext("hpid") or "").strip(), "name": name,
                      "tel": (it.findtext("dutyTel3") or "").strip(),
                      "at": _time(it.findtext("hvidate")),
                      **{k: _int(it.findtext(k)) for k, _ in BEDS}})
    total = _int(root.findtext(".//totalCount"))
    return {"items": sorted(items, key=lambda x: x["name"]), "total": len(items) if total is None else total}


def _coord(lat: str | None, lon: str | None) -> tuple[float, float] | None:
    """우리나라 범위의 좌표만 — 비었거나 이상한 값은 지도에 찍지 않는다"""
    try:
        a, o = float((lat or "").strip()), float((lon or "").strip())
    except ValueError:
        return None
    return (a, o) if 32.5 <= a <= 39.5 and 124.0 <= o <= 132.0 else None


def parse_places(content: bytes) -> dict:
    """목록정보 응답 → {기관코드: {"addr", "pos"}} (좌표가 올바른 곳만)"""
    out = {}
    for it in _root(content).iter("item"):
        hpid, pos = (it.findtext("hpid") or "").strip(), _coord(it.findtext("wgs84Lat"), it.findtext("wgs84Lon"))
        if hpid and pos:
            out[hpid] = {"addr": (it.findtext("dutyAddr") or "").strip(), "pos": pos}
    return out


def _get(url: str, params: dict) -> bytes:
    _count()
    try:
        r = httpx.get(url, params=params, timeout=15)
        status, content = r.status_code, r.content
    except httpx.TimeoutException:
        raise ErError("API 응답이 15초 안에 오지 않았습니다. 잠시 후 다시 시도하세요.") from None
    except Exception:  # noqa: BLE001      # 예외 내용에는 인증키가 든 주소가 있을 수 있다
        raise ErError("API에 연결하지 못했습니다. 잠시 후 다시 시도하세요.") from None
    if status in (401, 403):
        raise ErError(f"인증에 실패했습니다. 이 API의 활용신청이 승인됐는지 확인하세요. (HTTP {status})")
    if status == 429:
        raise ErError("호출 한도를 넘었습니다. (HTTP 429)")
    if status != 200:
        raise ErError(f"API 서버 오류입니다. 잠시 후 다시 시도하세요. (HTTP {status})")
    return content


def _request(sido: str, sigungu: str, key: str) -> dict:
    params = {"serviceKey": key, "STAGE1": sido, "pageNo": 1, "numOfRows": ROWS}
    if sigungu:
        params["STAGE2"] = sigungu
    return parse(_get(URL, params))


def _request_places(sido: str, sigungu: str, key: str) -> dict:
    params = {"serviceKey": key, "Q0": sido, "pageNo": 1, "numOfRows": ROWS}
    if sigungu:
        params["Q1"] = sigungu
    return parse_places(_get(PLACE_URL, params))


def fetch_places(sido: str, sigungu: str = "") -> dict:
    """지도에 쓸 병원 위치 {기관코드: {"addr", "pos"}} — 실패하면 ErError"""
    sido, sigungu = (sido or "").strip(), " ".join((sigungu or "").split())[:20]
    key = api_key()
    if sido not in SIDO or not key:
        raise ErError("위치를 조회할 수 없습니다.")
    ck = (sido, sigungu)
    with _guard:
        if len(_places) > 300:
            _places.clear()
        lock = _locks.setdefault(("위치 " + sido, sigungu), threading.Lock())
    with lock:
        hit = _places.get(ck)
        if hit and time.monotonic() - hit[0] < PLACE_CACHE_SEC:
            return hit[1]
        got = _request_places(sido, sigungu, key)
        if got:                       # 빈 결과는 담아 두지 않는다
            _places[ck] = (time.monotonic(), got)
        return got


def fetch(sido: str, sigungu: str = "") -> dict:
    """{"items", "total", "fetched_at"} — 실패하면 ErError (이전 결과로 대신하지 않는다)"""
    sido, sigungu = (sido or "").strip(), " ".join((sigungu or "").split())[:20]
    if sido not in SIDO:
        raise ErError("시·도를 선택하세요.")
    key = api_key()
    if not key:
        raise ErError("인증키가 설정되지 않았습니다. 서버 환경변수 DATA_GO_KR_KEY를 확인하세요.")
    ck = (sido, sigungu)
    with _guard:
        if len(_locks) > 300:                       # 시·군·구 입력이 제각각이어도 메모리가 계속 늘지 않게
            _locks.clear(), _cache.clear(), _fail.clear()
        lock = _locks.setdefault(ck, threading.Lock())
    with lock:                                      # 여러 사람이 동시에 눌러도 한 번만 호출
        hit = _cache.get(ck)
        if hit and time.monotonic() - hit[0] < CACHE_SEC:
            return hit[1]
        bad = _fail.get(ck)
        if bad and time.monotonic() - bad[0] < FAIL_SEC:
            raise ErError(bad[1])
        _cache.pop(ck, None)
        try:
            got = {**_request(sido, sigungu, key), "fetched_at": now_kst()}
        except ErError as ex:
            _fail[ck] = (time.monotonic(), str(ex))
            raise
        _fail.pop(ck, None)
        _cache[ck] = (time.monotonic(), got)
        return got
