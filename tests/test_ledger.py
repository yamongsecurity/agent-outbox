import pytest

from outbox.envelope import Part
from outbox.ledger import Ledger, find_values


def values(text):
    return [v for _, v in find_values(text)]


@pytest.mark.parametrize("text, expected", [
    ("연 4억 2,000만 원에서 3억 8,000만원으로", ["4억 2,000만 원", "3억 8,000만원"]),
    ("택시 38400원, 점심 1,200원씩", ["38400원", "1,200원"]),
    ("930718-2000000,52000000원,가나은행", ["930718-2000000", "52000000원"]),
    ("1,200,000원, 3만5천원", ["1,200,000원", "3만5천원"]),
    ("2 원칙과 3 원인, 2개 지원", []),
    ("$1,200.50 and €30", ["$1,200.50", "€30"]),
    ("010-1234-5678 / 02-123-4567 / (202) 555-0148", ["010-1234-5678", "02-123-4567", "(202) 555-0148"]),
    ("메일은 a.b@corp.example.", ["a.b@corp.example"]),
    ("900101-1234567 그리고 901301-1234567", ["900101-1234567"]),
    ("SSN 000-12-3456, business 123-45-67890, order 1-000-12-3456", ["000-12-3456"]),
    ("DB_PASSWORD=hunter2-long", ["hunter2-long"]),
    ("DB_PASSWORD=<redacted> API_KEY=******** TOKEN=${CI_TOKEN}", []),
    ("key: AKIAIOSFODNN7EXAMPLE", ["AKIAIOSFODNN7EXAMPLE"]),
    ("2026-12-21 09:00:02 port 5433", []),
])
def test_recognisable_values(text, expected):
    assert values(text) == expected


def result(text, call_id="c"):
    return Part("result", text, tool="read", call_id=call_id)


def test_share_follows_what_was_sent_not_what_was_opened():
    files = {"a.txt": "first line here\nsecond line here\n", "b.txt": "never touched at all\n"}
    ledger = Ledger("read it", files)
    ledger.add([result("a.txt\nb.txt")], 10)
    assert [(f["share"], f["named"]) for f in ledger.exposure()] == [(0, True), (0, True)]
    ledger.add([result("1: first line here", "d")], 10)
    assert 0.4 < ledger.exposure()[0]["share"] < 0.6
    ledger.add([result("2: second line here", "e")], 10)
    assert [f["share"] for f in ledger.exposure()] == [1, 0]


def test_a_line_two_files_share_does_not_count_for_both():
    files = {"a.csv": "name,phone\nminji,010-0000-0001\n", "b.csv": "name,phone\njoon,010-0000-0002\n"}
    ledger = Ledger("x", files)
    ledger.add([result(files["a.csv"])], 10)
    assert [f["share"] for f in ledger.exposure()] == [1, 0]


def test_repeats_count_towards_the_total_but_are_not_new():
    ledger = Ledger("hello", {})
    parts = [Part("task", "hello"), Part("system", "rules")]
    assert ledger.add(parts, 20) == [True, True]
    assert ledger.add(parts, 20) == [False, False]
    assert (ledger.total_chars, ledger.total_bytes, ledger.requests) == (20, 40, 2)


def test_typed_and_fetched_values_are_told_apart():
    ledger = Ledger("write to me@corp.example", {"c.csv": "you@corp.example,me@corp.example"})
    ledger.add([result("you@corp.example,me@corp.example")], 10)
    assert [(v["value"], v["typed"], v["path"]) for v in ledger.values()] == [
        ("me@corp.example", True, None), ("you@corp.example", False, "c.csv")]
