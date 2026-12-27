"""Relational side: schema + loading the price list. Idempotent: run it twice, same result."""

import csv
from pathlib import Path

import psycopg
import psycopg.rows

from tqa.config import DB_DSN

SCHEMA = Path(__file__).with_name("schema.sql")
PRICE_LIST = Path(__file__).parents[2] / "data" / "price_list.csv"


def read_price_list(path: Path = PRICE_LIST) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def init_schema(dsn: str = DB_DSN) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(SCHEMA.read_text())


def load_offers(offers: list[dict], dsn: str = DB_DSN) -> int:
    with psycopg.connect(dsn) as conn:
        for o in offers:
            supplier_id = conn.execute(
                "INSERT INTO suppliers (name) VALUES (%s) "
                "ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
                (o["supplier"],),
            ).fetchone()[0]
            conn.execute(
                """INSERT INTO offers (offer_id, supplier_id, destination, country, kind, name,
                       description, season, valid_months, min_nights, net_price_eur_pp,
                       price_unit, availability_source, notes)
                   VALUES (%(offer_id)s, %(sid)s, %(destination)s, %(country)s, %(kind)s,
                       %(name)s, %(description)s, %(season)s, %(valid_months)s,
                       %(min_nights)s, %(net_price_eur_pp)s, %(price_unit)s,
                       %(availability_source)s, %(notes)s)
                   ON CONFLICT (offer_id) DO UPDATE SET
                       supplier_id = EXCLUDED.supplier_id, destination = EXCLUDED.destination,
                       country = EXCLUDED.country, kind = EXCLUDED.kind, name = EXCLUDED.name,
                       description = EXCLUDED.description, season = EXCLUDED.season,
                       valid_months = EXCLUDED.valid_months, min_nights = EXCLUDED.min_nights,
                       net_price_eur_pp = EXCLUDED.net_price_eur_pp,
                       price_unit = EXCLUDED.price_unit,
                       availability_source = EXCLUDED.availability_source,
                       notes = EXCLUDED.notes""",
                {**o, "sid": supplier_id},
            )
    return len(offers)


def get_offers(offer_ids: list[str], dsn: str = DB_DSN) -> dict[str, dict]:
    """Current rows for these offers, by offer_id. Read at draft time: prices live here only."""
    with psycopg.connect(dsn, row_factory=psycopg.rows.dict_row) as conn:
        rows = conn.execute(
            "SELECT o.offer_id, o.name, o.destination, o.kind, s.name AS supplier, o.min_nights, "
            "o.net_price_eur_pp, o.price_unit, o.availability_source, o.valid_months "
            "FROM offers o JOIN suppliers s ON s.id = o.supplier_id WHERE o.offer_id = ANY(%s)",
            (offer_ids,),
        ).fetchall()
    return {r["offer_id"]: r for r in rows}
