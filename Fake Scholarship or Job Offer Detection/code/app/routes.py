import hmac
import json
from datetime import datetime, timedelta, timezone

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)

from .extensions import db
from .models import Analysis
from .services import MAX_CHARS, MIN_WORDS, VERDICTS, analyze_text

web_bp = Blueprint("web", __name__)
api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

SAMPLE_SCAM = ("Dear candidate, your profile is shortlisted for Amazon work from home data entry job. "
               "Salary Rs 25,000 per month. Pay Rs 1,500 registration fee on UPI 9876543210 to confirm your joining. "
               "Fee is fully refundable. Contact only on WhatsApp.")
SAMPLE_GENUINE = ("Hi Meera, thank you for applying for the Backend Developer role at Zoho. We would like to schedule "
                  "a technical interview on Wednesday 10 June at 11:00 AM IST via Google Meet. Please confirm your "
                  "availability. Regards, Talent Acquisition Team.")


def _bundle():
    return current_app.extensions["fos_model"]


def _owner():
    return session.get("owner")


def _purge_old():
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=current_app.config["HISTORY_DAYS"])
    Analysis.query.filter(Analysis.created_at < cutoff).delete(synchronize_session=False)


# ------------------------------------------------------------------ web pages
@web_bp.get("/")
def index():
    return render_template("index.html", text="", sample_scam=SAMPLE_SCAM, sample_genuine=SAMPLE_GENUINE,
                           max_chars=MAX_CHARS)


@web_bp.post("/analyze")
def analyze():
    text = (request.form.get("text") or "").strip()
    ctx = dict(sample_scam=SAMPLE_SCAM, sample_genuine=SAMPLE_GENUINE, max_chars=MAX_CHARS)

    if len(text) > MAX_CHARS:
        flash(f"That message is too long. Please paste at most {MAX_CHARS:,} characters.", "error")
        return render_template("index.html", text=text[:MAX_CHARS], **ctx), 422

    result = analyze_text(text, _bundle())
    if result["too_short"]:
        flash(f"Please paste the complete message (at least {MIN_WORDS} words) so it can be checked.", "error")
        return render_template("index.html", text=text, **ctx), 422

    if request.form.get("save"):
        record = Analysis(owner_id=_owner(), text=text, verdict=result["verdict"],
                          risk_percent=result["risk_percent"], offer_type=result["offer_type"],
                          result_json=json.dumps(result, ensure_ascii=False))
        db.session.add(record)
        _purge_old()
        db.session.commit()
        return redirect(url_for("web.result", aid=record.id))

    return render_template("result.html", result=result, text=text, aid=None)


@web_bp.get("/result/<int:aid>")
def result(aid):
    record = db.session.get(Analysis, aid)
    if record is None or record.owner_id != _owner():
        abort(404)
    return render_template("result.html", result=record.result, text=record.text, aid=record.id,
                           created_at=record.created_at)


@web_bp.post("/result/<int:aid>/delete")
def delete_result(aid):
    record = db.session.get(Analysis, aid)
    if record is None or record.owner_id != _owner():
        abort(404)
    db.session.delete(record)
    db.session.commit()
    flash("Analysis deleted.", "ok")
    return redirect(url_for("web.history"))


@web_bp.get("/history")
def history():
    page = request.args.get("page", 1, type=int)
    pagination = (Analysis.query.filter_by(owner_id=_owner())
                  .order_by(Analysis.created_at.desc())
                  .paginate(page=page, per_page=15, error_out=False))
    return render_template("history.html", pagination=pagination, verdicts=VERDICTS,
                           days=current_app.config["HISTORY_DAYS"])


@web_bp.post("/history/clear")
def clear_history():
    Analysis.query.filter_by(owner_id=_owner()).delete(synchronize_session=False)
    db.session.commit()
    flash("Your saved history was deleted.", "ok")
    return redirect(url_for("web.history"))


@web_bp.get("/about")
def about():
    return render_template("about.html", metrics=current_app.extensions.get("fos_metrics", {}),
                           bundle=_bundle())


@web_bp.get("/healthz")
def healthz():
    b = _bundle()
    return jsonify(status="ok", model_loaded=b.available)


# ------------------------------------------------------------------ JSON API
def _api_error(code, message, status):
    return jsonify(error={"code": code, "message": message}), status


@api_bp.before_request
def _check_key():
    expected = current_app.config.get("API_KEY")
    if expected:
        supplied = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(supplied, expected):
            return _api_error("unauthorized", "Missing or invalid X-API-Key header.", 401)


@api_bp.get("/status")
def api_status():
    b = _bundle()
    return jsonify(status="ok", model_loaded=b.available, model_version=b.meta.get("version"))


@api_bp.post("/predict")
def api_predict():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _api_error("invalid_json", 'Send a JSON object like {"text": "..."}.', 400)
    text = payload.get("text")
    if not isinstance(text, str):
        return _api_error("invalid_text", '"text" must be a string.', 400)
    text = text.strip()
    if len(text) > MAX_CHARS:
        return _api_error("text_too_long", f'"text" can have at most {MAX_CHARS} characters.', 413)

    result = analyze_text(text, _bundle())
    if result["too_short"]:
        return _api_error("text_too_short", f"Provide at least {MIN_WORDS} words.", 422)

    b = _bundle()
    return jsonify(
        verdict=result["verdict"],
        verdict_label=result["verdict_label"],
        risk_score=result["risk"],
        risk_percent=result["risk_percent"],
        offer_type=result["offer_type"],
        red_flags=[{"id": f["id"], "label": f["label"], "explanation": f["explanation"],
                    "weight": f["weight"], "matched": f["snippets"]} for f in result["flags"]],
        ml=result["ml"],
        model={"available": b.available, "version": b.meta.get("version")},
        disclaimer="Decision-support only. Always verify offers on the organisation's official website.",
    )
