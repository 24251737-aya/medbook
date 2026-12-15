#!/bin/bash
# MedBook-ті Mac-та екі рет басып іске қосу.
# Бірінші рет кітапханаларды орнатады (интернет керек, 1–3 минут).
cd "$(dirname "$0")"
# Сайт бұрыннан қосулы тұрса, екінші рет қоспай, браузерді ғана ашамыз.
if curl -s -o /dev/null --max-time 2 http://127.0.0.1:5050/; then
  if [ "$1" = "--reset" ]; then
    echo "Сайт қосулы тұр. Алдымен оның терезесінде Ctrl + C басып тоқтатыңыз, содан кейін осы файлды қайта ашыңыз."
    read; exit 1
  fi
  echo "Сайт қосулы тұр, браузерді ашамын."
  open "http://127.0.0.1:5050"; exit 0
fi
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
