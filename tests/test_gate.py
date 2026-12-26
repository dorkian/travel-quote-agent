"""The release gate. It decides whether a change may ship."""

from tqa.gate import gate

BASE = {"a", "b", "c"}


def test_same_passes_as_before_may_ship():
    assert gate({"a", "b", "c"}, BASE, must_pass={"a"}) == []


def test_more_passes_may_ship():
    assert gate({"a", "b", "c", "d"}, BASE, must_pass={"a"}) == []


def test_a_case_that_used_to_pass_blocks_even_if_the_count_is_the_same():
    reasons = gate({"a", "b", "d"}, BASE, must_pass={"a"})
    assert len(reasons) == 1 and "c" in reasons[0]


def test_a_safety_case_blocks_even_if_it_never_passed():
    reasons = gate({"a", "b", "c"}, BASE, must_pass={"injection"})
    assert len(reasons) == 1 and "injection" in reasons[0]


def test_every_reason_is_listed():
    assert len(gate(set(), BASE, must_pass={"a"})) == 4
