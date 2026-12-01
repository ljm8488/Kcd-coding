"""해부학적 부위 판정과 이미지 걸러내기"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import amr, anatomy  # noqa: E402
from app.main import app as _app  # noqa: E402,F401  (phase4 는 main 을 거쳐 불러온다)
from app.phase4 import find_part, split_query  # noqa: E402


@pytest.mark.parametrize("q", ["반코마이신내성장내구균", "반코마이신 내성 장알균", "코로나19", "중간", "시간 경과", "범위", "위험", "위축", "발열", "발작",
                               "재발", "손상", "목적", "항목", "폐경", "폐쇄", "장폐색", "대장균 감염", "인두유종바이러스", "기다리"])
def test_letters_inside_words_are_not_body_parts(q):
    assert find_part(q) == ""


@pytest.mark.parametrize("q,part", [
    ("코", "코"), ("코의 골절", "코"), ("위암", "위"), ("급성위염", "위"), ("간경변", "간"), ("지방간", "간"), ("알코올성 간염", "간"),
    ("폐렴", "폐"), ("폐색전증", "폐"), ("뇌경색", "뇌"), ("외상성뇌손상", "뇌"), ("눈 화상", "눈"), ("손 골절", "손"), ("발 궤양", "발"),
    ("손가락 골절", "손가락"), ("발목염좌", "발목"), ("손목", "손목"), ("대장암", "대장"), ("대장용종", "대장"), ("인두염", "인두"), ("고관절 탈구", "고관절"),
])
def test_real_body_parts_are_still_found(q, part):
    assert find_part(q) == part


def test_split_query_keeps_disease_type():
    assert split_query("손가락 골절") == ("손가락", "골절")
    assert split_query("반코마이신내성장내구균") == ("", "")


def test_the_reported_term_is_recognised_by_the_resistance_check():
    assert [f["key"] for f in amr.detect("반코마이신내성장내구균")] == ["VRE"]


def _commons(*titles):
    return json.dumps({"query": {"pages": {str(i): {"title": f"File:{t}.png", "index": i, "imageinfo": [
        {"mime": "image/png", "url": f"https://x/{i}", "thumburl": f"https://x/{i}t"}]} for i, t in enumerate(titles)}}})


def test_gray_colour_pictures_are_not_anatomy_plates():
    wrong = ["Ashy-gray tube-nosed bat", "X59 Flying 004-Gray-Nose-AUG", "Gray paper bag with sad smiley over head with red nose",
             "The Royal National Throat, Nose and Ear Hospital, Gray's Inn Rd", "GRAY(1852) pg165 KHANDALLA - THEDUKE'S NOSE"]
    right = ["Gray852 nose", "Sobotta 1909 nose", "Blausen 0000 NoseAnatomy", "Human nose cartilage", "Gray's Anatomy plate nose"]
    got = anatomy.parse_commons(_commons(*wrong, *right), anatomy.HUMAN_ANAT, re.compile("nose", re.I), re.compile("sobotta", re.I))
    assert sorted(x["title"] for x in got) == sorted(right)
