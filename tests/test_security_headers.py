"""Security headers on the page (review T17.B6): a Content-Security-Policy that allows only the page's own inline
script and style (by SHA-256), requests to this server only, no framing; defence in depth behind the textContent-only
rendering."""
import base64
import hashlib
import re

import pytest
from fastapi.testclient import TestClient

import server
from copilot import config


@pytest.fixture(scope="module")
def index_page():
    with TestClient(server.app) as client:
        response = client.get("/")
    return response


def sha256_source(text: str) -> str:
    """As the browser hashes an inline block: after the HTML parser turned CRLF into LF."""
    text = text.replace("\r\n", "\n")
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


def directives(index_page) -> dict[str, list[str]]:
    policy = index_page.headers["content-security-policy"]
    return {d.split()[0]: d.split()[1:] for d in (part.strip() for part in policy.split(";")) if d}


def test_the_policy_allows_only_the_pages_own_script_and_style(index_page):
    html = (config.BASE_DIR / "index.html").read_bytes().decode("utf-8")
    [script] = re.findall(r"<script>(.*?)</script>", html, re.S)
    [style] = re.findall(r"<style>(.*?)</style>", html, re.S)
    policy = directives(index_page)
    assert policy["default-src"] == ["'none'"]
    assert policy["script-src"] == [sha256_source(script)]
    assert policy["style-src"] == [sha256_source(style)]
    assert policy["connect-src"] == ["'self'"]
    assert policy["frame-ancestors"] == ["'none'"] and policy["base-uri"] == ["'none'"]
    assert policy["form-action"] == ["'none'"] and policy["object-src"] == ["'none'"]
    assert "'unsafe-inline'" not in index_page.headers["content-security-policy"]


def test_other_security_headers(index_page):
    assert index_page.headers["x-content-type-options"] == "nosniff"
    assert index_page.headers["referrer-policy"] == "no-referrer"


def test_the_page_has_nothing_inline_the_policy_would_block():
    html = (config.BASE_DIR / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"\sstyle=\"", html), "inline style attribute: use a class"
    assert not re.search(r"\son[a-z]+=\"", html), "inline event handler: use addEventListener"
    assert len(re.findall(r"<script\b", html)) == 1 and len(re.findall(r"<style\b", html)) == 1
