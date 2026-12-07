"""Dataset loading for training / evaluation."""
import os
import re

import pandas as pd

from .text import normalize_text

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
EMSCAD_PATH = os.path.join(DATA_DIR, "fake_job_postings.csv")
SEED_PATH = os.path.join(DATA_DIR, "seed_messages.csv")
DEV_PATH = os.path.join(DATA_DIR, "challenge_dev.csv")
HOLDOUT_PATH = os.path.join(DATA_DIR, "challenge_holdout.csv")


def load_emscad(path: str = EMSCAD_PATH) -> pd.DataFrame:
    """Real job postings (EMSCAD). Returns columns: text, y (1 = fraudulent).

    Exact duplicates are removed (the raw file has ~1.8k) so the same posting
    can never sit in both the train and the validation fold. Texts that appear
    with conflicting labels are dropped.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"{path} not found. Run: python scripts/download_data.py")
    df = pd.read_csv(path)
    parts = [df[c].fillna("") for c in ("title", "company_profile", "description", "requirements", "benefits")]
    text = parts[0]
    for p in parts[1:]:
        text = text + ". " + p
    out = pd.DataFrame({"text": text.str.strip(), "y": df["fraudulent"].astype(int)})
    out = out[out.text.str.len() > 20]
    out["key"] = out.text.map(lambda t: re.sub(r"\W+", " ", t.lower()).strip())
    conflicts = out.groupby("key")["y"].nunique()
    bad = set(conflicts[conflicts > 1].index)
    out = out[~out.key.isin(bad)].drop_duplicates("key")
    return out[["text", "y"]].reset_index(drop=True)


def load_messages(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["y"] = (df["label"] == "scam").astype(int)
    return df
