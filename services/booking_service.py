import random
import re
from datetime import datetime, timedelta

BUFFER_MINUTES = 15
EVENING_SWITCH_HOUR = 18
OPEN_HOUR = 10
CLOSE_HOUR = 23


def parse_slot_datetimes(booking_date_str: str, start_time_str: str, duration_hours: int):
    """Перетворює дату, час початку та тривалість у об'єкти datetime."""
    start_dt = datetime.strptime(f"{booking_date_str} {start_time_str}", "%Y-%m-%d %H:%M")
    end_dt = start_dt + timedelta(hours=duration_hours)
    return start_dt, end_dt


def calculate_booking_price(day_rate: float, evening_rate: float, start_dt: datetime, duration_hours: int) -> dict:
    """
    Алгоритм похвилинного розрахунку вартості на межі денного (< 18:00) та вечірнього (>= 18:00) тарифів.
    Повертає загальну суму та розбивку по хвилинах/годинах.
    """
    end_dt = start_dt + timedelta(hours=duration_hours)
    day_minutes = 0
    evening_minutes = 0

    current = start_dt
    while current < end_dt:
        if current.hour < EVENING_SWITCH_HOUR:
            day_minutes += 1
        else:
            evening_minutes += 1
        current += timedelta(minutes=1)

    day_cost = (day_minutes / 60.0) * day_rate
    evening_cost = (evening_minutes / 60.0) * evening_rate
    total_price = round(day_cost + evening_cost, 2)

    return {
        "total_price": total_price,
        "day_hours": round(day_minutes / 60.0, 2),
        "evening_hours": round(evening_minutes / 60.0, 2),
        "day_cost": round(day_cost, 2),
        "evening_cost": round(evening_cost, 2)
    }


def check_slot_availability(conn, table_id: int, start_dt: datetime, end_dt: datetime,
                            buffer_minutes: int = BUFFER_MINUTES) -> tuple[bool, str | None]:
    """
    Алгоритм детекції колізій часових інтервалів із технічним буфером (15 хв).
    Умова відсутності конфлікту для двох інтервалів [S1, E1 + B] та [S2, E2 + B]:
    новий інтервал не перетинається з існуючим тоді й лише тоді, коли:
    (end_dt + buffer <= existing_start) OR (start_dt >= existing_end + buffer).
    """
    booking_date_str = start_dt.strftime("%Y-%m-%d")
    rows = conn.execute(
        """
        SELECT booking_code, start_time, end_time, status
        FROM bookings
        WHERE table_id = ?
          AND booking_date = ?
          AND status IN ('Confirmed', 'Active')
        """,
        (table_id, booking_date_str)
    ).fetchall()

    buffer_delta = timedelta(minutes=buffer_minutes)
    req_end_with_buf = end_dt + buffer_delta

    for row in rows:
        ex_start = datetime.strptime(f"{booking_date_str} {row['start_time']}", "%Y-%m-%d %H:%M")
        ex_end = datetime.strptime(f"{booking_date_str} {row['end_time']}", "%Y-%m-%d %H:%M")
        ex_end_with_buf = ex_end + buffer_delta

        # Перевірка перетину [start_dt, req_end_with_buf) та [ex_start, ex_end_with_buf)
        if start_dt < ex_end_with_buf and req_end_with_buf > ex_start:
            return False, (
                f"Слот конфліктує з бронюванням {row['booking_code']} "
                f"({row['start_time']}–{row['end_time']} + {buffer_minutes} хв технічного буфера)."
            )

    return True, None


def generate_booking_code(conn) -> str:
    """Генерує унікальний код бронювання формату #CB-XXXX."""
    while True:
        code = f"#CB-{random.randint(1000, 9999)}"
        exists = conn.execute("SELECT 1 FROM bookings WHERE booking_code = ?", (code,)).fetchone()
        if not exists:
            return code


def validate_phone(phone: str) -> bool:
    cleaned = re.sub(r"[\s\-\(\)]", "", phone.strip())
    return bool(re.match(r"^(\+?38)?0\d{9}$", cleaned))


def create_booking(conn, table_id: int, customer_name: str, customer_phone: str,
                   booking_date: str, start_time: str, duration_hours: int,
                   source: str = "online", now_dt: datetime | None = None) -> dict:
    """Повний бізнес-процес створення бронювання з валідацією бізнес-правил BR-01..BR-12."""
    now_dt = now_dt or datetime.now()

    customer_name = (customer_name or "").strip()
    customer_phone = (customer_phone or "").strip()

    if len(customer_name) < 2:
        raise ValueError("Вкажіть коректне ім'я клієнта (мінімум 2 символи).")
    if not validate_phone(customer_phone):
        raise ValueError("Вкажіть коректний український номер телефону (наприклад, +380671234567).")
    if duration_hours not in (1, 2, 3, 4):
        raise ValueError("Тривалість гри має становити від 1 до 4 годин.")

    table = conn.execute("SELECT * FROM tables WHERE id = ? AND status = 'active'", (table_id,)).fetchone()
    if not table:
        raise ValueError("Обраний стіл не знайдено або він тимчасово недоступний.")

    try:
        start_dt, end_dt = parse_slot_datetimes(booking_date, start_time, duration_hours)
    except ValueError:
        raise ValueError("Некоректний формат дати або часу бронювання.")

    if start_dt <= now_dt:
        raise ValueError("Неможливо створити бронювання на час у минулому.")

    if start_dt.hour < OPEN_HOUR or end_dt.hour > CLOSE_HOUR or (end_dt.hour == CLOSE_HOUR and end_dt.minute > 0):
        raise ValueError(f"Клуб працює з {OPEN_HOUR:02d}:00 до {CLOSE_HOUR:02d}:00.")

    available, conflict_msg = check_slot_availability(conn, table_id, start_dt, end_dt)
    if not available:
        raise ValueError(conflict_msg)

    pricing = calculate_booking_price(table["day_rate"], table["evening_rate"], start_dt, duration_hours)
    booking_code = generate_booking_code(conn)
    end_time_str = end_dt.strftime("%H:%M")
    created_at_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO bookings (
            booking_code, table_id, customer_name, customer_phone,
            booking_date, start_time, duration_hours, end_time,
            total_price, status, source, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?, ?)
        """,
        (
            booking_code, table_id, customer_name, customer_phone,
            booking_date, start_time, duration_hours, end_time_str,
            pricing["total_price"], source, created_at_str
        )
    )
    conn.commit()

    return {
        "id": cur.lastrowid,
        "booking_code": booking_code,
        "table_id": table_id,
        "table_name": table["name"],
        "game_type": table["game_type"],
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "booking_date": booking_date,
        "start_time": start_time,
        "end_time": end_time_str,
        "duration_hours": duration_hours,
        "pricing": pricing,
        "status": "Confirmed",
        "source": source
    }


def cancel_booking_by_client(conn, booking_code: str, customer_phone: str, now_dt: datetime | None = None) -> dict:
    """Скасування бронювання клієнтом (BR-07: не пізніше ніж за 60 хв до початку гри)."""
    now_dt = now_dt or datetime.now()
    code = booking_code.strip().upper()
    if not code.startswith("#"):
        code = f"#{code}"

    row = conn.execute(
        """
        SELECT b.*, t.name AS table_name
        FROM bookings b
        JOIN tables t ON b.table_id = t.id
        WHERE UPPER(b.booking_code) = ?
        """,
        (code,)
    ).fetchone()

    if not row:
        raise ValueError("Бронювання з таким кодом не знайдено.")

    norm_input = re.sub(r"[\s\-\(\)]", "", customer_phone.strip())[-9:]
    norm_db = re.sub(r"[\s\-\(\)]", "", row["customer_phone"])[-9:]
    if norm_input != norm_db:
        raise ValueError("Номер телефону не збігається із вказаним при бронюванні.")

    if row["status"] != "Confirmed":
        raise ValueError(f"Бронювання вже має статус «{row['status']}» і не може бути скасоване.")

    start_dt = datetime.strptime(f"{row['booking_date']} {row['start_time']}", "%Y-%m-%d %H:%M")
    if start_dt - now_dt < timedelta(minutes=60):
        raise ValueError("Самостійне скасування можливе не пізніше ніж за 60 хв до початку гри. Зателефонуйте адміністратору.")

    conn.execute("UPDATE bookings SET status = 'Cancelled' WHERE id = ?", (row["id"],))
    conn.commit()
    return {"booking_code": row["booking_code"], "status": "Cancelled", "table_name": row["table_name"]}
