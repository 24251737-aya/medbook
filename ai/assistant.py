"""
MedBook — ақпараттық ЖИ көмекшісі.

Көмекші үш деңгейден тұрады (гибридті ЖИ):
  1) Ережелер (сарапшылық жүйе, IF-THEN): шұғыл белгілерді тауып, 103-ке жібереді.
  2) Машиналық оқыту (scikit-learn):
       • intent_model    — пайдаланушы НЕ сұрап тұрғанын анықтайды
                           (сәлемдесу, жұмыс уақыты, баға, белгілер, ...);
       • specialty_model — белгілерге қарап, қай МАМАНҒА бару керегін болжайды.
     Екеуі де: TF-IDF (таңбалық n-граммалар) + Логистикалық регрессия.
  3) (Міндетті емес) LLM: GEMINI_API_KEY берілсе, модель түсінбеген
     жалпы сұрақтарға Gemini жауап береді («Рөл–Контекст–Тапсырма–Формат» промпты).

Маңызды: ЖИ диагноз қоймайды, тек бағыт береді.
"""
import os
import re
import warnings
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

DATA_DIR = Path(__file__).resolve().parent / "data"

# scikit-learn 1.10+ «C» параметрінің атын өзгертуді жоспарлап, ескерту шығарады.
# Жұмысқа әсері жоқ, сондықтан терминалды ластамау үшін жасырамыз.
warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")

# Қазақ әріптерін орыс әріптеріне келтіреміз: пайдаланушы «тисим ауырады»
# деп орыс пернетақтасымен жазса да, модель «тісім ауырады» деп түсінеді.
KZ_TO_RU = str.maketrans("әіңғүұқөһё", "аингуукохе")


def normalize(text):
    """Мәтінді алдын ала өңдеу: кіші әріп, қазақ әріптерін біріздендіру, тыныс белгілерін алу."""
    text = str(text).lower().translate(KZ_TO_RU)
    text = re.sub(r"[^a-zа-я0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def make_pipeline():
    """Мәтін -> сандар (TF-IDF) -> жіктеуіш (Logistic Regression)."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(preprocessor=normalize, analyzer="char_wb",
                                  ngram_range=(2, 5), sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=3000, C=10, class_weight="balanced")),
    ])


def load_datasets():
    """CSV деректерін Pandas арқылы жүктейміз."""
    symptoms = pd.read_csv(DATA_DIR / "symptoms.csv")           # text, specialty
    intents = pd.read_csv(DATA_DIR / "intents.csv")             # text, intent
    # Белгілер сипатталған барлық мәтін — «symptom» деген ниетке жатады
    symptom_rows = pd.DataFrame({"text": symptoms["text"], "intent": "symptom"})
    intents_full = pd.concat([intents, symptom_rows], ignore_index=True)
    return symptoms, intents_full


# ---------------------------------------------------------------- ережелер ---
EMERGENCY_PHRASES = [
    "есінен танды", "есінен тану", "есін жоғалт", "тыныс ала алмай", "дем ала алмай",
    "тұншығып", "қан тоқтамай", "қатты қан кет", "инсульт", "инфаркт",
    "бетім қисайып", "сөйлей алмай", "құрысып", "кеудем қатты ауыр",
    "кеуде қатты ауыр", "қызуым 40", "өзіме қол жұмса",
    "потерял сознание", "не могу дышать", "задыхаюсь", "сильное кровотечение", "судорог",
]
EMERGENCY = [normalize(p) for p in EMERGENCY_PHRASES]

# Пайдаланушы маманды атымен жазса (мысалы «кардиологқа жазылғым келеді»)
SPECIALTY_KEYWORDS = {
    "терапевт": "Терапевт", "кардиолог": "Кардиолог", "невролог": "Невролог",
    "невропатолог": "Невролог", "лор": "Оториноларинголог (ЛОР)",
    "отоларинголог": "Оториноларинголог (ЛОР)", "оториноларинголог": "Оториноларинголог (ЛОР)",
    "офтальмолог": "Офтальмолог", "окулист": "Офтальмолог", "дерматолог": "Дерматолог",
    "гастроэнтеролог": "Гастроэнтеролог", "стоматолог": "Стоматолог",
    "тіс дәрігер": "Стоматолог", "травматолог": "Травматолог-ортопед",
    "ортопед": "Травматолог-ортопед", "эндокринолог": "Эндокринолог",
}
SPECIALTY_KEYWORDS = {normalize(k): v for k, v in SPECIALTY_KEYWORDS.items()}

CLINIC = {
    "name": "MedBook емханасы",
    "address": "Алматы қ., Медицина көшесі, 1 (демо мекенжай)",
    "phone": "+7 (727) 000-00-00",
    "email": "info@medbook.kz",
    "hours": "Дүйсенбі–сенбі 08:00–20:00, жексенбі – демалыс",
}

ANSWERS = {
    "greeting": "Сәлеметсіз бе! Мен MedBook ЖИ көмекшісімін 🤖\n"
                "Белгілеріңізді жазыңыз (мысалы: «тісім ауырады»), мен қай маманға бару "
                "керегін ұсынып, бос уақыттарын көрсетемін.",
    "thanks": "Әрқашан көмектесуге дайынмын! Денсаулығыңыз мықты болсын 🌿",
    "booking_howto": "Жазылу өте оңай:\n1) «Дәрігерлер» бетінен маманды таңдаңыз;\n"
                     "2) Ыңғайлы күн мен бос уақытты басыңыз;\n"
                     "3) Жүйеге кіріп, «Жазылуды растау» түймесін басыңыз.\n"
                     "Немесе маған белгілеріңізді жазыңыз — дәрігерді өзім ұсынамын.",
    "cancel_howto": "«Жеке кабинет» → «Алдағы жазылулар» бөліміне өтіңіз. "
                    "Әр жазылудың жанында «Өзгерту» (басқа уақытқа ауыстыру) және "
                    "«Болдырмау» түймелері бар. Болдырылмаған уақыт басқа пациенттерге ашылады.",
    "working_hours": f"Емхананың жұмыс уақыты: {CLINIC['hours']}.\n"
                     "Әр дәрігердің нақты қабылдау уақыты оның бетіндегі кестеде көрсетілген.",
    "contacts": f"📍 {CLINIC['address']}\n📞 {CLINIC['phone']}\n✉️ {CLINIC['email']}",
    "price": "МӘМС (ОСМС) бойынша сақтандырылған пациенттер үшін жолдамамен қабылдау — тегін.\n"
             "Ақылы бастапқы консультация — 5 000 ₸, қайталама — 3 500 ₸ (MVP-дағы демо баға).",
    "documents": "Қабылдауға жеке куәлікті (ЖСН) алыңыз. Бар болса — жолдама мен бұрынғы "
                 "анализ нәтижелері. Қан анализі аш қарынға тапсырылады.",
    "about_ai": "Мен — машиналық оқыту арқылы үйретілген ақпараттық көмекшімін. "
                "Сұрағыңыздың мағынасын (ниетін) анықтаймын, белгілер бойынша маман ұсынамын "
                "және емхана туралы ақпарат беремін. Мен диагноз қоймаймын және дәрі "
                "тағайындамаймын — шешімді тек дәрігер қабылдайды.",
}

DISCLAIMER = "⚠️ Бұл диагноз емес, тек бағыт. Нақты қорытындыны дәрігер береді."

INTENT_THRESHOLD = 0.50      # ниет ықтималдығы бұдан төмен болса — көмекші сенімсіз
SPECIALTY_THRESHOLD = 0.30   # маман ықтималдығының ең төменгі шегі

LLM_PROMPT = (
    "Рөл: Сен MedBook емханасының ақпараттық ЖИ көмекшісісің.\n"
    "Контекст: Пациент емхана сайтында сұрақ қойды. Сен дәрігер емессің: диагноз қоймайсың, "
    "дәрі тағайындамайсың. Емханада мына мамандар бар: {specialties}.\n"
    "Тапсырма: Сұраққа қысқа, жалпы ақпараттық жауап бер және қажет болса қай маманға "
    "жазылу керегін айт.\n"
    "Формат: қазақ тілінде, 3–4 қысқа сөйлем, күрделі терминдерсіз.\n"
    "Сұрақ: {question}"
)


class MedAssistant:
    def __init__(self):
        symptoms, intents = load_datasets()
        self.specialty_model = make_pipeline().fit(symptoms["text"], symptoms["specialty"])
        self.intent_model = make_pipeline().fit(intents["text"], intents["intent"])
        self.specialties = sorted(symptoms["specialty"].unique())

    # -- көмекші функциялар --
    @staticmethod
    def _top(model, text, n=3):
        proba = model.predict_proba([text])[0]
        pairs = sorted(zip(model.classes_, proba), key=lambda p: p[1], reverse=True)
        return [(label, float(p)) for label, p in pairs[:n]]

    def predict_specialty(self, text):
        """Белгілер бойынша маман: [(маман, ықтималдық), ...]"""
        return self._top(self.specialty_model, text)

    def predict_intent(self, text):
        return self._top(self.intent_model, text, n=1)[0]

    @staticmethod
    def is_emergency(text):
        t = normalize(text)
        return any(p in t for p in EMERGENCY)

    @staticmethod
    def mentioned_specialty(text):
        t = " " + normalize(text) + " "
        for key, name in SPECIALTY_KEYWORDS.items():
            if re.search(r"\b" + re.escape(key), t):
                return name
        return None

    # -- негізгі әдіс --
    def answer(self, text):
        """Сұраққа жауап: dict(reply, intent, specialty, confidence, alternatives, urgent)."""
        text = (text or "").strip()
        result = {"reply": "", "intent": "unknown", "specialty": None,
                  "confidence": 0.0, "alternatives": [], "urgent": False}
        if not text:
            result["reply"] = "Сұрағыңызды немесе белгілеріңізді жазыңыз."
            return result

        # 1) Ереже: шұғыл жағдай
        if self.is_emergency(text):
            result.update(intent="emergency", urgent=True, confidence=1.0)
            result["reply"] = ("🚨 Сіз сипаттаған белгілер ӨМІРГЕ ҚАУІПТІ болуы мүмкін!\n"
                               "Дереу 103 (жедел жәрдем) немесе 112 нөміріне қоңырау шалыңыз. "
                               "Онлайн жазылуды күтпеңіз.")
            return result

        # 2) Маман атымен аталды ма?
        named = self.mentioned_specialty(text)
        if named:
            result.update(intent="symptom", specialty=named, confidence=1.0)
            result["reply"] = f"«{named}» мамандарының ең жақын бос уақыттары төменде 👇"
            return result

        # 3) ML: ниетті анықтау
        intent, p_intent = self.predict_intent(text)
        top = self.predict_specialty(text)
        spec, p_spec = top[0]

        if intent == "symptom" and p_intent >= 0.40 and p_spec >= SPECIALTY_THRESHOLD:
            result.update(intent="symptom", specialty=spec, confidence=round(p_spec, 3),
                          alternatives=[{"specialty": s, "confidence": round(p, 3)}
                                        for s, p in top[1:] if p >= 0.10])
            result["reply"] = (f"Сипаттамаңыз бойынша «{spec}» маманына көрінуді ұсынамын "
                               f"(модельдің сенімділігі {round(p_spec * 100)}%).\n{DISCLAIMER}")
            return result

        if intent != "symptom" and p_intent >= INTENT_THRESHOLD:
            result.update(intent=intent, confidence=round(p_intent, 3))
            result["reply"] = ANSWERS.get(intent, "")      # doctors_list-ті app.py толтырады
            return result

        # 4) Сенімсіз: LLM (бар болса) немесе нақтылауды сұрау
        llm = ask_llm(text, self.specialties)
        if llm:
            result.update(intent="llm", confidence=round(max(p_intent, p_spec), 3))
            result["reply"] = llm + "\n" + DISCLAIMER
            return result
        result.update(intent="unknown", confidence=round(max(p_intent, p_spec), 3))
        result["reply"] = ("Кешіріңіз, сұрағыңызды нақты түсінбедім 🤔\n"
                           "Белгілерді толығырақ жазыңыз, мысалы: «екі күннен бері тамағым ауырады». "
                           "Күмәнді жағдайда терапевтке жазылыңыз — ол керек маманға бағыттайды.")
        return result


def ask_llm(question, specialties):
    """Міндетті емес: GEMINI_API_KEY орнатылса ғана Google Gemini-ден жауап сұрайды."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        import requests
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        prompt = LLM_PROMPT.format(question=question, specialties=", ".join(specialties))
        r = requests.post(url, headers={"x-goog-api-key": key},
                          json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=15)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None      # интернет/кілт қатесі болса — жергілікті модельмен жалғастырамыз
