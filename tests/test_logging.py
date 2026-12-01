"""LOG_FORMAT=json: one JSON object per line, with the run and thread the line belongs to."""
import json
import logging

from copilot import log_format, observability


def record(msg="something happened", level=logging.INFO, exc_info=None):
    return logging.LogRecord("copilot.test", level, __file__, 1, msg, None, exc_info)


def test_json_line_has_level_logger_message_and_utc_time():
    line = json.loads(log_format.JsonFormatter().format(record()))
    assert (line["level"], line["logger"], line["message"]) == ("INFO", "copilot.test", "something happened")
    assert line["time"].endswith("+00:00")
    assert "run_id" not in line and "thread_id" not in line


def test_json_line_names_the_current_run_and_thread():
    run_token = observability.current_run.set("r-123")
    thread_token = observability.current_thread.set("t-456")
    try:
        line = json.loads(log_format.JsonFormatter().format(record()))
    finally:
        observability.current_run.reset(run_token)
        observability.current_thread.reset(thread_token)
    assert (line["run_id"], line["thread_id"]) == ("r-123", "t-456")


def test_exceptions_stay_on_one_line():
    try:
        raise ValueError("bad \"value\"\nsecond line")
    except ValueError:
        import sys
        text = log_format.JsonFormatter().format(record(level=logging.ERROR, exc_info=sys.exc_info()))
    assert "\n" not in text
    assert "ValueError" in json.loads(text)["exception"]


def test_configure_picks_the_format():
    root = logging.getLogger()
    saved = root.handlers[:]
    try:
        log_format.configure("json")
        assert isinstance(root.handlers[-1].formatter, log_format.JsonFormatter)
        log_format.configure("text")
        assert not isinstance(root.handlers[-1].formatter, log_format.JsonFormatter)
    finally:
        root.handlers[:] = saved
