"""
Интернеттегі нұсқаның кіру нүктесі (PythonAnywhere және басқа WSGI хостингтер).
Алдымен бір рет:  python setup_public.py
Компьютерде іске қосу үшін бұл файл керек емес, app.py жеткілікті.
"""
import os
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DB, KEY_FILE = BASE_DIR / "public.db", BASE_DIR / "secret_key.txt"
if not (PUBLIC_DB.exists() and KEY_FILE.exists()):
    raise RuntimeError("Алдымен python setup_public.py командасын іске қосыңыз.")

os.environ["TZ"] = "Asia/Almaty"            # хостинг сағаты UTC, ал кесте Алматы уақытымен
time.tzset()
os.environ["MEDBOOK_DB"] = str(PUBLIC_DB)
os.environ["SECRET_KEY"] = KEY_FILE.read_text().strip()
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from app import app as application  # noqa: E402

application.config.update(PUBLIC=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax")
