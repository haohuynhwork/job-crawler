import pytest

from app.crawler.normalize import (
    USD_TO_VND,
    detect_skills,
    fold,
    normalize_city,
    parse_salary,
    salary_from_jsonld,
)

M = 1_000_000


def test_fold_strips_vietnamese_diacritics():
    assert fold("  Kỹ sư  Phần mềm Đà Nẵng ") == "ky su phan mem da nang"


@pytest.mark.parametrize(
    ("text", "lo", "hi", "neg"),
    [
        ("15 - 25 triệu", 15 * M, 25 * M, False),
        ("Lương: 15tr - 25tr", 15 * M, 25 * M, False),
        ("Up to 30 triệu", None, 30 * M, False),
        ("Tới 30tr", None, 30 * M, False),
        ("Từ 20 triệu", 20 * M, None, False),
        ("20,000,000 - 30,000,000 VND", 20 * M, 30 * M, False),
        ("20.000.000 VND", 20 * M, 20 * M, False),
        ("$1,500 - $2,500", 1500 * USD_TO_VND, 2500 * USD_TO_VND, False),
        ("Up to 2000 USD", None, 2000 * USD_TO_VND, False),
        ("Thỏa thuận", None, None, True),
        ("Competitive", None, None, True),
        ("", None, None, False),
        (None, None, None, False),
    ],
)
def test_parse_salary(text, lo, hi, neg):
    s = parse_salary(text)
    assert (s.min_vnd, s.max_vnd, s.negotiable) == (lo, hi, neg)


def test_salary_from_jsonld_monthly_and_yearly():
    month = salary_from_jsonld(
        {"currency": "VND", "value": {"minValue": 20e6, "maxValue": 30e6, "unitText": "MONTH"}}
    )
    assert (month.min_vnd, month.max_vnd) == (20 * M, 30 * M)
    year = salary_from_jsonld({"currency": "USD", "value": {"value": 24000, "unitText": "YEAR"}})
    assert year.min_vnd == year.max_vnd == 2000 * USD_TO_VND


def test_detect_skills_canonical_and_aliases():
    s = detect_skills("We use Golang, k8s, Postgres and ReactJS with TS / Node.")
    assert {"Go", "Kubernetes", "PostgreSQL", "React", "TypeScript", "Node.js"} <= set(s)


def test_detect_skills_ignores_ambiguous_words_in_prose():
    s = detect_skills("Let's go build something swift with no rust on our process. Node in a graph.")
    assert not {"Go", "Swift", "Rust", "Node.js"} & set(s)


def test_detect_skills_vietnamese_list():
    assert {"Java", "Spring Boot", "Kafka"} <= set(detect_skills("Yêu cầu: Java, Spring Boot và Kafka"))


@pytest.mark.parametrize(
    ("raw", "city"),
    [
        ("TP. Hồ Chí Minh", "Ho Chi Minh"),
        ("HCM", "Ho Chi Minh"),
        ("Hà Nội", "Ha Noi"),
        ("Đà Nẵng", "Da Nang"),
        ("Singapore", "Singapore"),
        (None, None),
    ],
)
def test_normalize_city(raw, city):
    assert normalize_city(raw) == city
