"""Tests for DispatchPro. Run with: pytest -q"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DISPATCHPRO_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import app as dispatchpro  # noqa: E402


def make_client():
    dispatchpro.app.config["TESTING"] = True
    return dispatchpro.app.test_client()


def login(client):
    return client.post(
        "/api/login", json={"username": "admin", "password": "dispatch123"}
    )


def test_dashboard_requires_login():
    client = make_client()
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/loads").status_code == 401


def test_login_rejects_wrong_password():
    client = make_client()
    response = client.post(
        "/api/login", json={"username": "admin", "password": "wrong"}
    )
    assert response.status_code == 401


def test_dashboard_has_seeded_demo_data():
    client = make_client()
    assert login(client).status_code == 200
    data = client.get("/api/dashboard").get_json()
    assert data["kpis"]["total_loads"] >= 14
    assert data["kpis"]["drivers_total"] >= 6
    assert data["kpis"]["total_revenue"] > 0
    assert data["kpis"]["avg_rpm"] > 0
    assert len(data["chart"]) > 0
    assert sum(data["status_counts"].values()) == data["kpis"]["total_loads"]


def test_create_load_computes_rpm_and_pay():
    client = make_client()
    login(client)
    drivers = client.get("/api/drivers").get_json()["drivers"]
    response = client.post(
        "/api/loads",
        json={
            "origin": "Dallas, TX",
            "destination": "Memphis, TN",
            "pickup_date": "2026-12-20",
            "delivery_date": "2026-12-21",
            "rate": 1800,
            "miles": 450,
            "equipment": "Dry Van",
            "broker": "BlueLine Logistics",
            "driver_id": drivers[0]["id"],
        },
    )
    assert response.status_code == 201
    load = response.get_json()["load"]
    assert load["rpm"] == 4.0
    assert load["status"] == "Booked"
    assert load["driver_pay"] + load["dispatch_fee"] == 1800


def test_create_load_validation():
    client = make_client()
    login(client)
    bad_rate = client.post(
        "/api/loads",
        json={"origin": "A", "destination": "B", "pickup_date": "2026-12-20",
              "rate": -5, "miles": 100},
    )
    assert bad_rate.status_code == 400
    missing_lane = client.post(
        "/api/loads", json={"rate": 1000, "miles": 300}
    )
    assert missing_lane.status_code == 400


def test_load_status_pipeline_and_filter():
    client = make_client()
    login(client)
    loads = client.get("/api/loads?status=Booked").get_json()["loads"]
    assert loads and all(l["status"] == "Booked" for l in loads)
    target = loads[0]
    updated = client.patch(
        "/api/loads/%d" % target["id"], json={"status": "Dispatched"}
    ).get_json()["load"]
    assert updated["status"] == "Dispatched"
    bad = client.patch("/api/loads/%d" % target["id"], json={"status": "Flying"})
    assert bad.status_code == 400


def test_add_and_remove_driver():
    client = make_client()
    login(client)
    created = client.post(
        "/api/drivers",
        json={"name": "Test Driver", "equipment": "Reefer",
              "home_base": "Laredo, TX", "pay_percent": 90},
    )
    assert created.status_code == 201
    driver_id = created.get_json()["driver"]["id"]
    assert client.delete("/api/drivers/%d" % driver_id).status_code == 200
    assert client.delete("/api/drivers/%d" % driver_id).status_code == 404


def test_csv_export():
    client = make_client()
    login(client)
    response = client.get("/api/export.csv")
    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert text.splitlines()[0].startswith("Reference,Origin,Destination")
    assert "LD-" in text
