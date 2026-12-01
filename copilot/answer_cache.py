"""A cache of model outputs for the grounded answer and the compare columns (T17.E2).

The key is a SHA-256 of everything the model sees: model id, reasoning setting, system prompt, user prompt (which
holds the passages with their text, document id and version), the JSON schema, its name and the token limit. A new
document version in force changes the passages, so it changes the key; so does a prompt change or another model.
Nothing has to be invalidated by hand. Only the model's JSON is stored: the code checks on it (citations, conflicts)
run on every turn. The newest ANSWER_CACHE_MAX entries are kept, in the app database.
"""
import hashlib
import json
from datetime import UTC, datetime

import aiosqlite

from copilot import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_cache (
    key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    data_json TEXT NOT NULL,
    raw TEXT NOT NULL,
    created_at TEXT NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0
);
"""


def key(system: str, user: str, schema: dict, name: str, max_tokens: int) -> str:
    material = [config.LLM_MODEL, config.LLM_REASONING_EFFORT, system, user, schema, name, max_tokens]
    return hashlib.sha256(json.dumps(material, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


async def _db() -> aiosqlite.Connection:
    config.APP_DB.parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(config.APP_DB)
    await db.executescript(SCHEMA)
    return db


async def get(cache_key: str) -> dict | None:
    db = await _db()
    try:
        async with db.execute("SELECT data_json, raw FROM llm_cache WHERE key = ?", (cache_key,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        await db.execute("UPDATE llm_cache SET hits = hits + 1 WHERE key = ?", (cache_key,))
        await db.commit()
        return {"data": json.loads(row[0]), "raw": row[1]}
    finally:
        await db.close()


async def put(cache_key: str, data: dict, raw: str, name: str = "") -> None:
    db = await _db()
    try:
        # created_at with microseconds plus rowid order: entries written in the same millisecond stay ordered
        await db.execute("INSERT OR REPLACE INTO llm_cache (key, name, data_json, raw, created_at) "
                         "VALUES (?, ?, ?, ?, ?)",
                         (cache_key, name, json.dumps(data, ensure_ascii=False), raw,
                          datetime.now(UTC).isoformat(timespec="microseconds")))
        await db.execute("DELETE FROM llm_cache WHERE key NOT IN "
                         "(SELECT key FROM llm_cache ORDER BY created_at DESC, rowid DESC LIMIT ?)",
                         (max(1, config.ANSWER_CACHE_MAX),))
        await db.commit()
    finally:
        await db.close()
