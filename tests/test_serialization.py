"""Tests for CDIF serialization helpers."""

from __future__ import annotations

from dartfx.cdif import CDIF_CORE_PROFILE_URI, resolve_serialization_flavor


def test_resolve_serialization_flavor() -> None:
    assert resolve_serialization_flavor("json-ld") == ("json-ld", "jsonld")
    assert resolve_serialization_flavor("ttl") == ("turtle", "ttl")
    assert "cdif" in CDIF_CORE_PROFILE_URI
