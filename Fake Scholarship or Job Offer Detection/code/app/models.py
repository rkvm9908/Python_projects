import json
from datetime import datetime, timezone

from .extensions import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Analysis(db.Model):
    """One saved analysis. `owner_id` is a random id kept in the visitor's own
    session cookie, so people only ever see their own history (no accounts)."""
    __tablename__ = "analyses"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.String(32), index=True, nullable=False)
    created_at = db.Column(db.DateTime, default=_utcnow, index=True, nullable=False)
    text = db.Column(db.Text, nullable=False)
    verdict = db.Column(db.String(12), nullable=False)
    risk_percent = db.Column(db.Integer, nullable=False)
    offer_type = db.Column(db.String(40), nullable=False)
    result_json = db.Column(db.Text, nullable=False)

    @property
    def result(self) -> dict:
        return json.loads(self.result_json)

    @property
    def preview(self) -> str:
        t = " ".join(self.text.split())
        return t if len(t) <= 140 else t[:137] + "..."
