"""Train + evaluate the text model.

    python scripts/download_data.py      # once (EMSCAD, ~50 MB)
    python -m app.ml.train               # cross-validation + final model
    python -m app.ml.train --final       # only (re)build models/pipeline.joblib
    python -m app.ml.train --cv          # only EMSCAD cross-validation (model comparison)
    python -m app.ml.train --seed-cv     # only short-message check

Evaluation hygiene (these were the problems of the old project):
  * the data is real (EMSCAD) plus hand-written short messages, not a template generator
  * duplicates are removed before splitting
  * the model is chosen with cross-validation, not on the test set
  * the hand-written challenge sets are NEVER used for training
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone

import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

from .data import DEV_PATH, SEED_PATH, load_emscad, load_messages
from .evaluate import evaluate_frame
from .model import ModelBundle
from .text import TOKEN_PATTERN, normalize_text

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODEL_PATH = os.path.join(ROOT, "models", "pipeline.joblib")
METRICS_PATH = os.path.join(ROOT, "models", "metrics.json")
SEED_WEIGHT = 8.0   # each hand-written message counts as 8 EMSCAD rows (the corpora differ in length/style)
RANDOM_STATE = 42


def make_vectorizer(prenormalized: bool = False) -> TfidfVectorizer:
    return TfidfVectorizer(
        preprocessor=None if prenormalized else normalize_text,
        lowercase=False, token_pattern=TOKEN_PATTERN, ngram_range=(1, 2),
        min_df=2, max_df=0.9, sublinear_tf=True, max_features=100_000, dtype=np.float32,
    )


def make_lr():
    return LogisticRegression(C=3.0, class_weight="balanced", solver="liblinear", max_iter=2000)


def fit_bundle(texts, y, weights) -> ModelBundle:
    vec = make_vectorizer()
    X = vec.fit_transform(texts)
    clf = CalibratedClassifierCV(make_lr(), method="sigmoid", cv=5)
    clf.fit(X, y, sample_weight=weights)
    return ModelBundle(vec, clf, {})


def _load_metrics():
    if os.path.exists(METRICS_PATH):
        with open(METRICS_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_metrics(m):
    os.makedirs(os.path.dirname(METRICS_PATH), exist_ok=True)
    with open(METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2, ensure_ascii=False)


# ---------------------------------------------------------------- CV: model comparison
def run_cv(with_rf=False):
    emscad = load_emscad()
    # normalise once (deterministic, no label information -> no leakage), reuse for all folds/models
    texts = np.array([normalize_text(t) for t in emscad.text])
    y = emscad.y.values
    models = {
        "LogisticRegression": make_lr,
        "ComplementNB": lambda: ComplementNB(alpha=0.3),
        "LinearSVC": lambda: LinearSVC(C=0.5, class_weight="balanced"),
    }
    if with_rf:
        from sklearn.ensemble import RandomForestClassifier
        models["RandomForest"] = lambda: RandomForestClassifier(
            n_estimators=150, n_jobs=-1, class_weight="balanced_subsample", random_state=RANDOM_STATE)
    scores = {name: {k: [] for k in ("roc_auc", "pr_auc", "precision", "recall", "f1")} for name in models}
    skf = StratifiedKFold(5, shuffle=True, random_state=RANDOM_STATE)
    for fold, (tr, te) in enumerate(skf.split(texts, y), 1):
        t0 = time.time()
        vec = make_vectorizer(prenormalized=True)
        Xtr = vec.fit_transform(texts[tr])
        Xte = vec.transform(texts[te])
        for name, factory in models.items():
            clf = factory().fit(Xtr, y[tr])
            pred = clf.predict(Xte)
            score = clf.predict_proba(Xte)[:, 1] if hasattr(clf, "predict_proba") else clf.decision_function(Xte)
            s = scores[name]
            s["roc_auc"].append(roc_auc_score(y[te], score))
            s["pr_auc"].append(average_precision_score(y[te], score))
            s["precision"].append(precision_score(y[te], pred, zero_division=0))
            s["recall"].append(recall_score(y[te], pred))
            s["f1"].append(f1_score(y[te], pred))
        print(f"fold {fold}/5 done in {time.time() - t0:.0f}s", flush=True)
    summary = {n: {k: [round(float(np.mean(v)), 4), round(float(np.std(v)), 4)] for k, v in s.items()}
               for n, s in scores.items()}
    m = _load_metrics()
    m["emscad_cv"] = {"folds": 5, "n_docs": int(len(y)), "n_fraud": int(y.sum()),
                      "note": "mean/std over 5 stratified folds, duplicates removed; EMSCAD = long English job ads",
                      "models": summary}
    _save_metrics(m)
    print(json.dumps(summary, indent=2))


# ---------------------------------------------------------------- short-message check
def run_seed_cv():
    emscad = load_emscad()
    seeds = load_messages(SEED_PATH)
    skf = StratifiedKFold(5, shuffle=True, random_state=RANDOM_STATE)
    held_parts = []
    ml_hits = []
    import pandas as pd
    for fold, (tr, te) in enumerate(skf.split(seeds.text, seeds.y), 1):
        t0 = time.time()
        s_tr, s_te = seeds.iloc[tr], seeds.iloc[te]
        texts = list(emscad.text) + list(s_tr.text)
        y = np.concatenate([emscad.y.values, s_tr.y.values])
        w = np.concatenate([np.ones(len(emscad)), np.full(len(s_tr), SEED_WEIGHT)])
        bundle = fit_bundle(texts, y, w)
        held_parts.append((s_te, bundle))
        print(f"seed fold {fold}/5 in {time.time() - t0:.0f}s", flush=True)
    # evaluate each held-out chunk with the model that did NOT see it
    from .evaluate import evaluate_frame as ev
    merged = {"strict": [0, 0, 0, 0], "lenient": [0, 0, 0, 0], "ml": [0, 0, 0, 0]}
    for s_te, bundle in held_parts:
        r = ev(s_te, bundle)
        for key, src in (("strict", "strict_high_only"), ("lenient", "lenient_high_or_suspicious"), ("ml", "ml_only_p>=0.5")):
            for i, k in enumerate(("tp", "fp", "fn", "tn")):
                merged[key][i] += r[src][k]
    from .evaluate import _prf
    out = {k: _prf(*v) for k, v in merged.items()}
    m = _load_metrics()
    m["short_message_cv"] = {
        "n": int(len(seeds)),
        "note": "5-fold over the 89 hand-written seed messages; each fold is scored by a model trained without it",
        "results": out,
    }
    _save_metrics(m)
    print(json.dumps(out, indent=2))


# ---------------------------------------------------------------- final model
def run_final():
    emscad = load_emscad()
    seeds = load_messages(SEED_PATH)
    texts = list(emscad.text) + list(seeds.text)
    y = np.concatenate([emscad.y.values, seeds.y.values])
    w = np.concatenate([np.ones(len(emscad)), np.full(len(seeds), SEED_WEIGHT)])
    t0 = time.time()
    bundle = fit_bundle(texts, y, w)
    meta = {
        "version": datetime.now(timezone.utc).strftime("%Y.%m.%d"),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sklearn_version": sklearn.__version__,
        "n_emscad": int(len(emscad)), "n_emscad_fraud": int(emscad.y.sum()), "n_seed": int(len(seeds)),
        "algorithm": "TF-IDF (1-2 grams) + Logistic Regression, sigmoid-calibrated",
    }
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    joblib.dump({"vectorizer": bundle.vectorizer, "classifier": bundle.classifier, "meta": meta}, MODEL_PATH, compress=3)
    print(f"model saved to {MODEL_PATH} ({os.path.getsize(MODEL_PATH) / 1e6:.1f} MB) in {time.time() - t0:.0f}s")

    bundle.meta = meta
    dev = evaluate_frame(load_messages(DEV_PATH), bundle, collect_errors=True)
    m = _load_metrics()
    m["model"] = meta
    m["challenge_dev"] = dev
    _save_metrics(m)
    print(json.dumps({k: v for k, v in dev.items() if k != "errors"}, indent=2))
    for e in dev.get("errors", []):
        print("DEV ERROR:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cv", action="store_true")
    ap.add_argument("--seed-cv", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--with-rf", action="store_true", help="also cross-validate a Random Forest (slow)")
    a = ap.parse_args()
    run_all = not (a.cv or a.seed_cv or a.final)
    if a.cv or run_all:
        run_cv(a.with_rf)
    if a.final or run_all:
        run_final()
    if a.seed_cv or run_all:
        run_seed_cv()


if __name__ == "__main__":
    main()
