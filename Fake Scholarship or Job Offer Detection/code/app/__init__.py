import json
import logging
import os
import uuid
from datetime import timedelta

from flask import Flask, jsonify, render_template, request, session, flash, redirect, url_for
from flask_wtf.csrf import CSRFError
from markupsafe import Markup, escape
from werkzeug.exceptions import HTTPException

from .config import get_config
from .extensions import csrf, db
from .ml.model import ModelBundle
from .ml.rules import RULE_BY_ID


def highlight(text, spans):
    """Wrap matched red-flag phrases in <mark>. Everything is HTML-escaped."""
    out, pos = [], 0
    for s, e, ids in spans or []:
        if s < pos or e > len(text):
            continue
        out.append(escape(text[pos:s]))
        weights = [RULE_BY_ID[i].weight for i in ids if i in RULE_BY_ID] or [0.2]
        w = max(weights)
        cls = "hl-strong" if w >= 0.5 else "hl-mid" if w >= 0.3 else "hl-weak"
        labels = ", ".join(RULE_BY_ID[i].label for i in ids if i in RULE_BY_ID)
        out.append(Markup('<mark class="hl {}" title="{}">{}</mark>').format(cls, labels, text[s:e]))
        pos = e
    out.append(escape(text[pos:]))
    return Markup("").join(out)


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config or get_config())
    os.makedirs(os.path.join(os.path.dirname(app.root_path), "instance"), exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)

    app.extensions["fos_model"] = ModelBundle.load(app.config["MODEL_PATH"])
    try:
        with open(app.config["METRICS_PATH"], encoding="utf-8") as f:
            app.extensions["fos_metrics"] = json.load(f)
    except (OSError, ValueError):
        app.extensions["fos_metrics"] = {}

    from .routes import api_bp, web_bp
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    csrf.exempt(api_bp)   # JSON API is token-less by design; protect it with API_KEY if you expose it

    app.jinja_env.filters["highlight"] = highlight

    @app.template_filter("ist")
    def to_ist(dt):
        return (dt + timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p") if dt else ""

    @app.before_request
    def ensure_owner():
        if request.blueprint == "api" or request.path.startswith("/static"):
            return
        if "owner" not in session:
            session["owner"] = uuid.uuid4().hex
            session.permanent = True

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                                "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.endpoint in ("web.result", "web.history", "web.analyze"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def _wants_json():
        return request.path.startswith("/api/")

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        flash("Your session expired. Please submit the form again.", "error")
        return redirect(request.referrer or url_for("web.index"))

    @app.errorhandler(HTTPException)
    def http_error(e):
        if _wants_json():
            return jsonify(error={"code": e.name.lower().replace(" ", "_"), "message": e.description}), e.code
        return render_template("error.html", code=e.code, name=e.name, message=e.description), e.code

    @app.errorhandler(Exception)
    def unhandled(e):
        app.logger.exception("Unhandled error")
        db.session.rollback()
        if _wants_json():
            return jsonify(error={"code": "server_error", "message": "Something went wrong."}), 500
        return render_template("error.html", code=500, name="Server error",
                               message="Something went wrong on our side. Please try again."), 500

    with app.app_context():
        db.create_all()
    logging.getLogger(__name__).info("FOS Detection started, model available: %s", app.extensions["fos_model"].available)
    return app
