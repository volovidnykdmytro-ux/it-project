import sqlite3
import os

DB_PATH = os.environ.get("CUEBOOK_DB_PATH", os.path.join(os.path.dirname(__file__), "cuebook.db"))


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS tables (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        game_type TEXT NOT NULL,
        size_ft INTEGER NOT NULL,
        day_rate REAL NOT NULL,
        evening_rate REAL NOT NULL,
        description TEXT,
        status TEXT NOT NULL DEFAULT 'active'
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        booking_code TEXT NOT NULL UNIQUE,
        table_id INTEGER NOT NULL,
        customer_name TEXT NOT NULL,
        customer_phone TEXT NOT NULL,
        booking_date TEXT NOT NULL,
        start_time TEXT NOT NULL,
        duration_hours INTEGER NOT NULL,
        end_time TEXT NOT NULL,
        total_price REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'Confirmed',
        source TEXT NOT NULL DEFAULT 'online',
        created_at TEXT NOT NULL,
        FOREIGN KEY (table_id) REFERENCES tables(id)
    );

    CREATE INDEX IF NOT EXISTS idx_bookings_date_table
        ON bookings (booking_date, table_id, status);
    """)

    # Seed 3 billiard tables if empty
    count = cur.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
    if count == 0:
        cur.executemany(
            """
            INSERT INTO tables (id, name, game_type, size_ft, day_rate, evening_rate, description, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active')
            """,
            [
                (1, "Стіл №1 — VIP Піраміда", "Російський більярд", 12, 220.0, 300.0,
                 "Турнірний 12-футовий стіл на кам'яній плиті Ардезія, професійне сукно Iwan Simonis 760."),
                (2, "Стіл №2 — Класична Піраміда", "Російський більярд", 12, 220.0, 300.0,
                 "12-футовий стіл у центральній зоні залу, індивідуальне безтіньове освітлення."),
                (3, "Стіл №3 — Американський Пул", "Американський пул", 9, 180.0, 250.0,
                 "9-футовий стіл для пулу (8-ball / 9-ball), комплект куль Aramith Premier.")
            ]
        )

    conn.commit()
    conn.close()
