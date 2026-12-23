"""Retention (review T17.B3): invoices hold personal data, so attachments, conversations (threads + their
checkpoints), runs with their spans and cached answers older than RETENTION_DAYS are deleted at start-up and daily."""
import asyncio
import os
import sqlite3
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

import server
from copilot import answer_cache, attachments, config, observability, retention, threads


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "APP_DB", tmp_path / "app.sqlite")
    monkeypatch.setattr(config, "CHECKPOINT_DB", tmp_path / "checkpoints.sqlite")
    monkeypatch.setattr(config, "ATTACHMENTS_DIR", tmp_path / "attachments")
    return tmp_path


def days_ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="milliseconds")


def sql(statement: str, *args):
    conn = sqlite3.connect(config.APP_DB)
    try:
        rows = conn.execute(statement, args).fetchall()
        conn.commit()
        return rows
    finally:
        conn.close()


def checkpoint_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}


async def add_checkpoint(saver, thread_id: str):
    await saver.aput(checkpoint_config(thread_id), empty_checkpoint(), {}, {})


async def thread_with_run(saver, created_days_ago: int, run_days_ago: int | None) -> str:
    thread_id = await threads.create("token")
    sql("UPDATE threads SET created_at = ? WHERE thread_id = ?", days_ago(created_days_ago), thread_id)
    await add_checkpoint(saver, thread_id)
    if run_days_ago is not None:
        run_id = await observability.start_run(thread_id, "message", "p1")
        sql("UPDATE runs SET started_at = ?, status = 'ok', final_json = '{\"answer\": \"Ivan Petrov owes 120 EUR\"}' "
            "WHERE run_id = ?", days_ago(run_days_ago), run_id)
        sql("INSERT INTO spans (run_id, node, started_at, ms, status) VALUES (?, 'route', ?, 5, 'ok')",
            run_id, days_ago(run_days_ago))
    return thread_id


def attachment(age_days: int) -> str:
    attachment_id = attachments.save(b"<Invoice>Ivan Petrov</Invoice>")
    path = config.ATTACHMENTS_DIR / f"{attachment_id}.xml"
    old = time.time() - age_days * 86400
    os.utime(path, (old, old))
    return attachment_id


async def cache_entry(name: str, age_days: int):
    await answer_cache.put(answer_cache.key("s", name, {}, name, 10), {"answer": name}, "raw", name)
    sql("UPDATE llm_cache SET created_at = ? WHERE name = ?", days_ago(age_days), name)


def test_old_data_is_deleted_and_recent_data_kept(storage):
    async def scenario():
        async with AsyncSqliteSaver.from_conn_string(str(config.CHECKPOINT_DB)) as saver:
            old_thread = await thread_with_run(saver, created_days_ago=45, run_days_ago=40)
            new_thread = await thread_with_run(saver, created_days_ago=3, run_days_ago=2)
            old_file, new_file = attachment(31), attachment(1)
            await cache_entry("old", 40)
            await cache_entry("new", 1)
            removed = await retention.purge(30, saver)
            kept = {
                "old checkpoint": await saver.aget_tuple(checkpoint_config(old_thread)) is not None,
                "new checkpoint": await saver.aget_tuple(checkpoint_config(new_thread)) is not None,
            }
            return old_thread, new_thread, old_file, new_file, removed, kept

    old_thread, new_thread, old_file, new_file, removed, kept = asyncio.run(scenario())
    assert removed == {"threads": 1, "runs": 1, "spans": 1, "cached_answers": 1, "attachments": 1}
    assert kept == {"old checkpoint": False, "new checkpoint": True}
    assert [r[0] for r in sql("SELECT thread_id FROM threads")] == [new_thread]
    assert [r[0] for r in sql("SELECT thread_id FROM runs")] == [new_thread]
    assert len(sql("SELECT * FROM spans")) == 1
    assert [r[0] for r in sql("SELECT name FROM llm_cache")] == ["new"]
    assert attachments.load(old_file) is None and attachments.load(new_file) is not None


def test_a_conversation_used_recently_is_kept_although_it_started_long_ago(storage):
    async def scenario():
        async with AsyncSqliteSaver.from_conn_string(str(config.CHECKPOINT_DB)) as saver:
            thread_id = await thread_with_run(saver, created_days_ago=60, run_days_ago=5)
            removed = await retention.purge(30, saver)
            return thread_id, removed, await saver.aget_tuple(checkpoint_config(thread_id)) is not None

    thread_id, removed, has_checkpoint = asyncio.run(scenario())
    assert removed["threads"] == 0 and has_checkpoint
    assert [r[0] for r in sql("SELECT thread_id FROM threads")] == [thread_id]


def test_an_old_conversation_without_runs_is_deleted(storage):
    async def scenario():
        async with AsyncSqliteSaver.from_conn_string(str(config.CHECKPOINT_DB)) as saver:
            thread_id = await thread_with_run(saver, created_days_ago=31, run_days_ago=None)
            removed = await retention.purge(30, saver)
            return removed, await saver.aget_tuple(checkpoint_config(thread_id)) is not None

    removed, has_checkpoint = asyncio.run(scenario())
    assert removed["threads"] == 1 and not has_checkpoint


def test_zero_days_keeps_everything(storage):
    async def scenario():
        async with AsyncSqliteSaver.from_conn_string(str(config.CHECKPOINT_DB)) as saver:
            await thread_with_run(saver, created_days_ago=400, run_days_ago=400)
            attachment(400)
            return await retention.purge(0, saver)

    assert asyncio.run(scenario()) == {}
    assert len(sql("SELECT * FROM threads")) == 1 and len(list(config.ATTACHMENTS_DIR.iterdir())) == 1


def test_an_empty_store_is_fine(storage):
    async def scenario():
        async with AsyncSqliteSaver.from_conn_string(str(config.CHECKPOINT_DB)) as saver:
            return await retention.purge(30, saver)

    assert asyncio.run(scenario()) == {"threads": 0, "runs": 0, "spans": 0, "cached_answers": 0, "attachments": 0}


def test_the_app_deletes_old_data_at_start_up(storage, monkeypatch):
    monkeypatch.setattr(config, "RETENTION_DAYS", 30)
    old_file, new_file = attachment(45), attachment(1)
    with TestClient(server.app):
        deadline = time.monotonic() + 5
        while attachments.load(old_file) is not None and time.monotonic() < deadline:
            time.sleep(0.05)
    assert attachments.load(old_file) is None and attachments.load(new_file) is not None
