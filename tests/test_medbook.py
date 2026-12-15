"""
MedBook автоматты тесттері (pytest).
Іске қосу (medbook папкасында):   python -m pytest -v

Әр тест уақытша бос базада жүреді — негізгі medbook.db өзгермейді.
"""
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MEDBOOK_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import db                       # noqa: E402
from app import app, assistant  # noqa: E402


@pytest.fixture()
def client():
    db.init_db(app.config["DATABASE"])          # әр тестке таза демо база
    app.config.update(TESTING=True)
    with app.test_client() as c:
        yield c


def login(client, email="patient@medbook.kz", password="patient123"):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def first_free_slot(client, doctor_id=1):
    html = client.get(f"/doctors/{doctor_id}").get_data(as_text=True)
    return int(re.search(r'href="/book/(\d+)"', html).group(1))


def active_count(slot_id):
    conn = db.connect(app.config["DATABASE"])
    n = conn.execute("SELECT COUNT(*) FROM appointments WHERE slot_id = ? AND status <> 'cancelled'",
                     (slot_id,)).fetchone()[0]
    conn.close()
    return n


# ---------------------------------------------------------------- ТС-1 ---
def test_tc01_pages_open(client):
    """ТС-1. Басты бет, дәрігерлер тізімі, дәрігер беті және ЖИ беті ашылады."""
    for url in ["/", "/doctors", "/doctors/1", "/assistant", "/login", "/register"]:
        assert client.get(url).status_code == 200, url
    assert "Әлиева Гүлнар" in client.get("/doctors").get_data(as_text=True)


# ---------------------------------------------------------------- ТС-2 ---
def test_tc02_register_and_login(client):
    """ТС-2. Жаңа пациент тіркеледі, шығып, қайта кіре алады; қате құпиясөзбен кіре алмайды."""
    r = client.post("/register", data={"full_name": "Тест Пациент", "email": "test@mail.kz", "phone": "",
                                       "password": "secret1", "password2": "secret1"}, follow_redirects=True)
    assert "Тіркелу сәтті өтті" in r.get_data(as_text=True)
    client.get("/logout")
    assert "Email немесе құпиясөз қате" in login(client, "test@mail.kz", "wrong").get_data(as_text=True)
    assert "Қош келдіңіз" in login(client, "test@mail.kz", "secret1").get_data(as_text=True)


# ---------------------------------------------------------------- ТС-3 ---
def test_tc03_duplicate_email_rejected(client):
    """ТС-3. Бір email-мен екі рет тіркелуге болмайды."""
    r = client.post("/register", data={"full_name": "Екінші", "email": "patient@medbook.kz",
                                       "password": "123456", "password2": "123456"}, follow_redirects=True)
    assert "бұрын тіркелген" in r.get_data(as_text=True)


# ---------------------------------------------------------------- ТС-4 ---
def test_tc04_booking_creates_appointment(client):
    """ТС-4. Пациент бос уақытқа жазылады, жазылу кабинетте шығады, уақыт тізімнен жоғалады."""
    login(client)
    slot = first_free_slot(client)
    r = client.post(f"/book/{slot}", data={"reason": "Қызуым бар"}, follow_redirects=True)
    assert "жазылдыңыз" in r.get_data(as_text=True)
    assert active_count(slot) == 1
    assert f'href="/book/{slot}"' not in client.get("/doctors/1").get_data(as_text=True)


# ---------------------------------------------------------------- ТС-5 ---
def test_tc05_double_booking_blocked(client):
    """ТС-5. Екі пациент бір уақытқа жазыла алмайды."""
    login(client)
    slot = first_free_slot(client)
    client.post(f"/book/{slot}", data={"reason": ""})
    client.get("/logout")
    login(client, "dana@mail.kz", "patient123")
    r = client.post(f"/book/{slot}", data={"reason": ""}, follow_redirects=True)
    assert "бос емес" in r.get_data(as_text=True)
    assert active_count(slot) == 1


# ---------------------------------------------------------------- ТС-6 ---
def test_tc06_cancel_frees_slot(client):
    """ТС-6. Жазылуды болдырмаса, уақыт қайта бос болады."""
    login(client)
    slot = first_free_slot(client)
    client.post(f"/book/{slot}", data={"reason": ""})
    conn = db.connect(app.config["DATABASE"])
    appt_id = conn.execute("SELECT id FROM appointments WHERE slot_id = ? AND status = 'booked'", (slot,)).fetchone()[0]
    conn.close()
    r = client.post(f"/appointments/{appt_id}/cancel", follow_redirects=True)
    assert "болдырылмады" in r.get_data(as_text=True)
    assert active_count(slot) == 0


# ---------------------------------------------------------------- ТС-7 ---
def test_tc07_access_control(client):
    """ТС-7. Кірмеген адам кабинетке, пациент әкімші панеліне кіре алмайды."""
    assert client.get("/cabinet").status_code == 302                 # кіру бетіне бағыттайды
    login(client)
    assert client.get("/admin").status_code == 403
    assert client.get("/admin/doctors").status_code == 403


# ---------------------------------------------------------------- ТС-8 ---
def test_tc08_admin_doctor_crud(client):
    """ТС-8. Әкімші дәрігерді қосады, өзгертеді, кесте құрады және жояды (CRUD)."""
    login(client, "admin@medbook.kz", "admin123")
    r = client.post("/admin/doctors/new", data={"full_name": "Тестов Тест Тестұлы", "specialty_id": 1,
                                                 "experience_years": 3, "room": "999", "bio": "", "is_active": "on"},
                    follow_redirects=True)
    assert "Жаңа дәрігер қосылды" in r.get_data(as_text=True)
    conn = db.connect(app.config["DATABASE"])
    new_id = conn.execute("SELECT id FROM doctors WHERE room = '999'").fetchone()[0]
    conn.close()
    client.post(f"/admin/doctors/{new_id}/edit", data={"full_name": "Тестов Тест Өзгертілді", "specialty_id": 2,
                                                       "experience_years": 4, "room": "999", "is_active": "on"})
    assert "Тестов Тест Өзгертілді" in client.get("/admin/doctors").get_data(as_text=True)
    from datetime import date, timedelta
    day = (date.today() + timedelta(days=2)).isoformat()
    r = client.post("/admin/schedule", data={"doctor_id": new_id, "day": day, "start": "09:00",
                                             "end": "10:00", "step": 30}, follow_redirects=True)
    assert "2 жаңа уақыт қосылды" in r.get_data(as_text=True)
    client.post(f"/admin/doctors/{new_id}/delete", follow_redirects=True)
    assert "Тестов Тест Өзгертілді" not in client.get("/admin/doctors").get_data(as_text=True)


# ---------------------------------------------------------------- ТС-9 ---
@pytest.mark.parametrize("text, expected", [
    ("тісім қатты ауырып тұр", "Стоматолог"),
    ("жүрегім қысып, қан қысымым жоғары", "Кардиолог"),
    ("көзім қызарып, жасаурайды", "Офтальмолог"),
    ("терімде бөртпе шығып қышиды", "Дерматолог"),
    ("аяғымды бұрап алдым, ісінді", "Травматолог-ортопед"),
    ("тисим ауырады", "Стоматолог"),                       # қазақ әріптерсіз жазылса да
])
def test_tc09_ai_recommends_specialist(text, expected):
    """ТС-9. ЖИ белгілер бойынша дұрыс маманды ұсынады."""
    r = assistant.answer(text)
    assert r["intent"] == "symptom" and r["specialty"] == expected


# ---------------------------------------------------------------- ТС-10 ---
def test_tc10_ai_intents_and_emergency(client):
    """ТС-10. ЖИ сұрақтың ниетін анықтайды, шұғыл белгіде 103-ке бағыттайды, журналға жазады."""
    assert assistant.answer("жұмыс уақыты қандай")["intent"] == "working_hours"
    assert assistant.answer("қабылдау бағасы қанша")["intent"] == "price"
    urgent = assistant.answer("кеудем қатты ауырып, тыныс ала алмаймын")
    assert urgent["urgent"] and "103" in urgent["reply"]
    assert assistant.answer("asdkjh qwerty")["intent"] in ("unknown", "llm")
    data = client.post("/api/chat", json={"message": "тісім ауырады"}).get_json()
    assert data["specialty"] == "Стоматолог" and len(data["doctors"]) >= 1
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("SELECT COUNT(*) FROM ai_logs WHERE question = 'тісім ауырады'").fetchone()[0] == 1
    conn.close()


# ---------------------------------------------------------------- ТС-11 ---
def test_tc11_reschedule_appointment(client):
    """ТС-11. Пациент жазылу уақытын басқа бос уақытқа ауыстырады (өзгерту)."""
    login(client)
    conn = db.connect(app.config["DATABASE"])
    appt = conn.execute("""SELECT a.id, a.slot_id, s.doctor_id FROM appointments a JOIN slots s ON s.id = a.slot_id
                           JOIN users u ON u.id = a.patient_id
                           WHERE u.email = 'patient@medbook.kz' AND a.status = 'booked' LIMIT 1""").fetchone()
    conn.close()
    new_slot = first_free_slot(client, appt[2])
    r = client.post(f"/appointments/{appt[0]}/edit", data={"slot_id": new_slot, "reason": "Уақыт өзгерді"},
                    follow_redirects=True)
    assert "Жазылу өзгертілді" in r.get_data(as_text=True)
    assert active_count(new_slot) == 1 and active_count(appt[1]) == 0


# ---------------------------------------------------------------- ТС-12 ---
def test_tc12_model_quality():
    """ТС-12. ЖИ моделінің тексеру деректеріндегі дәлдігі 70%-дан жоғары."""
    from sklearn.model_selection import train_test_split
    from ai.assistant import load_datasets, make_pipeline
    symptoms, _ = load_datasets()
    X_tr, X_te, y_tr, y_te = train_test_split(symptoms["text"], symptoms["specialty"], test_size=0.2,
                                              random_state=42, stratify=symptoms["specialty"])
    acc = make_pipeline().fit(X_tr, y_tr).score(X_te, y_te)
    assert acc >= 0.70, acc
