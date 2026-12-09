import sqlite3
from datetime import datetime
import pytest
from models import init_db, get_connection
from services.booking_service import calculate_booking_price, create_booking


def test_split_day_evening_tariff():
    # 17:00 to 19:00 on Russian Pyramid (220 day, 300 evening) -> 1h*220 + 1h*300 = 520
    start = datetime(2026, 12, 20, 17, 0)
    res = calculate_booking_price(220.0, 300.0, start, 2)
    assert res["total_price"] == 520.0
    assert res["day_hours"] == 1.0
    assert res["evening_hours"] == 1.0


def test_15_min_buffer_collision(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test.db")
    monkeypatch.setattr("models.DB_PATH", db_file)
    init_db()
    conn = get_connection()
    now = datetime(2026, 12, 20, 10, 0)

    b1 = create_booking(conn, 1, "Тест Клієнт", "+380671112233", "2026-12-20", "14:00", 2, now_dt=now)
    assert b1["booking_code"].startswith("#CB-")

    # 16:00 conflicts because 14:00-16:00 + 15 min buffer blocks until 16:15
    with pytest.raises(ValueError, match="буфера"):
        create_booking(conn, 1, "Другий Клієнт", "+380671112244", "2026-12-20", "16:00", 1, now_dt=now)

    # 17:00 succeeds
    b2 = create_booking(conn, 1, "Другий Клієнт", "+380671112244", "2026-12-20", "17:00", 1, now_dt=now)
    assert b2["status"] == "Confirmed"
    conn.close()
