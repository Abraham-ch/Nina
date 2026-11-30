"""Limited coverage (free hosting): outside Peru, Chile and Chilecito the server refuses instead of showing a zero."""

import pytest
from shapely.geometry import box, mapping

from nina import coverage


@pytest.fixture()
def limited(monkeypatch):
    monkeypatch.setenv("NINA_LIMITED_COVERAGE", "true")


def test_only_the_covered_places_are_served(limited):
    assert coverage.covers("Peru", None) and coverage.covers("Chile", None)
    assert coverage.covers("world", mapping(coverage.CHILECITO))
    assert coverage.covers("world", mapping(box(-75, -12, -74, -11)))  # inside Peru
    assert not coverage.covers("world", None)
    assert not coverage.covers("Argentina", None)
    assert not coverage.covers("world", mapping(box(-60, -10, -59, -9)))  # Brazil
    assert not coverage.covers("world", mapping(box(-72, -12, -66, -10)))  # Peru and neighbours
    assert not coverage.covers("world", mapping(box(-120, -30, -119, -29)))  # open ocean


def test_without_the_setting_nothing_is_restricted(monkeypatch):
    monkeypatch.delenv("NINA_LIMITED_COVERAGE", raising=False)
    assert coverage.covers("world", None)


def test_api_explains_the_limit_for_both_products(client, limited):
    c, _ = client
    for geometry, scope in [(None, "world"), (mapping(box(-60, -10, -59, -9)), "custom")]:
        response = c.post("/api/analyses", json={"scope": scope, "geometry": geometry})
        assert response.status_code == 422
        assert "hosting costs" in response.text
    assert c.post("/api/analyses", json={"scope": "PER"}).status_code == 200


def test_first_account_is_not_admin_on_a_host_that_erases_its_database(client, limited):
    c, _ = client
    account = {"email": "first@example.com", "password": "a-long-test-password"}
    assert c.post("/api/auth/register", json={**account, "role": "admin"}).status_code == 403
    created = c.post("/api/auth/register", json=account)
    assert created.status_code in (200, 201)
    assert created.json()["role"] == "analista"
