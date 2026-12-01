"""사용자별 메뉴 접근 권한.

· 권한(사용자 · 기관 관리자 · 시스템 관리자)으로 쓸 수 있는 메뉴가 먼저 정해지고, 사용자별 설정은 그 안에서 **제한만** 한다.
· 예외: GRANTABLE 메뉴(응급의료기관 · 용어 사전)는 **시스템 관리자가** 계정마다 따로 허용할 수 있다 (menuGrant, 기본은 꺼짐).
· 계정에는 막은 메뉴만 저장한다 (menuDeny). 설정이 없으면 권한의 모든 메뉴 — 새로 생긴 메뉴도 자동으로 쓸 수 있다.
· 시스템 관리자는 항상 모든 메뉴를 쓴다 (스스로 잠기지 않게).
"""
from __future__ import annotations

# 화면에 보여 주는 순서와 묶음 — (키, 이름)
GROUPS = [
    ("조회", [("search", "검색 · 코드 생성"), ("cond", "조건 설정 (검색 하위)"), ("index", "3권 색인 검색"),
              ("kcdlist", "KCD 데이터 목록 검색"), ("nlp", "AI 자동 코딩"),
              ("er", "응급의료기관 (시험)")]),
    ("내 작업", [("history", "코딩 이력"), ("favs", "개인 코드집")]),
    ("관리", [("dash", "대시보드"), ("users", "사용자 관리"), ("kcd", "KCD 데이터"), ("dict", "용어 사전")]),
]
ALL = [k for _, items in GROUPS for k, _ in items]
LABEL = {k: t for _, items in GROUPS for k, t in items}
# 권한이 있어야 쓸 수 있는 메뉴
ROLE_ONLY = {"dash": ("sysadmin", "orgadmin"), "users": ("sysadmin", "orgadmin"), "kcd": ("sysadmin",), "dict": ("sysadmin",),
             "er": ("sysadmin",)}                          # 시험판 — 기본은 시스템 관리자만
# 권한 밖이어도 시스템 관리자가 계정마다 따로 허용할 수 있는 메뉴 (기본은 꺼짐)
#  · er: 시험판 화면이고 공공데이터 인증키의 조회 한도를 함께 쓴다   · dict: 모든 기관이 함께 쓰는 사전을 고친다
GRANTABLE = ("er", "dict")
PATHS = {"/search": "search", "/cond": "cond", "/index": "index", "/kcd/list": "kcdlist", "/nlp": "nlp", "/history": "history",
         "/favs": "favs", "/dash": "dash", "/users": "users", "/kcd": "kcd", "/dict": "dict", "/er": "er", "/detail": "detail"}
HREF = {v: k for k, v in PATHS.items() if v != "detail"}
_DETAIL_FROM = ("search", "index", "kcdlist", "nlp")          # 정밀 분석은 이 화면들에서 여는 기능


def role_menus(role: str) -> list[str]:
    return [k for k in ALL if k not in ROLE_ONLY or role in ROLE_ONLY[k]]


def allowed(role: str, account: dict | None) -> set[str]:
    base = set(role_menus(role))
    if role != "sysadmin":
        base -= set((account or {}).get("menuDeny") or [])
        if "search" not in base:
            base.discard("cond")
        base |= set((account or {}).get("menuGrant") or []) & set(GRANTABLE)
    return base


def can_open(path: str, menus: set[str]) -> bool:
    key = PATHS.get(path)
    if key is None:                       # 로그인 · 비밀번호 변경 등은 메뉴 권한과 무관
        return True
    if key == "detail":
        return any(k in menus for k in _DETAIL_FROM)
    return key in menus


def first_page(menus: set[str]) -> str:
    """처음 보여 줄 화면 — 쓸 수 있는 메뉴가 없으면 빈 문자열"""
    return next((HREF[k] for k in ALL if k in menus and k != "cond"), "")
