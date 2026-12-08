"""Food Waste Management - mini project (Flask + SQLite).
Donors (restaurants, hostels, weddings, homes) post surplus food.
NGOs / volunteers claim it before it expires. Expired food is routed to compost.
Run:  pip install -r requirements.txt && python app.py   ->  http://127.0.0.1:5000
"""
import os
import sqlite3
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "food.db")
app = Flask(__name__)
app.secret_key = "change-me"

CATEGORIES = ["Cooked meals", "Bakery", "Fruits & Vegetables", "Dairy", "Packaged food", "Grains & Pulses"]


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS donations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            donor TEXT NOT NULL, food TEXT NOT NULL, category TEXT NOT NULL,
            quantity REAL NOT NULL, location TEXT NOT NULL, expiry TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'available', claimed_by TEXT,
            created TEXT NOT NULL)""")


def urgency(expiry):
    days = (date.fromisoformat(expiry) - date.today()).days
    if days < 0:
        return "expired"
    if days <= 1:
        return "urgent"
    if days <= 3:
        return "soon"
    return "ok"


def suggestion(row):
    u = urgency(row["expiry"])
    if row["status"] != "available":
        return ""
    return {
        "expired": "Expired - send to compost / biogas, do not serve.",
        "urgent": "Urgent - deliver to the nearest NGO today.",
        "soon": "Claim within 3 days.",
        "ok": "Fresh - plenty of time.",
    }[u]


def fetch(status=None):
    q, args = "SELECT * FROM donations", []
    if status:
        q += " WHERE status=?"
        args.append(status)
    q += " ORDER BY expiry ASC"
    with db() as c:
        rows = [dict(r) for r in c.execute(q, args)]
    for r in rows:
        r["urgency"] = urgency(r["expiry"])
        r["tip"] = suggestion(r)
    return rows


def stats():
    with db() as c:
        one = lambda sql: c.execute(sql).fetchone()[0] or 0
        return {
            "available": one("SELECT COUNT(*) FROM donations WHERE status='available'"),
            "claimed": one("SELECT COUNT(*) FROM donations WHERE status='claimed'"),
            "composted": one("SELECT COUNT(*) FROM donations WHERE status='composted'"),
            "kg_saved": round(one("SELECT SUM(quantity) FROM donations WHERE status='claimed'"), 1),
            "kg_composted": round(one("SELECT SUM(quantity) FROM donations WHERE status='composted'"), 1),
        }


@app.route("/")
def index():
    rows = fetch("available")
    urgent = [r for r in rows if r["urgency"] in ("urgent", "expired")]
    meals = int(stats()["kg_saved"] * 2.5)  # rough: 1 kg ~ 2-3 meals
    return render_template("index.html", s=stats(), urgent=urgent, meals=meals)


@app.route("/donate", methods=["GET", "POST"])
def donate():
    if request.method == "POST":
        f = request.form
        try:
            qty = float(f["quantity"])
            date.fromisoformat(f["expiry"])
        except ValueError:
            flash("Enter a valid quantity and expiry date.", "err")
            return redirect(url_for("donate"))
        with db() as c:
            c.execute("INSERT INTO donations(donor,food,category,quantity,location,expiry,created) VALUES(?,?,?,?,?,?,?)",
                      (f["donor"], f["food"], f["category"], qty, f["location"], f["expiry"], datetime.now().isoformat(timespec="seconds")))
        flash("Thank you! Your donation is listed.", "ok")
        return redirect(url_for("listing"))
    return render_template("donate.html", cats=CATEGORIES, today=date.today().isoformat())


@app.route("/food")
def listing():
    cat = request.args.get("category", "")
    status = request.args.get("status", "available")
    rows = [r for r in fetch(status) if not cat or r["category"] == cat]
    return render_template("list.html", rows=rows, cats=CATEGORIES, cat=cat, status=status)


@app.route("/claim/<int:i>", methods=["POST"])
def claim(i):
    ngo = request.form.get("ngo", "").strip()
    if not ngo:
        flash("Enter the NGO / volunteer name.", "err")
    else:
        with db() as c:
            c.execute("UPDATE donations SET status='claimed', claimed_by=? WHERE id=? AND status='available'", (ngo, i))
        flash("Claimed! Please collect it soon.", "ok")
    return redirect(url_for("listing"))


@app.route("/compost/<int:i>", methods=["POST"])
def compost(i):
    with db() as c:
        c.execute("UPDATE donations SET status='composted' WHERE id=? AND status='available'", (i,))
    flash("Marked as composted.", "ok")
    return redirect(url_for("listing"))


@app.route("/api/stats")
def api_stats():
    return jsonify(stats())


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
