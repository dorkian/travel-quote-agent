"""Similarity query against real pgvector. Needs docker compose db + ollama embeddings."""

import pytest

from tqa.search import search_offers

pytestmark = pytest.mark.integration


def test_destination_filter_returns_only_that_destination(store):
    hits = search_offers(store, "family beach holiday with a pool", destination="Costa del Sol")
    assert hits
    assert {h.destination for h in hits} == {"Costa del Sol"}


def test_k_limits_the_number_of_results(store):
    assert len(search_offers(store, "hotel", k=2)) == 2


def test_best_match_comes_first(store):
    hits = search_offers(store, "hotel", k=5)
    distances = [h.distance for h in hits]
    assert distances == sorted(distances)


def test_unknown_destination_gives_empty_list_not_an_error(store):
    assert search_offers(store, "hotel", destination="Atlantis") == []


def test_meaning_beats_keywords_northern_lights(store):
    hits = search_offers(store, "see the aurora borealis in winter", k=3)
    assert "S5-002" in {h.offer_id for h in hits}


def test_meaning_beats_keywords_group_of_ten_in_a_house(store):
    hits = search_offers(store, "a big house for 10 friends near the sea", k=3)
    assert "S2-003" in {h.offer_id for h in hits}
