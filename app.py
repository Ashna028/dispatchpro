"""DispatchPro - truck dispatch management web app.

A full-stack Flask application for small dispatch companies. Dispatchers
manage drivers and loads from one dashboard, watch revenue and profit in
real time, and export everything to CSV for accounting.

Run:  python app.py   then open http://127.0.0.1:5000
Demo login:  admin / dispatch123
"""

import csv
import io
import os
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import Flask, Response, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DISPATCHPRO_DB", os.path.join(BASE_DIR, "dispatchpro.db"))

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dispatchpro-dev-secret-change-me")

LOAD_STATUSES = ["Booked", "Dispatched", "In Transit", "Delivered", "Invoiced"]
EQUIPMENT_TYPES = ["Dry Van", "Reefer", "Flatbed", "Step Deck", "Power Only", "Box Truck"]


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'dispatcher'
        );
        CREATE TABLE IF NOT EXISTS drivers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT DEFAULT '',
            equipment TEXT NOT NULL DEFAULT 'Dry Van',
            home_base TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Available',
            pay_percent REAL NOT NULL DEFAULT 88
        );
        CREATE TABLE IF NOT EXISTS loads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference TEXT UNIQUE NOT NULL,
            origin TEXT NOT NULL,
            destination TEXT NOT NULL,
            pickup_date TEXT NOT NULL,
            delivery_date TEXT NOT NULL,
            rate REAL NOT NULL,
            miles INTEGER NOT NULL,
            equipment TEXT NOT NULL DEFAULT 'Dry Van',
            broker TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Booked',
            driver_id INTEGER REFERENCES drivers(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (date('now'))
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("admin", generate_password_hash("dispatch123")),
        )
    if db.execute("SELECT COUNT(*) FROM drivers").fetchone()[0] == 0:
        seed_demo_data(db)
    db.commit()
    db.close()


def seed_demo_data(db):
    """Realistic demo fleet so the dashboard is alive on first launch."""
    drivers = [
        ("Marcus Reed", "(214) 555-0142", "Dry Van", "Dallas, TX", "On Load", 88),
        ("Elena Brooks", "(404) 555-0117", "Reefer", "Atlanta, GA", "On Load", 88),
        ("James Carter", "(312) 555-0190", "Flatbed", "Chicago, IL", "Available", 85),
        ("Priya Nair", "(713) 555-0163", "Dry Van", "Houston, TX", "On Load", 90),
        ("Tom Alvarez", "(602) 555-0128", "Step Deck", "Phoenix, AZ", "Available", 86),
        ("Sarah Mitchell", "(615) 555-0175", "Reefer", "Nashville, TN", "Home Time", 88),
    ]
    db.executemany(
        "INSERT INTO drivers (name, phone, equipment, home_base, status, pay_percent)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        drivers,
    )
    today = date.today()
    # reference, origin, destination, pickup offset, transit days, rate, miles,
    # equipment, broker, status, driver index (1-based)
    loads = [
        ("LD-1041", "Dallas, TX", "Memphis, TN", -6, 1, 1650, 452, "Dry Van", "BlueLine Logistics", "Invoiced", 1),
        ("LD-1042", "Atlanta, GA", "Charlotte, NC", -5, 1, 1120, 245, "Reefer", "FreshRoute Brokers", "Invoiced", 2),
        ("LD-1043", "Houston, TX", "New Orleans, LA", -4, 1, 980, 348, "Dry Van", "Gulf Freight Co", "Delivered", 4),
        ("LD-1044", "Chicago, IL", "Indianapolis, IN", -3, 1, 760, 183, "Flatbed", "Midwest Steel Lines", "Delivered", 3),
        ("LD-1045", "Dallas, TX", "Oklahoma City, OK", -2, 1, 890, 206, "Dry Van", "BlueLine Logistics", "Delivered", 1),
        ("LD-1046", "Atlanta, GA", "Nashville, TN", -1, 1, 1050, 250, "Reefer", "FreshRoute Brokers", "In Transit", 2),
        ("LD-1047", "Houston, TX", "San Antonio, TX", 0, 1, 720, 197, "Dry Van", "Gulf Freight Co", "In Transit", 4),
        ("LD-1048", "Phoenix, AZ", "Las Vegas, NV", 0, 1, 1240, 300, "Step Deck", "Desert Peak Freight", "Dispatched", 5),
        ("LD-1049", "Memphis, TN", "Little Rock, AR", 1, 1, 680, 137, "Dry Van", "BlueLine Logistics", "Booked", 1),
        ("LD-1050", "Charlotte, NC", "Richmond, VA", 1, 1, 940, 282, "Reefer", "Atlantic Cold Chain", "Booked", 2),
        ("LD-1051", "Chicago, IL", "St. Louis, MO", 2, 1, 1180, 297, "Flatbed", "Midwest Steel Lines", "Booked", 3),
        ("LD-1052", "San Antonio, TX", "El Paso, TX", 2, 1, 1560, 550, "Dry Van", "Gulf Freight Co", "Booked", 4),
        ("LD-1053", "Las Vegas, NV", "Salt Lake City, UT", 3, 1, 1420, 421, "Step Deck", "Desert Peak Freight", "Booked", 5),
        ("LD-1054", "Nashville, TN", "Louisville, KY", 3, 1, 810, 175, "Reefer", "Atlantic Cold Chain", "Booked", 6),
    ]
    rows = []
    for ref, origin, dest, offset, transit, rate, miles, equip, broker, status, driver in loads:
        pickup = today + timedelta(days=offset)
        rows.append(
            (ref, origin, dest, pickup.isoformat(),
             (pickup + timedelta(days=transit)).isoformat(),
             rate, miles, equip, broker, status, driver)
        )
    db.executemany(
        "INSERT INTO loads (reference, origin, destination, pickup_date,"
        " delivery_date, rate, miles, equipment, broker, status, driver_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


# ---------------------------------------------------------------- helpers
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify(error="Please log in first."), 401
        return view(*args, **kwargs)

    return wrapped


def load_to_dict(row):
    data = dict(row)
    data["rpm"] = round(data["rate"] / data["miles"], 2) if data["miles"] else 0
    pay_percent = data.pop("pay_percent", None) or 88
    data["driver_pay"] = round(data["rate"] * pay_percent / 100, 2)
    data["dispatch_fee"] = round(data["rate"] - data["driver_pay"], 2)
    return data


LOAD_QUERY = (
    "SELECT l.*, d.name AS driver_name, d.pay_percent AS pay_percent"
    " FROM loads l LEFT JOIN drivers d ON d.id = l.driver_id"
)


def next_reference(db):
    row = db.execute("SELECT MAX(id) AS max_id FROM loads").fetchone()
    return "LD-%d" % (1041 + (row["max_id"] or 0))


# ---------------------------------------------------------------- pages
@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------- auth API
@app.route("/api/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""
    user = get_db().execute(
        "SELECT * FROM users WHERE username = ?", (username,)
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify(error="Wrong username or password."), 401
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return jsonify(username=user["username"], role=user["role"])


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify(ok=True)


@app.route("/api/me")
def me():
    if not session.get("user_id"):
        return jsonify(error="Not logged in."), 401
    return jsonify(username=session["username"])


# ---------------------------------------------------------------- dashboard
@app.route("/api/dashboard")
@login_required
def dashboard():
    db = get_db()
    loads = [load_to_dict(r) for r in db.execute(LOAD_QUERY + " ORDER BY l.pickup_date")]
    drivers = [dict(r) for r in db.execute("SELECT * FROM drivers ORDER BY name")]

    active = [l for l in loads if l["status"] in ("Dispatched", "In Transit")]
    delivered = [l for l in loads if l["status"] in ("Delivered", "Invoiced")]
    revenue = sum(l["rate"] for l in loads)
    fees = sum(l["dispatch_fee"] for l in loads)
    total_miles = sum(l["miles"] for l in loads)

    # Revenue grouped by pickup day for the last 10 days with loads.
    by_day = {}
    for load in loads:
        by_day[load["pickup_date"]] = by_day.get(load["pickup_date"], 0) + load["rate"]
    chart = [
        {"date": day, "revenue": round(by_day[day], 2)}
        for day in sorted(by_day)[-10:]
    ]

    status_counts = {status: 0 for status in LOAD_STATUSES}
    for load in loads:
        status_counts[load["status"]] = status_counts.get(load["status"], 0) + 1

    earnings = {}
    for load in loads:
        if load["driver_name"]:
            entry = earnings.setdefault(
                load["driver_name"], {"name": load["driver_name"], "loads": 0, "gross": 0}
            )
            entry["loads"] += 1
            entry["gross"] += load["rate"]
    top_drivers = sorted(earnings.values(), key=lambda e: -e["gross"])[:5]

    return jsonify(
        kpis={
            "total_revenue": round(revenue, 2),
            "dispatch_fees": round(fees, 2),
            "active_loads": len(active),
            "delivered_loads": len(delivered),
            "total_loads": len(loads),
            "total_miles": total_miles,
            "avg_rpm": round(revenue / total_miles, 2) if total_miles else 0,
            "drivers_total": len(drivers),
            "drivers_available": sum(1 for d in drivers if d["status"] == "Available"),
        },
        chart=chart,
        status_counts=status_counts,
        top_drivers=top_drivers,
    )


# ---------------------------------------------------------------- loads API
@app.route("/api/loads")
@login_required
def list_loads():
    status = request.args.get("status", "").strip()
    search = request.args.get("search", "").strip().lower()
    rows = get_db().execute(LOAD_QUERY + " ORDER BY l.pickup_date DESC, l.id DESC")
    loads = [load_to_dict(r) for r in rows]
    if status and status != "All":
        loads = [l for l in loads if l["status"] == status]
    if search:
        loads = [
            l for l in loads
            if search in " ".join(
                str(l.get(k) or "") for k in
                ("reference", "origin", "destination", "broker", "driver_name")
            ).lower()
        ]
    return jsonify(loads=loads)


@app.route("/api/loads", methods=["POST"])
@login_required
def create_load():
    payload = request.get_json(silent=True) or {}
    origin = (payload.get("origin") or "").strip()
    destination = (payload.get("destination") or "").strip()
    pickup = (payload.get("pickup_date") or "").strip()
    delivery = (payload.get("delivery_date") or pickup).strip()
    try:
        rate = float(payload.get("rate"))
        miles = int(payload.get("miles"))
    except (TypeError, ValueError):
        return jsonify(error="Rate must be a number. Miles must be a whole number."), 400
    if not origin or not destination or not pickup:
        return jsonify(error="Origin, destination plus pickup date are required."), 400
    if rate <= 0 or miles <= 0:
        return jsonify(error="Rate plus miles must be greater than zero."), 400
    equipment = payload.get("equipment") or "Dry Van"
    if equipment not in EQUIPMENT_TYPES:
        return jsonify(error="Unknown equipment type."), 400
    driver_id = payload.get("driver_id") or None

    db = get_db()
    if driver_id is not None:
        found = db.execute("SELECT id FROM drivers WHERE id = ?", (driver_id,)).fetchone()
        if found is None:
            return jsonify(error="Selected driver does not exist."), 400
    reference = next_reference(db)
    cursor = db.execute(
        "INSERT INTO loads (reference, origin, destination, pickup_date,"
        " delivery_date, rate, miles, equipment, broker, status, driver_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Booked', ?)",
        (reference, origin, destination, pickup, delivery, rate, miles,
         equipment, (payload.get("broker") or "").strip(), driver_id),
    )
    db.commit()
    row = db.execute(LOAD_QUERY + " WHERE l.id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify(load=load_to_dict(row)), 201


@app.route("/api/loads/<int:load_id>", methods=["PATCH"])
@login_required
def update_load(load_id):
    payload = request.get_json(silent=True) or {}
    db = get_db()
    row = db.execute("SELECT * FROM loads WHERE id = ?", (load_id,)).fetchone()
    if row is None:
        return jsonify(error="Load not found."), 404
    status = payload.get("status", row["status"])
    if status not in LOAD_STATUSES:
        return jsonify(error="Unknown load status."), 400
    driver_id = payload.get("driver_id", row["driver_id"])
    db.execute(
        "UPDATE loads SET status = ?, driver_id = ? WHERE id = ?",
        (status, driver_id or None, load_id),
    )
    if driver_id:
        driver_status = "On Load" if status in ("Dispatched", "In Transit") else None
        if driver_status:
            db.execute("UPDATE drivers SET status = ? WHERE id = ?", (driver_status, driver_id))
    db.commit()
    updated = db.execute(LOAD_QUERY + " WHERE l.id = ?", (load_id,)).fetchone()
    return jsonify(load=load_to_dict(updated))


@app.route("/api/loads/<int:load_id>", methods=["DELETE"])
@login_required
def delete_load(load_id):
    db = get_db()
    cursor = db.execute("DELETE FROM loads WHERE id = ?", (load_id,))
    db.commit()
    if cursor.rowcount == 0:
        return jsonify(error="Load not found."), 404
    return jsonify(ok=True)


# ---------------------------------------------------------------- drivers API
@app.route("/api/drivers")
@login_required
def list_drivers():
    db = get_db()
    drivers = []
    for row in db.execute("SELECT * FROM drivers ORDER BY name"):
        driver = dict(row)
        stats = db.execute(
            "SELECT COUNT(*) AS loads, COALESCE(SUM(rate), 0) AS gross"
            " FROM loads WHERE driver_id = ?",
            (driver["id"],),
        ).fetchone()
        driver["loads_count"] = stats["loads"]
        driver["gross"] = round(stats["gross"], 2)
        driver["earnings"] = round(stats["gross"] * driver["pay_percent"] / 100, 2)
        drivers.append(driver)
    return jsonify(drivers=drivers)


@app.route("/api/drivers", methods=["POST"])
@login_required
def create_driver():
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    if not name:
        return jsonify(error="Driver name is required."), 400
    equipment = payload.get("equipment") or "Dry Van"
    if equipment not in EQUIPMENT_TYPES:
        return jsonify(error="Unknown equipment type."), 400
    try:
        pay_percent = float(payload.get("pay_percent", 88))
    except (TypeError, ValueError):
        return jsonify(error="Pay percent must be a number."), 400
    if not 50 <= pay_percent <= 100:
        return jsonify(error="Pay percent must sit between 50 plus 100."), 400
    db = get_db()
    cursor = db.execute(
        "INSERT INTO drivers (name, phone, equipment, home_base, status, pay_percent)"
        " VALUES (?, ?, ?, ?, 'Available', ?)",
        (name, (payload.get("phone") or "").strip(), equipment,
         (payload.get("home_base") or "").strip(), pay_percent),
    )
    db.commit()
    row = db.execute("SELECT * FROM drivers WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify(driver=dict(row)), 201


@app.route("/api/drivers/<int:driver_id>", methods=["DELETE"])
@login_required
def delete_driver(driver_id):
    db = get_db()
    cursor = db.execute("DELETE FROM drivers WHERE id = ?", (driver_id,))
    db.commit()
    if cursor.rowcount == 0:
        return jsonify(error="Driver not found."), 404
    return jsonify(ok=True)


# ---------------------------------------------------------------- export
@app.route("/api/export.csv")
@login_required
def export_csv():
    rows = get_db().execute(LOAD_QUERY + " ORDER BY l.pickup_date")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["Reference", "Origin", "Destination", "Pickup", "Delivery", "Rate",
         "Miles", "RPM", "Equipment", "Broker", "Status", "Driver",
         "Driver Pay", "Dispatch Fee"]
    )
    for row in rows:
        load = load_to_dict(row)
        writer.writerow(
            [load["reference"], load["origin"], load["destination"],
             load["pickup_date"], load["delivery_date"], load["rate"],
             load["miles"], load["rpm"], load["equipment"], load["broker"],
             load["status"], load["driver_name"] or "", load["driver_pay"],
             load["dispatch_fee"]]
        )
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=dispatchpro-loads.csv"},
    )


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
