"""One price-list row -> one chunk. No database needed."""

import pytest

from tqa.index import offer_to_document


@pytest.fixture
def playa_high(offers):
    return next(o for o in offers if o["offer_id"] == "S1-003")


def test_chunk_text_carries_the_words_a_customer_would_use(playa_high):
    text = offer_to_document(playa_high).page_content
    assert "Costa del Sol" in text
    assert "Hotel Playa Blanca 4*" in text
    assert "Beachfront" in text


def test_chunk_text_keeps_the_notes_because_they_change_the_answer(playa_high):
    assert "child rates on request" in offer_to_document(playa_high).page_content


def test_price_is_not_embedded_so_a_price_change_needs_no_reindex(playa_high):
    text = offer_to_document(playa_high).page_content
    assert playa_high["net_price_eur_pp"] not in text.split()
    assert "net_price" not in text


def test_metadata_lets_us_filter_and_join_back_to_the_offers_table(playa_high):
    meta = offer_to_document(playa_high).metadata
    assert meta["offer_id"] == "S1-003"
    assert meta["destination"] == "Costa del Sol"
    assert meta["country"] == "ES"
    assert meta["kind"] == "hotel_stay"


def test_every_offer_in_the_price_list_becomes_a_chunk(offers):
    docs = [offer_to_document(o) for o in offers]
    assert len({d.metadata["offer_id"] for d in docs}) == 28
    assert all(d.page_content.strip() for d in docs)
