"""이메일 로그인 — Gmail 이 아닌 주소도 등록 · 로그인할 수 있다 (가상 계정)"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security import authenticate, is_email, pw_key  # noqa: E402


@pytest.mark.parametrize("mail", ["aaaa@core.kr", "name@gmail.com", "first.last@hospital.co.kr", "A_B+1@Sub.Example.org", " aaaa@core.kr "])
def test_ordinary_addresses_are_accepted(mail):
    assert is_email(mail)


@pytest.mark.parametrize("mail", ["", "aaaa", "aaaa@", "@core.kr", "aaaa@core", "a b@core.kr", "aaaa@@core.kr", "aaaa@core..kr",
                                  "aaaa@-core.kr", "aaaa@core.k", "aaaa@core.123", ".a@core.kr", "a..b@core.kr", "a.@core.kr",
                                  "한글@core.kr", "aaaa@core.kr\nbbbb@core.kr", "<a@core.kr>", "a" * 250 + "@core.kr"])
def test_broken_addresses_are_refused(mail):
    assert not is_email(mail)


def test_non_gmail_account_can_log_in_only_with_right_password_and_org():
    acc = [{"id": "aaaa@core.kr", "name": "시험", "orgId": "o1", "role": "user", "active": True, "noLimit": True,
            "pwHash": pw_key("aaaa@core.kr", "1357")}]
    orgs = [{"id": "o1", "name": "시험기관", "active": True}]
    user, msg = authenticate("gmail", "AAAA@core.kr", "1357", "o1", acc, orgs, None)
    assert msg == "" and user["id"] == "aaaa@core.kr" and user["via"] == "이메일"
    assert authenticate("gmail", "aaaa@core.kr", "0000", "o1", acc, orgs, None)[0] is None
    assert authenticate("gmail", "aaaa@core.kr", "1357", "o2", acc, orgs, None)[0] is None
    assert "형식" in authenticate("gmail", "aaaa@core", "1357", "o1", acc, orgs, None)[1]
