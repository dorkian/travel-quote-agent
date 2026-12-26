"""Vector side: turn offers into chunks and store them in pgvector."""

from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings
from langchain_postgres import PGVector

from tqa.config import COLLECTION, EMBED_MODEL, SQLALCHEMY_URL


def offer_to_document(offer: dict) -> Document:
    """One price-list row -> one chunk (text to embed + metadata to filter on).

    build the chunk. Rules to decide and test:
      - what goes into page_content (the words a customer's email could match)
      - what does NOT (think: what happens to the index when a price changes?)
      - metadata: the fields we will filter on or need to join back to the offers table
    """
    notes = offer.get("notes", "")
    suffix = f" ({notes})" if notes else ""
    text = f"{offer['name']} in {offer['destination']}. {offer['description']}.{suffix}"
    return Document(
        page_content=text,
        metadata={
            "name": offer["name"],
            "destination": offer["destination"],
            "description": offer["description"],
            "notes": offer["notes"],
            "offer_id": offer["offer_id"],
            "country": offer["country"],
            "kind": offer["kind"],
        },
    )


def make_store(collection: str = COLLECTION, *, reset: bool = False) -> PGVector:
    return PGVector(
        embeddings=OllamaEmbeddings(model=EMBED_MODEL),
        collection_name=collection,
        connection=SQLALCHEMY_URL,
        use_jsonb=True,
        pre_delete_collection=reset,
    )


def index_offers(offers: list[dict], store: PGVector) -> int:
    docs = [offer_to_document(o) for o in offers]
    # explicit ids make re-indexing an upsert, not a duplicate; the row id is global in the
    # table, so it carries the collection name (two collections may index the same offer)
    store.add_documents(
        docs, ids=[f"{store.collection_name}:{d.metadata['offer_id']}" for d in docs]
    )
    return len(docs)
