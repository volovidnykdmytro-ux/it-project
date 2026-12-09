from datetime import datetime, timedelta
from models import get_connection, init_db
from services.booking_service import calculate_booking_price


def seed_demo_data():
    init_db()
    conn = get_connection()
    existing = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
    if existing > 0:
        conn.close()
        return

    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    demo_bookings = [
        ("#CB-1001", 1, "Олександр Мельник", "+380673451122", today, "14:00", 2, "16:00", 440.0, "Completed", "online"),
        ("#CB-1002", 1, "Артем Коваленко", "+380509876543", today, "18:00", 2, "20:00", 600.0, "Confirmed", "online"),
        ("#CB-1003", 2, "Максим Бондаренко", "+380931122334", today, "17:00", 2, "19:00", 520.0, "Confirmed", "phone"),
        ("#CB-1004", 3, "Дмитро Савчук", "+380664455667", today, "19:00", 2, "21:00", 500.0, "Confirmed", "online"),
        ("#CB-1005", 2, "Ігор Ткачук", "+380972233445", tomorrow, "18:00", 3, "21:00", 900.0, "Confirmed", "online"),
    ]

    cur = conn.cursor()
    for code, tid, name, phone, bdate, stime, dur, etime, price, status, src in demo_bookings:
        cur.execute(
            """
            INSERT INTO bookings (
                booking_code, table_id, customer_name, customer_phone,
                booking_date, start_time, duration_hours, end_time,
                total_price, status, source, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (code, tid, name, phone, bdate, stime, dur, etime, price, status, src,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    seed_demo_data()
    print("Demo data seeded successfully.")
