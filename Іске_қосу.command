#!/bin/bash
# MedBook-ті Mac-та екі рет басып іске қосу.
# Бірінші рет кітапханаларды орнатады (интернет керек, 1–3 минут).
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "Виртуалды орта құрылып жатыр..."
  python3 -m venv .venv || { echo "Python 3 табылмады. python.org сайтынан орнатыңыз."; read; exit 1; }
  ./.venv/bin/pip install --upgrade pip -q
  ./.venv/bin/pip install -r requirements.txt -q || { echo "Кітапханаларды орнату сәтсіз аяқталды."; read; exit 1; }
fi
echo ""
echo "MedBook іске қосылуда:  http://127.0.0.1:5050"
echo "Тоқтату үшін: Ctrl + C"
( sleep 3; open "http://127.0.0.1:5050" ) &
./.venv/bin/python app.py "$@"
