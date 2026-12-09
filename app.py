import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from models import get_connection, init_db
from services.booking_service import (
    calculate_booking_price,
    check_slot_availability,
    create_booking,
    cancel_booking_by_client,
    parse_slot_datetimes,
    BUFFER_MINUTES,
    OPEN_HOUR,
    CLOSE_HOUR,
)
from seed_data import seed_demo_data

app = Flask(__name__)
app.secret_key = os.environ.get("CUEBOOK_SECRET_KEY", "cuebook-chnu-2026-secret")
ADMIN_PASSWORD = os.environ.get("CUEBOOK_ADMIN_PASSWORD", "admin2026")


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "Необхідна авторизація адміністратора."}), 401
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper


@app.route("/")
def index():
    conn = get_connection()
    tables = [dict(r) for r in conn.execute("SELECT * FROM tables WHERE status = 'active' ORDER BY id").fetchall()]
    conn.close()
    today_str = datetime.now().strftime("%Y-%m-%d")
    return render_template("index.html", tables=tables, today=today_str, buffer_minutes=BUFFER_MINUTES)


@app.route("/api/tables", methods=["GET"])
def api_tables():
    conn = get_connection()
    tables = [dict(r) for r in conn.execute("SELECT * FROM tables WHERE status = 'active' ORDER BY id").fetchall()]
    conn.close()
    return jsonify({"tables": tables})


@app.route("/api/availability", methods=["GET"])
def api_availability():
    booking_date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    table_id = request.args.get("table_id", type=int)

    conn = get_connection()
    query = """
        SELECT b.id, b.booking_code, b.table_id, t.name AS table_name,
               b.booking_date, b.start_time, b.end_time, b.duration_hours, b.status
        FROM bookings b
        JOIN tables t ON b.table_id = t.id
        WHERE b.booking_date = ? AND b.status IN ('Confirmed', 'Active')
    """
    params = [booking_date]
    if table_id:
        query += " AND b.table_id = ?"
        params.append(table_id)
    query += " ORDER BY b.table_id, b.start_time"

    bookings = [dict(r) for r in conn.execute(query, params).fetchall()]
    conn.close()
    return jsonify({
        "date": booking_date,
        "buffer_minutes": BUFFER_MINUTES,
        "bookings": bookings
    })


@app.route("/api/quote", methods=["GET"])
def api_quote():
    table_id = request.args.get("table_id", type=int)
    booking_date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    start_time = request.args.get("start_time", "18:00")
    duration = request.args.get("duration", default=1, type=int)

    conn = get_connection()
    table = conn.execute("SELECT * FROM tables WHERE id = ?", (table_id,)).fetchone()
    if not table:
        conn.close()
        return jsonify({"error": "Стіл не знайдено."}), 404

    try:
        start_dt, end_dt = parse_slot_datetimes(booking_date, start_time, duration)
    except ValueError:
        conn.close()
        return jsonify({"error": "Некоректний час."}), 400

    available, msg = check_slot_availability(conn, table_id, start_dt, end_dt)
    conn.close()

    if start_dt <= datetime.now():
        available = False
        msg = "Обраний час уже минув."

    pricing = calculate_booking_price(table["day_rate"], table["evening_rate"], start_dt, duration)
    return jsonify({
        "available": available,
        "message": msg,
        "pricing": pricing,
        "end_time": end_dt.strftime("%H:%M")
    })


@app.route("/api/bookings", methods=["POST"])
def api_create_booking():
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        booking = create_booking(
            conn=conn,
            table_id=int(data.get("table_id", 0)),
            customer_name=data.get("customer_name", ""),
            customer_phone=data.get("customer_phone", ""),
            booking_date=data.get("booking_date", ""),
            start_time=data.get("start_time", ""),
            duration_hours=int(data.get("duration_hours", 1)),
            source="online"
        )
        return jsonify({"status": "ok", "booking": booking}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    finally:
        conn.close()


@app.route("/api/bookings/lookup", methods=["GET"])
def api_lookup_booking():
    code = (request.args.get("code") or "").strip().upper()
    if not code:
        return jsonify({"error": "Введіть код бронювання."}), 400
    if not code.startswith("#"):
        code = f"#{code}"

    conn = get_connection()
    row = conn.execute(
        """
        SELECT b.booking_code, t.name AS table_name, t.game_type,
               b.customer_name, b.booking_date, b.start_time, b.end_time,
               b.duration_hours, b.total_price, b.status
        FROM bookings b
        JOIN tables t ON b.table_id = t.id
        WHERE UPPER(b.booking_code) = ?
        """,
        (code,)
    ).fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "Бронювання не знайдено."}), 404
    return jsonify({"booking": dict(row)})


@app.route("/api/bookings/cancel", methods=["POST"])
def api_cancel_booking():
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        res = cancel_booking_by_client(
            conn=conn,
            booking_code=data.get("booking_code", ""),
            customer_phone=data.get("customer_phone", "")
        )
        return jsonify({"status": "ok", "result": res})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    finally:
        conn.close()


# --- Admin Routes ---
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        pwd = request.form.get("password", "")
        if pwd == ADMIN_PASSWORD:
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
        error = "Невірний пароль адміністратора."
    return render_template("admin.html", mode="login", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("index"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    selected_date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    conn = get_connection()
    tables = [dict(r) for r in conn.execute("SELECT * FROM tables ORDER BY id").fetchall()]
    bookings = [
        dict(r) for r in conn.execute(
            """
            SELECT b.*, t.name AS table_name, t.game_type
            FROM bookings b
            JOIN tables t ON b.table_id = t.id
            WHERE b.booking_date = ?
            ORDER BY b.start_time, b.table_id
            """,
            (selected_date,)
        ).fetchall()
    ]
    conn.close()

    active_bookings = [b for b in bookings if b["status"] in ("Confirmed", "Active", "Completed")]
    total_hours = sum(b["duration_hours"] for b in active_bookings)
    max_hours = len(tables) * (CLOSE_HOUR - OPEN_HOUR)
    occupancy_pct = round((total_hours / max_hours) * 100, 1) if max_hours else 0
    expected_revenue = sum(b["total_price"] for b in active_bookings)

    stats = {
        "count": len(active_bookings),
        "total_hours": total_hours,
        "occupancy_pct": occupancy_pct,
        "expected_revenue": round(expected_revenue, 2)
    }
    return render_template(
        "admin.html",
        mode="dashboard",
        selected_date=selected_date,
        tables=tables,
        bookings=bookings,
        stats=stats
    )


@app.route("/api/admin/bookings", methods=["POST"])
@admin_required
def api_admin_create_booking():
    data = request.get_json(silent=True) or {}
    conn = get_connection()
    try:
        booking = create_booking(
            conn=conn,
            table_id=int(data.get("table_id", 0)),
            customer_name=data.get("customer_name", ""),
            customer_phone=data.get("customer_phone", ""),
            booking_date=data.get("booking_date", ""),
            start_time=data.get("start_time", ""),
            duration_hours=int(data.get("duration_hours", 1)),
            source="phone"
        )
        return jsonify({"status": "ok", "booking": booking}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    finally:
        conn.close()


@app.route("/api/admin/bookings/<int:booking_id>", methods=["PATCH", "DELETE"])
@admin_required
def api_admin_update_booking(booking_id: int):
    conn = get_connection()
    if request.method == "DELETE":
        conn.execute("UPDATE bookings SET status = 'Cancelled' WHERE id = ?", (booking_id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "ok"})

    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("Confirmed", "Active", "Completed", "Cancelled", "No-Show"):
        conn.close()
        return jsonify({"error": "Неприпустимий статус."}), 400

    conn.execute("UPDATE bookings SET status = ? WHERE id = ?", (new_status, booking_id))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    seed_demo_data()
    app.run(host="127.0.0.1", port=5000, debug=True)
