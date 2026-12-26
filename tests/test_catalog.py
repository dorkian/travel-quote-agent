import psycopg
import pytest

from tqa import catalog


def test_price_list_has_28_offers_with_unique_ids(offers):
    ids = [o["offer_id"] for o in offers]
    assert len(ids) == 28
    assert len(set(ids)) == 28


@pytest.mark.integration
def test_loading_twice_does_not_duplicate_anything(db, offers):
    catalog.load_offers(offers)
    catalog.load_offers(offers)
    with psycopg.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM offers").fetchone()[0] == 28
        assert conn.execute("SELECT count(*) FROM suppliers").fetchone()[0] == 6


@pytest.mark.integration
def test_database_refuses_a_negative_price(db):
    with psycopg.connect(db) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE offers SET net_price_eur_pp = -1 WHERE offer_id = 'S1-001'")


@pytest.mark.integration
def test_a_quote_cannot_have_an_invented_status(db):
    with psycopg.connect(db) as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO quotes (email_id, status) VALUES ('x', 'maybe')")
