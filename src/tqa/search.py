from dataclasses import dataclass

from langchain_postgres import PGVector


@dataclass(frozen=True)
class Hit:
    offer_id: str
    destination: str
    distance: float  # cosine distance: LOWER = closer


def search_offers(
    store: PGVector, query: str, *, destination: str | None = None, k: int = 4
) -> list[Hit]:
    """Top-k offers for a free-text query, optionally restricted to one destination.

    Similarity search always returns the nearest rows, even wrong ones, so the destination is a
    hard filter. Best (smallest distance) first.
    """
    filter = {"destination": destination} if destination else None
    results = store.similarity_search_with_score(query, k=k, filter=filter)
    return [
        Hit(
            offer_id=doc.metadata["offer_id"],
            destination=doc.metadata["destination"],
            distance=score,
        )
        for doc, score in results
    ]
