import psycopg
import pytest

from tqa import catalog, config, index


@pytest.fixture(scope="session")
def offers():
    return catalog.read_price_list()


@pytest.fixture(scope="session")
def db(offers):
    """Real Postgres from docker compose; skip (not fail) if it is not running."""
    try:
        psycopg.connect(config.DB_DSN, connect_timeout=2).close()
    except psycopg.OperationalError:
        pytest.skip("db not running: docker compose up -d db")
    catalog.init_schema()
    catalog.load_offers(offers)
    return config.DB_DSN


@pytest.fixture(scope="session")
def store(db, offers):
    """Separate collection so tests never touch the real index."""
    s = index.make_store("offers_test", reset=True)
    index.index_offers(offers, s)
    return s
