"""Retention (review T17.B3): invoices and the conversations about them hold personal data (names, addresses, tax
ids), so nothing is kept longer than RETENTION_DAYS (default 30; 0 = keep everything).

Deleted when older than the cut-off:
- conversations: a thread whose last activity (its newest run, else its creation) is older, with all its LangGraph
  checkpoints and its row in `threads`;
- runs and their spans (they hold the final answer and the documents used); /api/metrics then counts the kept period;
- cached model answers;
- uploaded invoices (by file time).
Tickets are not touched: an approved requirement is the team's record and lives in the ticket system.

`purge()` runs at start-up and then once a day (server.py lifespan).
"""
import asyncio
import logging
from datetime import UTC, datetime, timedelta

from copilot import answer_cache, config, observability, threads

log = logging.getLogger("copilot")

DAY_SECONDS = 24 * 60 * 60


async def purge(days: int, checkpointer, now: datetime | None = None) -> dict[str, int]:
    """Delete what is older than `days`; returns what was removed per kind ({} when retention is off)."""
    if days <= 0:
        return {}
    cutoff_time = (now or datetime.now(UTC)) - timedelta(days=days)
    cutoff = cutoff_time.isoformat(timespec="milliseconds")
    removed = {"threads": 0, "runs": 0, "spans": 0, "cached_answers": 0, "attachments": 0}

    db = await observability._db()                       # creates runs/spans if missing
    try:
        await db.executescript(threads.SCHEMA + answer_cache.SCHEMA)
        async with db.execute(
            "SELECT t.thread_id FROM threads t WHERE MAX(t.created_at, "
            "COALESCE((SELECT MAX(r.started_at) FROM runs r WHERE r.thread_id = t.thread_id), '')) < ?",
            (cutoff,),
        ) as cur:
            old_threads = [row[0] for row in await cur.fetchall()]
        for thread_id in old_threads:
            await checkpointer.adelete_thread(thread_id)
            await db.execute("DELETE FROM threads WHERE thread_id = ?", (thread_id,))
        removed["threads"] = len(old_threads)

        old_runs = "SELECT run_id FROM runs WHERE started_at < ?"
        removed["spans"] = (await db.execute(f"DELETE FROM spans WHERE run_id IN ({old_runs})", (cutoff,))).rowcount
        removed["runs"] = (await db.execute("DELETE FROM runs WHERE started_at < ?", (cutoff,))).rowcount
        removed["cached_answers"] = (
            await db.execute("DELETE FROM llm_cache WHERE created_at < ?", (cutoff,))).rowcount
        await db.commit()
    finally:
        await db.close()

    removed["attachments"] = await asyncio.to_thread(_purge_attachments, cutoff_time.timestamp())
    if any(removed.values()):
        log.info("retention (%d days): removed %s", days, removed)
    return removed


def _purge_attachments(cutoff_timestamp: float) -> int:
    count = 0
    if not config.ATTACHMENTS_DIR.is_dir():
        return 0
    for path in config.ATTACHMENTS_DIR.glob("*.xml"):
        try:
            if path.stat().st_mtime < cutoff_timestamp:
                path.unlink()
                count += 1
        except FileNotFoundError:                        # removed meanwhile
            pass
    return count


async def run_daily(checkpointer):
    """At start-up, then every 24 hours, until cancelled. A failure is logged and tried again the next day."""
    while True:
        try:
            await purge(config.RETENTION_DAYS, checkpointer)
        except Exception:
            log.exception("retention: the clean-up failed")
        await asyncio.sleep(DAY_SECONDS)
