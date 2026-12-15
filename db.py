"""
Деректер базасымен жұмыс (SQLite).

  get_db()         — сұраныс кезінде базаға қосылу
  init_db()        — schema.sql бойынша кестелерді құру + бастапқы деректер (seed)
  ensure_db()      — база жоқ болса құрады, кесте бос болса уақыттарды қосады
  free_slots(...)  — дәрігердің БОС және КЕЛЕШЕКТЕГІ уақыттары
"""
import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent


# ------------------------------------------------------------ қосылу ---
def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row            # жолға баған аты арқылы қол жеткізу: row["full_name"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite-та сыртқы кілттер әдепкіде өшірулі
    return conn


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows


def now_parts():
    """Бүгінгі күн мен қазіргі уақыт мәтін түрінде: ('2026-12-15', '14:30')."""
    n = datetime.now()
    return n.strftime("%Y-%m-%d"), n.strftime("%H:%M")


# ------------------------------------------------- бастапқы деректер ---
SPECIALTIES = [
    ("Терапевт", "Жалпы тексеру, суық тию, қызу, әлсіздік. Керек болса басқа маманға бағыттайды.", "🩺"),
    ("Кардиолог", "Жүрек және қан тамырлары, қан қысымы, жүрек ырғағы.", "❤️"),
    ("Невролог", "Бас ауруы, бас айналу, ұйқысыздық, жүйке жүйесі.", "🧠"),
    ("Оториноларинголог (ЛОР)", "Құлақ, тамақ, мұрын аурулары.", "👂"),
    ("Офтальмолог", "Көз аурулары, көруді тексеру, көзілдірік таңдау.", "👁️"),
    ("Дерматолог", "Тері, шаш және тырнақ аурулары, бөртпе, аллергия.", "🧴"),
    ("Гастроэнтеролог", "Асқазан, ішек, бауыр, ас қорыту.", "🍏"),
    ("Стоматолог", "Тіс емдеу, қызыл иек, ауыз қуысының гигиенасы.", "🦷"),
    ("Травматолог-ортопед", "Жарақат, сынық, буын және омыртқа аурулары.", "🦴"),
    ("Эндокринолог", "Қант диабеті, қалқанша без, гормондар, зат алмасу.", "🧪"),
]

DOCTORS = [  # аты-жөні, мамандық, тәжірибе, кабинет, қысқаша
    ("Әлиева Гүлнар Серікқызы", "Терапевт", 15, "101", "Жоғары санатты терапевт. Профилактика және созылмалы ауруларды бақылау."),
    ("Нұрланов Ерлан Маратұлы", "Терапевт", 8, "102", "Жедел респираторлық инфекциялар мен жалпы тексеру бойынша маман."),
    ("Сейітова Айгүл Бақытқызы", "Кардиолог", 20, "201", "Гипертония және жүрек ырғағының бұзылуын емдеу, ЭКГ талдау."),
    ("Ибраев Тимур Сәкенұлы", "Кардиолог", 6, "206", "Жас кардиолог, спортшылардың жүрек денсаулығы."),
    ("Жұмабеков Дәурен Асқарұлы", "Невролог", 12, "202", "Бас ауруы, мигрень, ұйқының бұзылуы."),
    ("Ахметова Сәуле Қанатқызы", "Оториноларинголог (ЛОР)", 10, "203", "Құлақ, тамақ, мұрын аурулары, есту қабілетін тексеру."),
    ("Омаров Бауыржан Ержанұлы", "Офтальмолог", 9, "204", "Көру өткірлігін тексеру, көзілдірік пен линза таңдау."),
    ("Тұрсынова Мадина Әділқызы", "Дерматолог", 7, "205", "Акне, экзема, аллергиялық бөртпелер."),
    ("Қасымов Нұржан Талғатұлы", "Гастроэнтеролог", 14, "301", "Гастрит, ас қорыту бұзылыстары, бауыр аурулары."),
    ("Бекова Аружан Ғаниқызы", "Стоматолог", 6, "302", "Терапиялық стоматология, тіс жегісін емдеу."),
    ("Есенов Арман Болатұлы", "Травматолог-ортопед", 11, "303", "Спорттық жарақаттар, буын аурулары."),
    ("Мұхамеджанова Зарина Ерболқызы", "Эндокринолог", 16, "304", "Қант диабеті және қалқанша без аурулары."),
]

# Тестілік пайдаланушылар (MVP демонстрациясы үшін)
ADMIN = ("Әкімші MedBook", "admin@medbook.kz", "+7 700 000 00 01", None, None, "admin123", "admin")
PATIENTS = [
    ("Айгерім Сейтқали", "patient@medbook.kz", "+7 701 111 22 33", "030512650123", "2003-05-12", "patient123"),
    ("Нұрсұлтан Әбдіғали", "nursultan@mail.kz", "+7 702 222 33 44", "010203500456", "2001-02-03", "patient123"),
    ("Дана Қайратқызы", "dana@mail.kz", "+7 705 333 44 55", "990817450789", "1999-08-17", "patient123"),
    ("Ерасыл Төлеген", "erasyl@mail.kz", "+7 707 444 55 66", "850101300321", "1985-01-01", "patient123"),
]

SLOT_STEP_MIN = 30


def hash_password(password):
    """Құпиясөзді хештеу (pbkdf2:sha256 — кез келген Python нұсқасында жұмыс істейді)."""
    return generate_password_hash(password, method="pbkdf2:sha256")


def day_times(start, end, step=SLOT_STEP_MIN):
    """'09:00'–'13:00' аралығын step минуттық уақыттарға бөлу."""
    t = datetime.strptime(start, "%H:%M")
    stop = datetime.strptime(end, "%H:%M")
    out = []
    while t < stop:
        out.append(t.strftime("%H:%M"))
        t += timedelta(minutes=step)
    return out


def generate_slots(conn, doctor_id, start_day, days):
    """Дәрігерге days күнге уақыт кестесін құру (жексенбі — демалыс).
    Тақ id-лі дәрігерлер таңертең (09–13), жұп id-лілер түстен кейін (14–18)."""
    shift = ("09:00", "13:00") if doctor_id % 2 else ("14:00", "18:00")
    for i in range(days):
        d = start_day + timedelta(days=i)
        if d.weekday() == 6:
            continue
        for t in day_times(*shift):
            conn.execute("INSERT OR IGNORE INTO slots (doctor_id, slot_date, slot_time) VALUES (?, ?, ?)",
                         (doctor_id, d.isoformat(), t))


def seed(conn):
    for name, desc, icon in SPECIALTIES:
        conn.execute("INSERT INTO specialties (name, description, icon) VALUES (?, ?, ?)", (name, desc, icon))
    spec_id = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM specialties")}
    for full_name, spec, exp, room, bio in DOCTORS:
        conn.execute("INSERT INTO doctors (full_name, specialty_id, experience_years, room, bio) "
                     "VALUES (?, ?, ?, ?, ?)", (full_name, spec_id[spec], exp, room, bio))

    name, email, phone, iin, birth, pwd, role = ADMIN
    conn.execute("INSERT INTO users (full_name, email, phone, iin, birth_date, password_hash, role) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)", (name, email, phone, iin, birth, hash_password(pwd), role))
    for name, email, phone, iin, birth, pwd in PATIENTS:
        conn.execute("INSERT INTO users (full_name, email, phone, iin, birth_date, password_hash) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (name, email, phone, iin, birth, hash_password(pwd)))

    today = date.today()
    doctor_ids = [r["id"] for r in conn.execute("SELECT id FROM doctors")]
    for doc_id in doctor_ids:
        generate_slots(conn, doc_id, today - timedelta(days=7), 7)   # өткен апта (тарих үшін)
        generate_slots(conn, doc_id, today + timedelta(days=1), 14)  # алдағы 2 апта

    # Демо жазылулар: (пациент email, дәрігер id, күн ығысуы, уақыт реті, статус, себеп)
    demo = [
        ("patient@medbook.kz", 1, 1, 1, "booked", "Үш күннен бері қызуым бар, әлсіздік"),
        ("patient@medbook.kz", 10, 3, 2, "booked", "Тісім суыққа сезімтал"),
        ("patient@medbook.kz", 7, -5, 0, "done", "Көзім компьютерден шаршайды"),
        ("patient@medbook.kz", 3, 2, 3, "cancelled", "Қан қысымы көтеріледі"),
        ("nursultan@mail.kz", 3, 1, 0, "booked", "Жүрегім жиі соғады"),
        ("nursultan@mail.kz", 11, 4, 1, "booked", "Футболда тізем ауырды"),
        ("dana@mail.kz", 8, 2, 0, "booked", "Бетіме безеу шықты"),
        ("dana@mail.kz", 5, 5, 2, "booked", "Басым жиі ауырады"),
        ("dana@mail.kz", 9, -3, 1, "done", "Асқазаным ауырады"),
        ("erasyl@mail.kz", 12, 2, 4, "booked", "Қантым көтеріліп жүр"),
        ("erasyl@mail.kz", 1, 6, 3, "booked", "Жалпы тексеру"),
        ("erasyl@mail.kz", 6, -2, 2, "done", "Құлағым ауырды"),
    ]
    for email, doc_id, shift, idx, status, reason in demo:
        day = today + timedelta(days=shift)
        if day.weekday() == 6:                                      # жексенбі болса — дүйсенбіге
            day += timedelta(days=1 if shift > 0 else -1)
        slot = conn.execute("SELECT id FROM slots WHERE doctor_id = ? AND slot_date = ? "
                            "ORDER BY slot_time LIMIT 1 OFFSET ?", (doc_id, day.isoformat(), idx)).fetchone()
        user = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if slot and user:
            conn.execute("INSERT INTO appointments (patient_id, slot_id, reason, status) VALUES (?, ?, ?, ?)",
                         (user["id"], slot["id"], reason, status))

    for q, intent, spec, conf in [
        ("тісім қатты ауырып тұр", "symptom", "Стоматолог", 0.82),
        ("жұмыс уақыты қандай", "working_hours", None, 0.9),
        ("жүрегім қысып, қан қысымым жоғары", "symptom", "Кардиолог", 0.79),
        ("екі күннен бері тамағым ауырады", "symptom", "Оториноларинголог (ЛОР)", 0.53),
        ("бағасы қанша", "price", None, 0.88),
    ]:
        conn.execute("INSERT INTO ai_logs (question, intent, specialty, confidence) VALUES (?, ?, ?, ?)",
                     (q, intent, spec, conf))


def init_db(path, with_seed=True):
    """Базаны НӨЛДЕН құру (ескі файл өшіріледі)."""
    if os.path.exists(path):
        os.remove(path)
    conn = connect(path)
    conn.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
    if with_seed:
        seed(conn)
    conn.commit()
    conn.close()


def extend_schedule(path):
    """Бос болашақ уақыты жоқ белсенді дәрігерлерге 2 аптаға кесте қосады
    (жоба бірнеше апта өткен соң іске қосылса да, жазылуға уақыт болуы үшін)."""
    conn = connect(path)
    today = date.today()
    rows = conn.execute("""
        SELECT d.id FROM doctors d
        WHERE d.is_active = 1 AND NOT EXISTS (
            SELECT 1 FROM slots s WHERE s.doctor_id = d.id AND s.slot_date > ?)""",
                        (today.isoformat(),)).fetchall()
    for r in rows:
        generate_slots(conn, r["id"], today + timedelta(days=1), 14)
    conn.commit()
    conn.close()


def ensure_db(path):
    if not os.path.exists(path):
        init_db(path)
    extend_schedule(path)


# ------------------------------------------------------ сұраулар ---
FREE_SLOT_SQL = """
    SELECT s.id, s.doctor_id, s.slot_date, s.slot_time
    FROM slots s
    WHERE s.doctor_id = ?
      AND (s.slot_date > ? OR (s.slot_date = ? AND s.slot_time > ?))
      AND NOT EXISTS (SELECT 1 FROM appointments a
                      WHERE a.slot_id = s.id AND a.status <> 'cancelled')
    ORDER BY s.slot_date, s.slot_time
"""


def free_slots(doctor_id, limit=None):
    today, now = now_parts()
    sql = FREE_SLOT_SQL + (f" LIMIT {int(limit)}" if limit else "")
    return query(sql, (doctor_id, today, today, now))


def slot_info(slot_id):
    return query("""
        SELECT s.*, d.full_name AS doctor_name, d.room, d.is_active, sp.name AS specialty, sp.icon,
               EXISTS (SELECT 1 FROM appointments a
                       WHERE a.slot_id = s.id AND a.status <> 'cancelled') AS taken
        FROM slots s
        JOIN doctors d ON d.id = s.doctor_id
        JOIN specialties sp ON sp.id = d.specialty_id
        WHERE s.id = ?""", (slot_id,), one=True)


def is_future(slot_date, slot_time):
    today, now = now_parts()
    return slot_date > today or (slot_date == today and slot_time > now)


def doctors_list(specialty_id=None, q=None, only_active=True):
    sql = """SELECT d.*, sp.name AS specialty, sp.icon
             FROM doctors d JOIN specialties sp ON sp.id = d.specialty_id WHERE 1 = 1"""
    args = []
    if only_active:
        sql += " AND d.is_active = 1"
    if specialty_id:
        sql += " AND d.specialty_id = ?"
        args.append(specialty_id)
    if q:
        sql += " AND (d.full_name LIKE ? OR sp.name LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY sp.name, d.full_name"
    return query(sql, args)


def doctors_by_specialty_name(name, slots_per_doctor=3):
    """ЖИ ұсынған мамандықтың дәрігерлері + әрқайсысының ең жақын бос уақыттары."""
    out = []
    for d in query("""SELECT d.id, d.full_name, d.room, d.experience_years, sp.name AS specialty
                      FROM doctors d JOIN specialties sp ON sp.id = d.specialty_id
                      WHERE sp.name = ? AND d.is_active = 1 ORDER BY d.experience_years DESC""", (name,)):
        slots = [dict(s) for s in free_slots(d["id"], limit=slots_per_doctor)]
        out.append({**dict(d), "slots": slots})
    return out
