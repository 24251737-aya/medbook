"""
MedBook — медициналық жазылу жүйесі (MVP).
Технологиялар: Python 3 + Flask (backend), SQLite (база), HTML/CSS/JS (frontend),
scikit-learn + Pandas (ЖИ көмекшісі).

Іске қосу:   python app.py            -> http://127.0.0.1:5050
Базаны жаңарту: python app.py --reset  (бастапқы демо деректермен қайта құрады)

Модульдер:
  1. Дәрігерлер        /doctors, /doctors/<id>
  2. Қабылдау кестесі  /doctors/<id> (пациент), /admin/schedule (әкімші)
  3. Онлайн жазылу     /book/<slot_id>, /appointments/<id>/edit, /appointments/<id>/cancel
  4. Пациент кабинеті  /cabinet, /cabinet/profile
  5. ЖИ көмекшісі      /assistant, /api/chat, /api/predict
  6. Әкімші панелі     /admin/...
"""
import json
import os
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash

import db
from ai.assistant import CLINIC, MedAssistant

BASE_DIR = Path(__file__).resolve().parent

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "medbook-dev-secret-key"),
    DATABASE=os.environ.get("MEDBOOK_DB", str(BASE_DIR / "medbook.db")),
)
app.teardown_appcontext(db.close_db)
db.ensure_db(app.config["DATABASE"])
assistant = MedAssistant()          # ЖИ модельдері сервер іске қосылғанда бір рет оқытылады


# ============================================================ көмекшілер ===
MONTHS = ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде",
          "тамыз", "қыркүйек", "қазан", "қараша", "желтоқсан"]
WEEKDAYS = ["дүйсенбі", "сейсенбі", "сәрсенбі", "бейсенбі", "жұма", "сенбі", "жексенбі"]
STATUS = {"booked": ("Белсенді", "blue"), "done": ("Қабылданды", "green"),
          "cancelled": ("Болдырылмады", "gray"), "missed": ("Өтіп кетті", "amber")}


@app.template_filter("kzdate")
def kzdate(value, weekday=True):
    d = datetime.strptime(value, "%Y-%m-%d").date() if isinstance(value, str) else value
    text = f"{d.day} {MONTHS[d.month - 1]}"
    return f"{text}, {WEEKDAYS[d.weekday()]}" if weekday else text


@app.template_filter("shortdate")
def shortdate(value):
    d = datetime.strptime(value, "%Y-%m-%d").date()
    return {"day": d.day, "month": MONTHS[d.month - 1][:3], "weekday": WEEKDAYS[d.weekday()][:3]}


@app.template_global()
def initials(name):
    """«Әлиева Гүлнар» -> «ӘГ» (дәрігер аватары үшін)."""
    parts = (name or "").split()
    return "".join(p[0] for p in parts[:2]).upper()


def appointment_status(a):
    """booked болып, бірақ уақыты өтіп кетсе — «Өтіп кетті» деп көрсетеміз."""
    key = a["status"]
    if key == "booked" and not db.is_future(a["slot_date"], a["slot_time"]):
        key = "missed"
    return {"key": key, "label": STATUS[key][0], "color": STATUS[key][1]}


@app.before_request
def load_user():
    uid = session.get("user_id")
    g.user = db.query("SELECT * FROM users WHERE id = ?", (uid,), one=True) if uid else None


@app.context_processor
def inject_globals():
    return {"user": g.get("user"), "clinic": CLINIC, "appointment_status": appointment_status}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Алдымен жүйеге кіріңіз.", "info")
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def safe_next(target):
    return target if target and target.startswith("/") and not target.startswith("//") else None


# ================================================== 1. Басты бет, дәрігерлер ===
@app.route("/")
def index():
    specialties = db.query("""SELECT sp.*, COUNT(d.id) AS doctors FROM specialties sp
                              LEFT JOIN doctors d ON d.specialty_id = sp.id AND d.is_active = 1
                              GROUP BY sp.id ORDER BY sp.id""")
    stats = {
        "doctors": db.query("SELECT COUNT(*) c FROM doctors WHERE is_active = 1", one=True)["c"],
        "specialties": len(specialties),
        "free": db.query("""SELECT COUNT(*) c FROM slots s WHERE s.slot_date > ? AND NOT EXISTS
                            (SELECT 1 FROM appointments a WHERE a.slot_id = s.id AND a.status <> 'cancelled')""",
                         (date.today().isoformat(),), one=True)["c"],
    }
    return render_template("index.html", specialties=specialties, stats=stats)


@app.route("/doctors")
def doctors():
    specialty_id = request.args.get("specialty", type=int)
    q = request.args.get("q", "").strip()
    items = []
    for d in db.doctors_list(specialty_id, q):
        nxt = db.free_slots(d["id"], limit=1)
        items.append({"d": d, "next": nxt[0] if nxt else None})
    specialties = db.query("SELECT * FROM specialties ORDER BY name")
    return render_template("doctors.html", items=items, specialties=specialties,
                           specialty_id=specialty_id, q=q)


@app.route("/doctors/<int:doctor_id>")
def doctor(doctor_id):
    d = db.query("""SELECT d.*, sp.name AS specialty, sp.icon FROM doctors d
                    JOIN specialties sp ON sp.id = d.specialty_id WHERE d.id = ?""", (doctor_id,), one=True)
    if d is None or (not d["is_active"] and not (g.user and g.user["role"] == "admin")):
        abort(404)
    slots = db.free_slots(doctor_id)
    days = {}
    for s in slots:
        days.setdefault(s["slot_date"], []).append(s)
    selected = request.args.get("date")
    if selected not in days:
        selected = next(iter(days), None)
    return render_template("doctor.html", d=d, days=days, selected=selected)


# ======================================================= 3. Онлайн жазылу ===
@app.route("/book/<int:slot_id>", methods=["GET", "POST"])
@login_required
def book(slot_id):
    if g.user["role"] != "patient":
        flash("Әкімші аккаунтымен жазылуға болмайды. Пациент ретінде кіріңіз.", "error")
        return redirect(url_for("admin_dashboard"))
    slot = db.slot_info(slot_id)
    if slot is None or not slot["is_active"]:
        abort(404)
    if not db.is_future(slot["slot_date"], slot["slot_time"]):
        flash("Бұл уақыт өтіп кеткен. Басқа уақытты таңдаңыз.", "error")
        return redirect(url_for("doctor", doctor_id=slot["doctor_id"]))
    if slot["taken"]:
        flash("Бұл уақыт бос емес. Басқа уақытты таңдаңыз.", "error")
        return redirect(url_for("doctor", doctor_id=slot["doctor_id"]))

    if request.method == "POST":
        reason = request.form.get("reason", "").strip()[:500]
        clash = db.query("""SELECT 1 FROM v_appointments WHERE patient_id = ? AND status = 'booked'
                            AND slot_date = ? AND slot_time = ?""",
                         (g.user["id"], slot["slot_date"], slot["slot_time"]), one=True)
        if clash:
            flash("Сізде дәл осы уақытта басқа жазылу бар.", "error")
            return redirect(url_for("doctor", doctor_id=slot["doctor_id"]))
        try:
            conn = db.get_db()
            conn.execute("INSERT INTO appointments (patient_id, slot_id, reason) VALUES (?, ?, ?)",
                         (g.user["id"], slot_id, reason))
            conn.commit()
        except sqlite3.IntegrityError:        # ux_slot_active индексі екі жазылуға жол бермейді
            flash("Кешіріңіз, бұл уақытты біреу жаңа ғана алып қойды.", "error")
            return redirect(url_for("doctor", doctor_id=slot["doctor_id"]))
        flash(f"Сіз {slot['doctor_name']} дәрігеріне {kzdate(slot['slot_date'])}, "
              f"{slot['slot_time']} уақытына жазылдыңыз ✅", "success")
        return redirect(url_for("cabinet"))
    return render_template("book.html", slot=slot, reason=request.args.get("reason", ""))


def own_appointment(appt_id):
    a = db.query("SELECT * FROM v_appointments WHERE id = ?", (appt_id,), one=True)
    if a is None:
        abort(404)
    if g.user["role"] != "admin" and a["patient_id"] != g.user["id"]:
        abort(403)
    return a


@app.route("/appointments/<int:appt_id>/cancel", methods=["POST"])
@login_required
def cancel_appointment(appt_id):
    a = own_appointment(appt_id)
    if a["status"] != "booked":
        flash("Бұл жазылуды болдырмау мүмкін емес.", "error")
    else:
        conn = db.get_db()
        conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appt_id,))
        conn.commit()
        flash("Жазылу болдырылмады. Уақыт басқа пациенттерге ашылды.", "success")
    return redirect(request.form.get("back") or url_for("cabinet"))


@app.route("/appointments/<int:appt_id>/edit", methods=["GET", "POST"])
@login_required
def edit_appointment(appt_id):
    a = own_appointment(appt_id)
    if a["status"] != "booked" or not db.is_future(a["slot_date"], a["slot_time"]):
        flash("Тек алдағы белсенді жазылуды өзгертуге болады.", "error")
        return redirect(url_for("cabinet"))
    options = [s for s in db.free_slots(a["doctor_id"], limit=60)]
    if request.method == "POST":
        new_slot = request.form.get("slot_id", type=int) or a["slot_id"]
        reason = request.form.get("reason", "").strip()[:500]
        if new_slot != a["slot_id"] and new_slot not in {s["id"] for s in options}:
            flash("Таңдалған уақыт бос емес.", "error")
            return redirect(url_for("edit_appointment", appt_id=appt_id))
        try:
            conn = db.get_db()
            conn.execute("UPDATE appointments SET slot_id = ?, reason = ? WHERE id = ?",
                         (new_slot, reason, appt_id))
            conn.commit()
        except sqlite3.IntegrityError:
            flash("Бұл уақытты біреу алып қойды, басқасын таңдаңыз.", "error")
            return redirect(url_for("edit_appointment", appt_id=appt_id))
        flash("Жазылу өзгертілді ✅", "success")
        return redirect(url_for("cabinet"))
    return render_template("appointment_edit.html", a=a, options=options)


# ===================================================== 4. Пациент кабинеті ===
@app.route("/cabinet")
@login_required
def cabinet():
    if g.user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    rows = db.query("SELECT * FROM v_appointments WHERE patient_id = ? ORDER BY slot_date, slot_time",
                    (g.user["id"],))
    upcoming = [a for a in rows if a["status"] == "booked" and db.is_future(a["slot_date"], a["slot_time"])]
    upcoming_ids = {a["id"] for a in upcoming}
    history = [a for a in reversed(rows) if a["id"] not in upcoming_ids]
    return render_template("cabinet.html", upcoming=upcoming, history=history)


@app.route("/cabinet/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        f = request.form
        full_name = f.get("full_name", "").strip()
        phone = f.get("phone", "").strip()
        iin = f.get("iin", "").strip() or None
        birth = f.get("birth_date", "").strip() or None
        new_pwd = f.get("new_password", "")
        errors = []
        if len(full_name) < 3:
            errors.append("Аты-жөніңізді толық жазыңыз.")
        if iin and not re.fullmatch(r"\d{12}", iin):
            errors.append("ЖСН 12 саннан тұруы керек.")
        if iin and db.query("SELECT 1 FROM users WHERE iin = ? AND id <> ?", (iin, g.user["id"]), one=True):
            errors.append("Бұл ЖСН басқа пайдаланушыда тіркелген.")
        if new_pwd and len(new_pwd) < 6:
            errors.append("Жаңа құпиясөз кемінде 6 таңба болуы керек.")
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            conn = db.get_db()
            conn.execute("UPDATE users SET full_name = ?, phone = ?, iin = ?, birth_date = ? WHERE id = ?",
                         (full_name, phone, iin, birth, g.user["id"]))
            if new_pwd:
                conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                             (db.hash_password(new_pwd), g.user["id"]))
            conn.commit()
            flash("Профиль сақталды ✅", "success")
            return redirect(url_for("profile"))
    return render_template("profile.html")


# ============================================================ тіркелу/кіру ===
@app.route("/register", methods=["GET", "POST"])
def register():
    form = request.form
    if request.method == "POST":
        full_name = form.get("full_name", "").strip()
        email = form.get("email", "").strip().lower()
        phone = form.get("phone", "").strip()
        pwd, pwd2 = form.get("password", ""), form.get("password2", "")
        errors = []
        if len(full_name) < 3:
            errors.append("Аты-жөніңізді толық жазыңыз.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            errors.append("Email дұрыс емес.")
        elif db.query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
            errors.append("Бұл email бұрын тіркелген. Кіріп көріңіз.")
        if len(pwd) < 6:
            errors.append("Құпиясөз кемінде 6 таңба болуы керек.")
        if pwd != pwd2:
            errors.append("Құпиясөздер сәйкес емес.")
        if not errors:
            conn = db.get_db()
            cur = conn.execute("INSERT INTO users (full_name, email, phone, password_hash) VALUES (?, ?, ?, ?)",
                               (full_name, email, phone, db.hash_password(pwd)))
            conn.commit()
            session.clear()
            session["user_id"] = cur.lastrowid
            flash("Тіркелу сәтті өтті! Енді дәрігерге жазыла аласыз.", "success")
            return redirect(safe_next(request.args.get("next")) or url_for("doctors"))
        for e in errors:
            flash(e, "error")
    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = db.query("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Қош келдіңіз, {user['full_name']}!", "success")
            default = url_for("admin_dashboard") if user["role"] == "admin" else url_for("cabinet")
            return redirect(safe_next(request.args.get("next")) or default)
        flash("Email немесе құпиясөз қате.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Жүйеден шықтыңыз.", "info")
    return redirect(url_for("index"))


# ======================================================= 5. ЖИ көмекшісі ===
@app.route("/assistant")
def assistant_page():
    return render_template("assistant.html")


@app.route("/api/chat", methods=["POST"])
def api_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()[:500]
    result = assistant.answer(message)
    if result["intent"] == "doctors_list":
        rows = db.query("""SELECT sp.icon, sp.name, COUNT(d.id) c FROM specialties sp
                           JOIN doctors d ON d.specialty_id = sp.id AND d.is_active = 1
                           GROUP BY sp.id ORDER BY sp.name""")
        result["reply"] = "Бізде мына мамандар қабылдайды:\n" + "\n".join(
            f"{r['icon']} {r['name']} — {r['c']} дәрігер" for r in rows)
    result["doctors"] = db.doctors_by_specialty_name(result["specialty"]) if result["specialty"] else []
    if message:
        conn = db.get_db()
        conn.execute("INSERT INTO ai_logs (user_id, question, intent, specialty, confidence) VALUES (?, ?, ?, ?, ?)",
                     (g.user["id"] if g.user else None, message, result["intent"],
                      result["specialty"], result["confidence"]))
        conn.commit()
    return jsonify(result)


@app.route("/api/predict", methods=["POST"])
def api_predict():
    """Жазылу бетінде: себеп мәтіні бойынша маманды болжау (top-3)."""
    text = ((request.get_json(silent=True) or {}).get("text") or "").strip()[:500]
    if not text:
        return jsonify({"top": [], "urgent": False})
    top = assistant.predict_specialty(text)
    return jsonify({"top": [{"specialty": s, "confidence": round(p, 3)} for s, p in top],
                    "urgent": assistant.is_emergency(text)})


# ======================================================== 6. Әкімші панелі ===
def load_metrics():
    p = BASE_DIR / "ai" / "metrics.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


@app.route("/admin")
@admin_required
def admin_dashboard():
    today = date.today().isoformat()
    counts = {
        "doctors": db.query("SELECT COUNT(*) c FROM doctors WHERE is_active = 1", one=True)["c"],
        "patients": db.query("SELECT COUNT(*) c FROM users WHERE role = 'patient'", one=True)["c"],
        "upcoming": db.query("SELECT COUNT(*) c FROM v_appointments WHERE status = 'booked' AND slot_date >= ?",
                             (today,), one=True)["c"],
        "ai": db.query("SELECT COUNT(*) c FROM ai_logs", one=True)["c"],
    }
    by_spec = db.query("""SELECT specialty, specialty_icon AS icon, COUNT(*) c FROM v_appointments
                          WHERE status <> 'cancelled' GROUP BY specialty ORDER BY c DESC""")
    week = []
    for i in range(7):
        d = (date.today() + timedelta(days=i)).isoformat()
        c = db.query("SELECT COUNT(*) c FROM v_appointments WHERE status = 'booked' AND slot_date = ?",
                     (d,), one=True)["c"]
        week.append({"date": d, "c": c})
    ai_specs = db.query("""SELECT specialty, COUNT(*) c FROM ai_logs WHERE specialty IS NOT NULL
                           GROUP BY specialty ORDER BY c DESC LIMIT 5""")
    logs = db.query("SELECT * FROM ai_logs ORDER BY id DESC LIMIT 8")
    return render_template("admin/dashboard.html", counts=counts, by_spec=by_spec, week=week,
                           ai_specs=ai_specs, logs=logs, metrics=load_metrics())


@app.route("/admin/doctors")
@admin_required
def admin_doctors():
    rows = db.query("""SELECT d.*, sp.name AS specialty, sp.icon,
                         (SELECT COUNT(*) FROM v_appointments v WHERE v.doctor_id = d.id
                          AND v.status = 'booked' AND v.slot_date >= date('now','localtime')) AS upcoming
                       FROM doctors d JOIN specialties sp ON sp.id = d.specialty_id
                       ORDER BY d.is_active DESC, sp.name, d.full_name""")
    return render_template("admin/doctors.html", rows=rows)


def doctor_form_data():
    f = request.form
    data = {"full_name": f.get("full_name", "").strip(),
            "specialty_id": f.get("specialty_id", type=int),
            "experience_years": f.get("experience_years", type=int),
            "room": f.get("room", "").strip(), "bio": f.get("bio", "").strip(),
            "is_active": 1 if f.get("is_active") else 0}
    errors = []
    if len(data["full_name"]) < 5:
        errors.append("Дәрігердің аты-жөнін толық жазыңыз.")
    if not data["specialty_id"] or not db.query("SELECT 1 FROM specialties WHERE id = ?",
                                                (data["specialty_id"],), one=True):
        errors.append("Мамандықты таңдаңыз.")
    if data["experience_years"] is None or not 0 <= data["experience_years"] <= 60:
        errors.append("Тәжірибе 0–60 жыл аралығында болуы керек.")
    return data, errors


@app.route("/admin/doctors/new", methods=["GET", "POST"])
@app.route("/admin/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_doctor_form(doctor_id=None):
    d = db.query("SELECT * FROM doctors WHERE id = ?", (doctor_id,), one=True) if doctor_id else None
    if doctor_id and d is None:
        abort(404)
    if request.method == "POST":
        data, errors = doctor_form_data()
        if not errors:
            conn = db.get_db()
            if d:
                conn.execute("""UPDATE doctors SET full_name = ?, specialty_id = ?, experience_years = ?,
                                room = ?, bio = ?, is_active = ? WHERE id = ?""",
                             (*data.values(), doctor_id))
                flash("Дәрігер мәліметтері жаңартылды ✅", "success")
            else:
                cur = conn.execute("""INSERT INTO doctors (full_name, specialty_id, experience_years, room, bio, is_active)
                                      VALUES (?, ?, ?, ?, ?, ?)""", tuple(data.values()))
                doctor_id = cur.lastrowid
                flash("Жаңа дәрігер қосылды ✅ Енді оған қабылдау кестесін қосыңыз.", "success")
            conn.commit()
            return redirect(url_for("admin_schedule", doctor_id=doctor_id))
        for e in errors:
            flash(e, "error")
        d = {**(dict(d) if d else {}), **data}
    specialties = db.query("SELECT * FROM specialties ORDER BY name")
    return render_template("admin/doctor_form.html", d=d, specialties=specialties, editing=bool(doctor_id))


@app.route("/admin/doctors/<int:doctor_id>/delete", methods=["POST"])
@admin_required
def admin_doctor_delete(doctor_id):
    busy = db.query("""SELECT COUNT(*) c FROM v_appointments WHERE doctor_id = ? AND status = 'booked'
                       AND slot_date >= date('now','localtime')""", (doctor_id,), one=True)["c"]
    if busy:
        flash(f"Бұл дәрігерде {busy} белсенді жазылу бар. Алдымен оларды болдырмаңыз "
              "немесе дәрігерді «белсенді емес» етіңіз.", "error")
    else:
        conn = db.get_db()
        conn.execute("DELETE FROM doctors WHERE id = ?", (doctor_id,))
        conn.commit()
        flash("Дәрігер жойылды.", "success")
    return redirect(url_for("admin_doctors"))


@app.route("/admin/schedule", methods=["GET", "POST"])
@admin_required
def admin_schedule():
    doctors_ = db.doctors_list(only_active=False)
    doctor_id = request.values.get("doctor_id", type=int) or (doctors_[0]["id"] if doctors_ else None)
    if request.method == "POST":
        day = request.form.get("day", "")
        start, end = request.form.get("start", "09:00"), request.form.get("end", "13:00")
        step = request.form.get("step", type=int) or 30
        try:
            d = datetime.strptime(day, "%Y-%m-%d").date()
            times = db.day_times(start, end, step)
        except ValueError:
            d, times = None, []
        if d is None or d < date.today() or not times or step not in (15, 20, 30, 60):
            flash("Күн мен уақытты дұрыс толтырыңыз (өткен күнге кесте қосуға болмайды).", "error")
        else:
            conn = db.get_db()
            added = 0
            for t in times:
                added += conn.execute("INSERT OR IGNORE INTO slots (doctor_id, slot_date, slot_time) VALUES (?, ?, ?)",
                                      (doctor_id, d.isoformat(), t)).rowcount
            conn.commit()
            flash(f"{kzdate(d.isoformat())}: {added} жаңа уақыт қосылды ✅", "success")
        return redirect(url_for("admin_schedule", doctor_id=doctor_id))
    rows = db.query("""SELECT s.*, v.patient_name, v.status, v.id AS appt_id FROM slots s
                       LEFT JOIN v_appointments v ON v.slot_id = s.id AND v.status <> 'cancelled'
                       WHERE s.doctor_id = ? AND s.slot_date >= ? ORDER BY s.slot_date, s.slot_time""",
                    (doctor_id, date.today().isoformat()))
    days = {}
    for r in rows:
        days.setdefault(r["slot_date"], []).append(r)
    return render_template("admin/schedule.html", doctors=doctors_, doctor_id=doctor_id, days=days,
                           tomorrow=(date.today() + timedelta(days=1)).isoformat())


@app.route("/admin/slots/<int:slot_id>/delete", methods=["POST"])
@admin_required
def admin_slot_delete(slot_id):
    s = db.slot_info(slot_id)
    if s is None:
        abort(404)
    if s["taken"]:
        flash("Бұл уақытқа пациент жазылған, алдымен жазылуды болдырмаңыз.", "error")
    else:
        conn = db.get_db()
        conn.execute("DELETE FROM slots WHERE id = ?", (slot_id,))
        conn.commit()
        flash(f"{s['slot_time']} уақыты кестеден алынды.", "success")
    return redirect(url_for("admin_schedule", doctor_id=s["doctor_id"]))


@app.route("/admin/appointments")
@admin_required
def admin_appointments():
    status = request.args.get("status", "")
    day = request.args.get("day", "")
    sql, args = "SELECT * FROM v_appointments WHERE 1 = 1", []
    if status in STATUS:
        sql += " AND status = ?"
        args.append(status)
    if day:
        sql += " AND slot_date = ?"
        args.append(day)
    rows = db.query(sql + " ORDER BY slot_date DESC, slot_time DESC", args)
    return render_template("admin/appointments.html", rows=rows, status=status, day=day)


@app.route("/admin/appointments/<int:appt_id>/status", methods=["POST"])
@admin_required
def admin_appointment_status(appt_id):
    new = request.form.get("status")
    if new not in ("booked", "done", "cancelled"):
        abort(400)
    conn = db.get_db()
    try:
        conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (new, appt_id))
        conn.commit()
        flash("Мәртебе өзгертілді ✅", "success")
    except sqlite3.IntegrityError:
        flash("Бұл уақытқа басқа пациент жазылып қойған, қайта белсендіру мүмкін емес.", "error")
    return redirect(request.form.get("back") or url_for("admin_appointments"))


@app.route("/admin/patients")
@admin_required
def admin_patients():
    rows = db.query("""SELECT u.*, COUNT(a.id) AS total,
                              SUM(a.status = 'booked') AS active
                       FROM users u LEFT JOIN appointments a ON a.patient_id = u.id
                       WHERE u.role = 'patient' GROUP BY u.id ORDER BY u.created_at DESC""")
    return render_template("admin/patients.html", rows=rows)


# ================================================================ қателер ===
@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, text="Бұл бетке кіруге рұқсатыңыз жоқ."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, text="Бет табылмады."), 404


if __name__ == "__main__":
    if "--reset" in sys.argv:
        db.init_db(app.config["DATABASE"])
        print("База бастапқы демо деректермен қайта құрылды.")
    port = int(os.environ.get("PORT", 5050))
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, debug=False)
