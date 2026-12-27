import os

DB_DSN = os.environ.get("TQA_DB_DSN", "postgresql://tqa:tqa@localhost:55440/tqa")
# LangChain's PGVector goes through SQLAlchemy, which wants the driver in the URL.
SQLALCHEMY_URL = DB_DSN.replace("postgresql://", "postgresql+psycopg://", 1)
EMBED_MODEL = os.environ.get("TQA_EMBED_MODEL", "nomic-embed-text")
COLLECTION = "offers"
# Local model (spec A3: data stays on the machine). Override with TQA_LLM_MODEL.
LLM_MODEL = os.environ.get("TQA_LLM_MODEL", "qwen2.5:7b")
# Agency margin added to supplier net prices. ASSUMED until the owner gives the real figure.
MARKUP_PERCENT = int(os.environ.get("TQA_MARKUP_PERCENT", "15"))
