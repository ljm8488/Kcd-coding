"""Supabase `kcm_store` 표(scope, key, data jsonb) 읽기·쓰기 — 기존 웹앱과 같은 공용 DB를 쓴다.

속도: 연결을 재사용하고(매번 새로 접속하지 않음), 캐시가 만료돼도 먼저 이전 값을 돌려준 뒤 뒤에서 새로 읽는다(stale-while-revalidate).
큰 데이터(상병마스터·색인)는 오래 보관하고, 내가 저장한 값은 곧바로 캐시에 반영한다."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

_cache: dict[tuple[str, str], tuple[float, Any]] = {}
TTL = 60  # 초 — 다른 PC에서 바꾼 값을 1분 안에 반영 (만료 후에는 이전 값을 먼저 돌려주고 뒤에서 새로 읽음)
TTL_BY_KEY = {("global", "kcdMaster"): 3600, ("global", "ltTrees"): 3600,   # 크고 자주 안 바뀌는 데이터
              ("global", "kcdMasterV2"): 300}                                # KCD 전환 정보(작다) — 바꾸면 5분 안에 반영
_refreshing: set[tuple[str, str]] = set()
_lock = threading.Lock()
last_error: tuple[float, str] | None = None     # 마지막 공용 DB 읽기 실패 (시각, 내용) — 점검·표시용
_fail: dict[tuple[str, str], float] = {}        # 읽기에 실패한 키 → 이 시각까지는 다시 시도하지 않음

# 접속을 재사용하는 공용 클라이언트 (요청마다 TLS 접속을 새로 만들지 않아 훨씬 빠르다)
client = httpx.Client(timeout=30, limits=httpx.Limits(max_connections=24, max_keepalive_connections=12),
                      headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"})
_pool = ThreadPoolExecutor(max_workers=6)


def configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _headers(extra: dict | None = None) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    if extra:
        h.update(extra)
    return h


def _fetch(scope: str, key: str, default: Any) -> Any:
    r = client.get(f"{SUPABASE_URL}/rest/v1/kcm_store",
                   params={"scope": f"eq.{scope}", "key": f"eq.{key}", "select": "data"}, timeout=60)
    r.raise_for_status()
    rows = r.json()
    val = rows[0]["data"] if rows else default
    _cache[(scope, key)] = (time.time(), val)
    return val


def _refresh_bg(ck: tuple[str, str], default: Any) -> None:
    with _lock:
        if ck in _refreshing:
            return
        _refreshing.add(ck)

    def _w() -> None:
        try:
            _fetch(ck[0], ck[1], default)
        except Exception:  # noqa: BLE001
            pass
        finally:
            with _lock:
                _refreshing.discard(ck)
    _pool.submit(_w)


def get(scope: str, key: str, default: Any = None, fresh: bool = False) -> Any:
    ck = (scope, key)
    hit = _cache.get(ck)
    if hit and not fresh:
        age, ttl = time.time() - hit[0], TTL_BY_KEY.get(ck, TTL)
        if age < ttl:
            return hit[1]
        if configured():          # 만료됐어도 이전 값을 바로 돌려주고, 새 값은 뒤에서 읽는다
            _refresh_bg(ck, default)
            return hit[1]
    if not configured():
        return default
    if _fail.get(ck, 0) > time.time():        # 방금 실패했으면 몇 초 동안은 다시 접속하지 않고 바로 기본값 (화면마다 오래 기다리지 않게)
        return hit[1] if hit else default
    try:
        return _fetch(scope, key, default)
    except Exception as ex:  # noqa: BLE001      # 공용 DB가 잠깐 안 될 때 화면이 500 오류로 멈추지 않게 기본값으로 계속 간다
        global last_error
        last_error = (time.time(), f"{scope}/{key}: {type(ex).__name__}")
        _fail[ck] = time.time() + 8
        return hit[1] if hit else default


def get_many(items: list[tuple[str, str, Any]], fresh: bool = False) -> list[Any]:
    """여러 값을 동시에 읽는다 — (scope, key, default) 목록 → 같은 순서의 값."""
    return list(_pool.map(lambda it: get(it[0], it[1], it[2], fresh), items))


def _write(scope: str, key: str, data: Any, by: str = "") -> None:
    """DB에 저장만 한다 (캐시에 넣지 않는다)"""
    if not configured():
        raise RuntimeError("SUPABASE_URL / SUPABASE_KEY 환경변수가 설정되지 않았습니다.")
    body = {"scope": scope, "key": key, "data": data,
            "updated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(), "updated_by": by}
    r = client.post(f"{SUPABASE_URL}/rest/v1/kcm_store", params={"on_conflict": "scope,key"},
                    json=body, headers={"Prefer": "resolution=merge-duplicates", "Content-Type": "application/json"}, timeout=120)
    r.raise_for_status()


def put(scope: str, key: str, data: Any, by: str = "") -> None:
    _write(scope, key, data, by)
    _cache[(scope, key)] = (time.time(), data)


def _read_row(scope: str, key: str) -> Any:
    """캐시 없이 읽는다 — 없으면 None, 접속 실패는 예외 (빈 값으로 넘어가지 않게)"""
    r = client.get(f"{SUPABASE_URL}/rest/v1/kcm_store",
                   params={"scope": f"eq.{scope}", "key": f"eq.{key}", "select": "data"}, timeout=60)
    r.raise_for_status()
    rows = r.json()
    return rows[0]["data"] if rows else None


# 편의 함수
def accounts(fresh: bool = False) -> list[dict]:
    return get("global", "accounts", [], fresh) or []


def orgs(fresh: bool = False) -> list[dict]:
    return get("global", "orgs", [], fresh) or []


def sys_admin(fresh: bool = False) -> dict | None:
    return get("global", "sysAdmin", None, fresh)


# ───────────────────────── KCD 상병마스터 ─────────────────────────
# 한 줄(kcdMaster)에 통째로 저장하면 커서 DB의 처리 시간 제한에 걸린다. 그래서 작은 묶음(kcdPart.버전.번호)으로 나눠 저장하고,
# 모두 다시 읽어 확인한 뒤 마지막에 작은 전환 정보(kcdMasterV2)만 바꾼다. 중간에 실패하면 전환 정보가 그대로라 쓰던 데이터를 계속 쓴다.
# 전환 정보가 없거나 off 이면 예전 방식의 kcdMaster(이전 웹앱도 쓰는 줄)를 읽는다. 분할 저장은 kcdMaster 를 건드리지 않는다.
MANIFEST = "kcdMasterV2"
PART_BYTES = 1_200_000
_META = ("name", "at", "by", "source", "en_source")
_kcd: dict = {"data": None}            # 마지막으로 정상적으로 돌려준 데이터
_kcd_lock = threading.Lock()
_kcd_loading: set[str] = set()


def digest(rows: list) -> str:
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def split_rows(rows: list, limit: int = PART_BYTES) -> list[list]:
    parts: list[list] = []
    cur: list = []
    size = 0
    for r in rows:
        n = len(json.dumps(r, ensure_ascii=False).encode("utf-8")) + 2
        if cur and size + n > limit:
            parts.append(cur)
            cur, size = [], 0
        cur.append(r)
        size += n
    if cur:
        parts.append(cur)
    return parts


def _assemble(man: dict) -> dict:
    """전환 정보가 가리키는 묶음을 모두 읽어 하나로 — 개수나 내용이 다르면 예외"""
    with ThreadPoolExecutor(max_workers=4) as ex:       # 공용 작업 풀과 따로 둔다 (서로 기다리다 멈추지 않게)
        got = list(ex.map(lambda k: _read_row("global", k), man["parts"]))
    if any(not isinstance(p, dict) or p.get("ver") != man["ver"] for p in got):
        raise RuntimeError("KCD 데이터 묶음이 빠졌거나 버전이 다릅니다.")
    rows = [r for p in got for r in p["rows"]]
    if len(rows) != man.get("count") or digest(rows) != man.get("sha"):
        raise RuntimeError("KCD 데이터 묶음의 내용이 전환 정보와 다릅니다.")
    return {**{k: man[k] for k in _META if k in man}, "rows": rows, "ver": man["ver"]}


def _load_split(man: dict) -> dict | None:
    global last_error
    with _kcd_lock:
        cur = _kcd["data"]
        if cur and cur.get("ver") == man["ver"]:
            return cur
        if _fail.get(("global", "kcdParts"), 0) > time.time():
            return None
        try:
            _kcd["data"] = _assemble(man)
        except Exception as ex:  # noqa: BLE001
            last_error = (time.time(), f"kcdParts: {type(ex).__name__}")
            _fail[("global", "kcdParts")] = time.time() + 8
            return None
        _cache.pop(("global", "kcdMaster"), None)         # 예전 방식 데이터는 메모리에서 내린다
        return _kcd["data"]


def _load_split_bg(man: dict) -> None:
    if man["ver"] in _kcd_loading:
        return
    _kcd_loading.add(man["ver"])

    def work() -> None:
        try:
            _load_split(man)
        finally:
            _kcd_loading.discard(man["ver"])
    threading.Thread(target=work, daemon=True).start()


def kcd_master(fresh: bool = False) -> dict:
    empty = {"name": "", "rows": [], "at": ""}
    man = get("global", MANIFEST, None, fresh)
    last = _kcd["data"]
    if not (isinstance(man, dict) and man.get("parts") and not man.get("off")):
        if man is None and ("global", MANIFEST) in _fail and _fail[("global", MANIFEST)] > time.time() and last:
            return last                                    # 전환 정보를 못 읽은 것일 수 있으면 쓰던 데이터를 계속 쓴다
        got = get("global", "kcdMaster", empty, fresh) or {"rows": []}
        if got.get("rows"):
            _kcd["data"] = got
        return got
    if last and last.get("ver") == man["ver"]:
        return last
    if last and not fresh:                                 # 새 버전은 뒤에서 읽고, 다 읽을 때까지 쓰던 데이터를 보여 준다 (화면이 멈추지 않게)
        _load_split_bg(man)
        return last
    return _load_split(man) or last or empty


def _slim(man: dict | None) -> dict | None:
    return {k: v for k, v in man.items() if k != "prev"} if man else None


def save_kcd_master(data: dict, by: str = "", progress=None) -> dict:
    """KCD 데이터를 나눠 저장하고, 모두 확인되면 전환한다. 실패하면 예외 — 이때 앱이 쓰는 데이터는 바뀌지 않는다."""
    rows = data.get("rows") or []
    if len(rows) < 10:
        raise ValueError("저장할 KCD 데이터가 너무 적습니다.")
    rows = json.loads(json.dumps(rows, ensure_ascii=False))          # 쓰는 중인 목록과 분리
    sha = digest(rows)
    ver = _dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + sha[:8]
    parts = split_rows(rows)
    keys = [f"kcdPart.{ver}.{i:03d}" for i in range(len(parts))]
    for i, (key, part) in enumerate(zip(keys, parts)):
        _write("global", key, {"ver": ver, "i": i, "rows": part}, by)
        if progress:
            progress(f"저장 {i + 1} / {len(parts)}묶음")
    for i, (key, part) in enumerate(zip(keys, parts)):                # 전환하기 전에 모두 다시 읽어 대조
        got = _read_row("global", key)
        if not got or got.get("rows") != part:
            raise RuntimeError(f"저장한 {i + 1}번째 묶음을 다시 읽은 내용이 다릅니다. 데이터는 전환하지 않았습니다.")
        if progress:
            progress(f"확인 {i + 1} / {len(parts)}묶음")
    prev = _read_row("global", MANIFEST)
    man = {**{k: data[k] for k in _META if data.get(k)}, "ver": ver, "parts": keys, "count": len(rows), "sha": sha, "prev": _slim(prev)}
    put("global", MANIFEST, man, by=by)
    if _read_row("global", MANIFEST) != man:
        raise RuntimeError("전환 정보를 다시 읽은 내용이 다릅니다. 상태를 확인하세요.")
    _fail.pop(("global", "kcdParts"), None)
    _kcd["data"] = {**{k: man[k] for k in _META if k in man}, "rows": rows, "ver": ver}
    _cache.pop(("global", "kcdMaster"), None)
    return man


def rollback_kcd_master(by: str = "") -> dict:
    """직전에 쓰던 데이터로 되돌린다 (전환 정보만 바꾼다). 직전이 예전 방식이면 off 로 표시해 kcdMaster 를 읽게 한다."""
    man = _read_row("global", MANIFEST)
    if not man:
        raise RuntimeError("전환 정보가 없습니다. 지금도 예전 방식의 데이터를 쓰고 있습니다.")
    prev = man.get("prev")
    back = {**prev, "prev": _slim(man)} if prev and prev.get("parts") else {"off": True, "prev": _slim(man)}
    put("global", MANIFEST, back, by=by)
    _fail.pop(("global", "kcdParts"), None)
    _kcd["data"] = None
    return back


def warm() -> None:
    """서버가 켜질 때 자주 쓰는 데이터를 미리 읽어 둔다 → 첫 접속자가 기다리지 않는다."""
    try:
        get_many([("global", "accounts", []), ("global", "orgs", []), ("global", "sysAdmin", None),
                  ("global", "ltTrees", []), ("global", "authCfg", {})])
        kcd_master()
    except Exception:  # noqa: BLE001
        pass
