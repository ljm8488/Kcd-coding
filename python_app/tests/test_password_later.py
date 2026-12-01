"""임시 비밀번호 ‘다음에 변경’ — 가상 계정"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security import authenticate, can_postpone_password, hash_strong, must_change_password, pw_key  # noqa: E402


def test_ordinary_account_can_postpone():
    assert can_postpone_password("aaaa@core.kr", {"pwHash2": hash_strong("5937"), "pwTemp": True})


def test_default_admin_password_cannot_be_postponed():
    assert not can_postpone_password("admin", {"pwHash": pw_key("admin", "1234"), "pwTemp": True})
    assert not can_postpone_password("admin", {"pwHash2": hash_strong("1234"), "pwTemp": True})
    assert not can_postpone_password("admin", None) and not can_postpone_password("admin", {})
    assert can_postpone_password("admin", {"pwHash2": hash_strong("8264"), "pwTemp": True})


def test_postponing_lasts_only_for_this_session():
    assert must_change_password({"tempPw": True})
    assert not must_change_password({"tempPw": True, "pwLater": True})
    assert not must_change_password({"tempPw": False})
    # 새로 로그인하면 접속 정보에 pwLater 가 없다
    acc = [{"id": "aaaa@core.kr", "orgId": "o1", "role": "user", "active": True, "noLimit": True,
            "pwHash2": hash_strong("5937"), "pwTemp": True}]
    u, _ = authenticate("gmail", "aaaa@core.kr", "5937", "o1", acc, [{"id": "o1", "name": "시험기관"}], None)
    assert u["pwTemp"] is True and "pwLater" not in u
