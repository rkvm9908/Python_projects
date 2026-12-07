"""Evaluate the full hybrid system on a labelled CSV (text,label[,kind,lang])."""
import argparse
import json

from ..services import analyze_text
from .data import DEV_PATH, HOLDOUT_PATH, load_messages
from .model import ModelBundle


def _prf(tp, fp, fn, tn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    acc = (tp + tn) / max(1, tp + fp + fn + tn)
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "accuracy": round(acc, 3),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def evaluate_frame(df, bundle, collect_errors=False):
    rows = []
    for _, r in df.iterrows():
        res = analyze_text(r["text"], bundle)
        rows.append((int(r["y"]), res, r))

    def counts(pred):
        tp = sum(1 for y, res, _ in rows if y == 1 and pred(res))
        fp = sum(1 for y, res, _ in rows if y == 0 and pred(res))
        fn = sum(1 for y, res, _ in rows if y == 1 and not pred(res))
        tn = sum(1 for y, res, _ in rows if y == 0 and not pred(res))
        return _prf(tp, fp, fn, tn)

    out = {
        "n": len(rows),
        "n_scam": sum(y for y, _, _ in rows),
        # strict: only "High risk" counts as a scam call
        "strict_high_only": counts(lambda res: res["verdict"] == "high"),
        # lenient: "High" or "Suspicious" counts as flagged
        "lenient_high_or_suspicious": counts(lambda res: res["verdict"] in ("high", "suspicious")),
        "rules_only": counts(lambda res: res["rule_risk"] >= 0.35),
        "verdict_counts": {
            "scam": {k: sum(1 for y, res, _ in rows if y == 1 and res["verdict"] == k) for k in ("high", "suspicious", "low")},
            "genuine": {k: sum(1 for y, res, _ in rows if y == 0 and res["verdict"] == k) for k in ("high", "suspicious", "low")},
        },
    }
    if bundle is not None and bundle.available:
        out["ml_only_p>=0.5"] = counts(lambda res: (res["ml"]["probability"] or 0) >= 0.5)
    if collect_errors:
        out["errors"] = [
            {"truth": "scam" if y else "genuine", "verdict": res["verdict"], "risk": res["risk_percent"],
             "flags": [f["id"] for f in res["flags"]], "ml": res["ml"]["probability"], "text": r["text"][:110]}
            for y, res, r in rows
            if (y == 1 and res["verdict"] == "low") or (y == 0 and res["verdict"] == "high")
        ]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["dev", "holdout"], default="holdout")
    ap.add_argument("--model", default="models/pipeline.joblib")
    args = ap.parse_args()
    bundle = ModelBundle.load(args.model)
    path = DEV_PATH if args.set == "dev" else HOLDOUT_PATH
    print(json.dumps(evaluate_frame(load_messages(path), bundle, collect_errors=True), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
