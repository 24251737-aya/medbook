"""
ЖИ модельдерін оқыту және бағалау.

Іске қосу (medbook папкасының ішінде):
    python -m ai.train

Не істейді:
  1. symptoms.csv / intents.csv деректерін Pandas арқылы жүктейді;
  2. деректерді оқыту (80%) және тексеру (20%) бөліктеріне бөледі;
  3. төрт алгоритмді салыстырады: Naive Bayes, Логистикалық регрессия, KNN, Шешімдер ағашы;
  4. нәтижені ai/metrics.json файлына жазады (әкімші панелінде көрсетіледі).
"""
import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from ai.assistant import load_datasets, make_pipeline, normalize

METRICS_FILE = Path(__file__).resolve().parent / "metrics.json"


def tfidf():
    return TfidfVectorizer(preprocessor=normalize, analyzer="char_wb",
                           ngram_range=(2, 5), sublinear_tf=True)


CANDIDATES = {
    "Naive Bayes": lambda: Pipeline([("tfidf", tfidf()), ("clf", MultinomialNB(alpha=0.1))]),
    "Логистикалық регрессия": make_pipeline,
    "KNN (k=5)": lambda: Pipeline([("tfidf", tfidf()),
                                   ("clf", KNeighborsClassifier(n_neighbors=5, metric="cosine"))]),
    "Шешімдер ағашы": lambda: Pipeline([("tfidf", tfidf()),
                                       ("clf", DecisionTreeClassifier(random_state=42))]),
}


def evaluate(df, label_col):
    X, y = df["text"], df[label_col]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
    comparison = {}
    for name, factory in CANDIDATES.items():
        model = factory().fit(X_tr, y_tr)
        test_acc = accuracy_score(y_te, model.predict(X_te))
        cv_acc = cross_val_score(factory(), X, y, cv=5).mean()
        comparison[name] = {"test_accuracy": round(test_acc, 3), "cv_accuracy": round(cv_acc, 3)}
    best = make_pipeline().fit(X_tr, y_tr)
    report = classification_report(y_te, best.predict(X_te), zero_division=0)
    return {"rows": int(len(df)), "classes": int(y.nunique()),
            "train_rows": int(len(X_tr)), "test_rows": int(len(X_te)),
            "comparison": comparison,
            "accuracy": comparison["Логистикалық регрессия"]["test_accuracy"]}, report


def main():
    symptoms, intents = load_datasets()
    spec_metrics, spec_report = evaluate(symptoms, "specialty")
    intent_metrics, intent_report = evaluate(intents, "intent")
    metrics = {"specialty_model": spec_metrics, "intent_model": intent_metrics}
    METRICS_FILE.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    for title, m, rep in [("МАМАН БОЛЖАУ МОДЕЛІ", spec_metrics, spec_report),
                          ("НИЕТ АНЫҚТАУ МОДЕЛІ", intent_metrics, intent_report)]:
        print("=" * 64)
        print(f"{title}: {m['rows']} мысал, {m['classes']} класс "
              f"(оқыту {m['train_rows']}, тексеру {m['test_rows']})")
        print(f"{'Алгоритм':<26}{'Тест дәлдігі':>14}{'5-fold CV':>12}")
        for name, r in m["comparison"].items():
            print(f"{name:<26}{r['test_accuracy']:>14.1%}{r['cv_accuracy']:>12.1%}")
        print("\nЛогистикалық регрессияның толық есебі:\n" + rep)
    print(f"Метрикалар сақталды: {METRICS_FILE}")


if __name__ == "__main__":
    main()
