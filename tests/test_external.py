"""Tests for the real open-source catalog import (PiPedal LV2 JSON)."""

import json

import pytest

from audiofx_copilot.external import (SAMPLE_PATH, CatalogError, classify_axis,
                                      load_pipedal_catalog)


@pytest.fixture(scope="module")
def catalog():
    return load_pipedal_catalog(SAMPLE_PATH)


def test_real_pipedal_catalog_loads(catalog):
    assert len(catalog.entries) == 4
    assert catalog.source["license"] == "MIT"
    assert catalog.source["blob_sha"] == "995335ba952892055437aacd7bb44e5c76bb7106"
    assert catalog.summary()["with_controls"] == 4
    assert len({e.uri for e in catalog.entries}) == 4
    assert catalog.source["mode"] == "sample"


def test_real_catalog_covers_three_axes(catalog):
    summary = catalog.summary()["by_axis"]
    assert summary["timbre"] >= 1
    assert summary["dynamics"] >= 1
    assert summary["spatial"] >= 2
    names = {e.name for e in catalog.filter(axis="timbre")}
    assert "GxRat" in names
    assert any("Delay" in e.name for e in catalog.filter(axis="spatial"))
    assert any("Compressor" in e.name for e in catalog.filter(axis="dynamics"))


def test_real_control_ranges_are_preserved(catalog):
    entry = next(e for e in catalog.entries if e.name == "GxRat")
    drive = next(c for c in entry.controls if c.symbol == "DRIVE")
    assert (drive.minimum, drive.maximum, drive.default) == (0.0, 1.0, 0.5)
    level = next(c for c in entry.controls if c.symbol == "LEVEL")
    assert level.minimum == -20.0 and level.maximum == 12.0


def test_entries_are_metadata_only(catalog):
    payload = catalog.entries[0].to_dict()
    assert payload["renderable"] is False
    assert payload["binding_required"] is True


def test_classify_axis_type_first():
    assert classify_axis("Distortion", "anything") == "timbre"
    assert classify_axis("Delay", "anything") == "spatial"
    assert classify_axis("Compressor", "anything") == "dynamics"
    assert classify_axis("Analyser", "Tuner") is None


def test_invalid_catalog_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"not": "a list"}))
    with pytest.raises(CatalogError, match="JSON array"):
        load_pipedal_catalog(bad)


def test_control_default_must_be_in_range(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{
        "uri": "x", "name": "Broken", "controls": [
            {"name": "GAIN", "min_value": 0, "max_value": 1, "default_value": 9}
        ],
    }]))
    with pytest.raises(CatalogError, match="outside"):
        load_pipedal_catalog(bad)


def test_catalog_api_exposes_metadata_only():
    from fastapi.testclient import TestClient
    from audiofx_copilot.api import app

    client = TestClient(app)
    response = client.get("/api/catalog", params={"axis": "spatial"})
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total"] == 4
    assert body["filtered"] == 2
    assert body["source"]["license"] == "MIT"
    assert all(e["renderable"] is False for e in body["entries"])
