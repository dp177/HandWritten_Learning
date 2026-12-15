"""The hosted entry point must serve the same paths as the local service.

The host rewrites every request to one function and carries the original path in
a query parameter; if that lift-back breaks, every page 404s while the function
itself looks healthy, so it is worth a test of its own.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ENTRY = Path(__file__).resolve().parents[1] / "api" / "index.py"


@pytest.fixture()
def hosted(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTES_VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("NOTES_RUNS_DIR", str(tmp_path / "runs"))
    spec = importlib.util.spec_from_file_location("hosted_entry", ENTRY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return TestClient(module.app)


def test_health_through_the_rewrite(hosted):
    response = hosted.get("/api/index?__path=/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_demo_redirects_through_the_rewrite(hosted):
    response = hosted.get("/api/index?__path=/demo", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/review/")


def test_unrouted_path_still_404s(hosted):
    response = hosted.get("/api/index?__path=/nope")
    assert response.status_code == 404


def test_the_front_door_opens_the_upload_page(hosted):
    """The bare domain is the link the README gives, and it used to answer 404."""
    response = hosted.get("/api/index?__path=/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/upload"
