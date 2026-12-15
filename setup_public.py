"""
Сайтты интернетке шығаруға дайындау. Хостингте бір рет іске қосылады:
    python setup_public.py

Не істейді:
  1. әкімшіге жаңа құпиясөз сұрайды (admin123 бәріне белгілі, интернетте қолдануға болмайды);
  2. public.db базасын демо деректермен құрады;
  3. сессияларға арналған кездейсоқ кілтті secret_key.txt файлына жазады.
Екі файл да GitHub-қа жүктелмейді (.gitignore).
"""
import getpass
import os
import secrets
import sys
import time
from pathlib import Path

os.environ["TZ"] = "Asia/Almaty"
time.tzset()

import db  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DB, KEY_FILE = BASE_DIR / "public.db", BASE_DIR / "secret_key.txt"


def main():
    if PUBLIC_DB.exists() and input("public.db бар. Өшіріп, жаңадан құрайын ба? (иә/жоқ): ").strip().lower() != "иә":
        sys.exit("Ештеңе өзгерген жоқ.")
    print("Әкімшінің жаңа құпиясөзін ойлап тап. Жазғанда экранда көрінбейді, бұл қалыпты жағдай.")
    while True:
        pwd = getpass.getpass("Жаңа құпиясөз (кемінде 10 таңба): ")
        if len(pwd) < 10 or pwd == "admin123":
            print("Тым қысқа, қайта жаз.")
        elif pwd != getpass.getpass("Қайтала: "):
            print("Екеуі бірдей емес, қайта жаз.")
        else:
            break
    tmp = BASE_DIR / "public.db.tmp"
    db.init_db(tmp)
    conn = db.connect(tmp)
    conn.execute("UPDATE users SET password_hash = ? WHERE role = 'admin'", (db.hash_password(pwd),))
    conn.commit()
    conn.close()
    os.replace(tmp, PUBLIC_DB)
    KEY_FILE.write_text(secrets.token_hex(32))
    KEY_FILE.chmod(0o600)
    print("Дайын. Енді хостингтің Web бетінде Reload бас.")


if __name__ == "__main__":
    main()
