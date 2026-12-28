"""Settings from environment variables (see .env.example), read at import time."""
import os
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
CORPUS_DIR = BASE_DIR / "corpus"
RULES_DIR = BASE_DIR / "rules"
SAMPLES_DIR = BASE_DIR / "samples" / "invoices"

# --- LLM (any OpenAI-compatible server; developed with LM Studio) ---
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:1235/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY") or "lm-studio"   # LM Studio ignores it; a gateway checks it
LLM_MODEL = os.environ.get("LLM_MODEL", "gemma-4-26b-a4b-it")
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "120"))
LLM_REASONING_EFFORT = os.environ.get("LLM_REASONING_EFFORT", "none")

# --- Knowledge base ---
EMBEDDER = os.environ.get("EMBEDDER", "onnx")              # onnx | fake
EMBED_MODEL = os.environ.get("EMBED_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
EMBED_CACHE_DIR = Path(os.environ.get("EMBED_CACHE_DIR", BASE_DIR / "data" / "fastembed"))
CHROMA_PATH = Path(os.environ.get("CHROMA_PATH", BASE_DIR / "data" / "chroma"))
HYBRID_SEARCH = os.environ.get("HYBRID_SEARCH", "1") == "1"  # vector + BM25 (see evals/results/retrieval.md)
# The assistant's search keeps RETRIEVAL_K passages in the hybrid order. Optional: RERANKER (a fastembed cross-encoder,
# e.g. BAAI/bge-reranker-v2-m3-int8) re-orders the hybrid top RERANK_CANDIDATES first. Off by default: it scored
# better on the retrieval benchmark but lost two end-to-end eval cases (README, "Reranker: measured, not adopted").
RERANKER = os.environ.get("RERANKER", "none")
RERANK_CANDIDATES = int(os.environ.get("RERANK_CANDIDATES", "12"))
RETRIEVAL_K = int(os.environ.get("RETRIEVAL_K", "6"))
# Compare: how many countries' model calls run at once (LM Studio serves parallel requests in its "parallel" slots).
COMPARE_CONCURRENCY = int(os.environ.get("COMPARE_CONCURRENCY", "1"))
# Cache of grounded answers and compare columns, keyed by everything the model sees (copilot/answer_cache.py).
ANSWER_CACHE = os.environ.get("ANSWER_CACHE", "1") == "1"
ANSWER_CACHE_MAX = int(os.environ.get("ANSWER_CACHE_MAX", "500"))

# --- Storage ---
APP_DB = Path(os.environ.get("APP_DB", BASE_DIR / "data" / "app.sqlite"))
CHECKPOINT_DB = Path(os.environ.get("CHECKPOINT_DB", BASE_DIR / "data" / "checkpoints.sqlite"))  # LangGraph threads
ATTACHMENTS_DIR = Path(os.environ.get("ATTACHMENTS_DIR", BASE_DIR / "data" / "attachments"))
HISTORY_TURNS = int(os.environ.get("HISTORY_TURNS", "6"))  # earlier messages the router sees
# Attachments, conversations, runs and cached answers older than this are deleted at start-up and daily
# (copilot/retention.py). 0 = keep everything.
RETENTION_DAYS = int(os.environ.get("RETENTION_DAYS", "30"))
# Team access key (review T17.B2). Empty (the local demo) = open. Set: /api/metrics and /api/tickets need the
# X-API-Key header, and a run is shown only to the browser whose conversation it is or to a caller with the key.
API_KEY = os.environ.get("API_KEY", "")

# --- Tickets: approved requirement drafts become ServiceNow records ---
SN_BACKEND = os.environ.get("SN_BACKEND", "fake")            # fake (SQLite in APP_DB) | rest (ServiceNow Table API)
SN_INSTANCE_URL = os.environ.get("SN_INSTANCE_URL", "")      # https://<instance>.service-now.com
SN_USER = os.environ.get("SN_USER", "")
SN_PASSWORD = os.environ.get("SN_PASSWORD", "")
SN_TABLE = os.environ.get("SN_TABLE", "u_localization_requirement")
SN_TIMEOUT_SECONDS = float(os.environ.get("SN_TIMEOUT_SECONDS", "15"))

# --- Approval gate (docs/DECISIONS.md): a typed approval counts only if a calibrated check says it clearly is one ---
DECISION_GATE = os.environ.get("DECISION_GATE", "1") == "1"
CALIBRATION_DIR = BASE_DIR / os.environ.get("CALIBRATION_DIR", "evals/decisions/calibration")
DECISION_TIMEOUT_SECONDS = float(os.environ.get("DECISION_TIMEOUT_SECONDS", "30"))

# --- Corpus ---
# 1 = also load corpus/test-only (a poisoned document for injection evals). Never in the demo.
CORPUS_INCLUDE_TEST = os.environ.get("CORPUS_INCLUDE_TEST", "0") == "1"

# --- Validation ---
MAX_UPLOAD_KB = int(os.environ.get("MAX_UPLOAD_KB", "512"))
# Batch validation (copilot/batch.py): invoices per batch (zip entries count) and the size of one request.
MAX_BATCH_FILES = int(os.environ.get("MAX_BATCH_FILES", "200"))
MAX_BATCH_MB = float(os.environ.get("MAX_BATCH_MB", "20"))

# "Today" for questions without a date. Empty = the real date.
FROZEN_TODAY = os.environ.get("FROZEN_TODAY", "")
# The team's time zone: "today" is the date there, not on the server (a Docker image runs in UTC).
BUSINESS_TZ = os.environ.get("BUSINESS_TZ", "Europe/Sofia")

# "text" (default) or "json": one JSON object per line with run_id and thread_id (copilot/log_format.py).
LOG_FORMAT = os.environ.get("LOG_FORMAT", "text")
# An OTLP/gRPC collector, e.g. http://localhost:4317: finished runs are also sent there as traces, without any text
# (copilot/telemetry.py). Empty = off.
OTEL_ENDPOINT = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")


def today(now: datetime | None = None) -> date:
    """The business date: FROZEN_TODAY when set, else the date in BUSINESS_TZ. The only clock in the package."""
    if FROZEN_TODAY:
        return date.fromisoformat(FROZEN_TODAY)
    return (now or datetime.now(UTC)).astimezone(ZoneInfo(BUSINESS_TZ)).date()
