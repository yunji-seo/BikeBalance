"""A missing pinned source must not silently create a replacement experiment."""
import importlib
import json
from pathlib import Path

import pytest
import requests


def test_missing_pinned_zip_cannot_fall_back_to_unpinned_csv(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "analysis"))
    fetch = importlib.import_module("final_fetch")
    monkeypatch.setattr(fetch, "HERE", tmp_path)
    monkeypatch.setattr(fetch, "RAW", tmp_path / "raw")
    url = "https://example.test/202610-bluebikes-tripdata.zip"
    manifest = tmp_path / "final_inputs.json"
    pinned = json.dumps({"202610-bluebikes-tripdata.zip": {"url": url, "sha256": "frozen"}})
    manifest.write_text(pinned)
    calls = []

    class Response:
        headers = {}
        def __init__(self, address):
            self.status_code = 404 if address == url else 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def close(self): pass
        def raise_for_status(self):
            if self.status_code == 404:
                raise requests.HTTPError("pinned source unavailable")
        def iter_content(self, size): yield b"replacement source"

    def get(address, **kwargs):
        calls.append(address)
        return Response(address)

    monkeypatch.setattr(fetch.requests, "get", get)
    with pytest.raises(requests.HTTPError, match="pinned source unavailable"):
        fetch.main()
    assert calls == [url]
    assert manifest.read_text() == pinned
    assert not list((tmp_path / "raw").iterdir())
