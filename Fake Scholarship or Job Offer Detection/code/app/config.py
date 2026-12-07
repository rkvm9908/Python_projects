import os

try:  # optional: load variables from a local .env file
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    MODEL_PATH = os.environ.get("MODEL_PATH", os.path.join(BASE_DIR, "models", "pipeline.joblib"))
    METRICS_PATH = os.path.join(BASE_DIR, "models", "metrics.json")

    MAX_CONTENT_LENGTH = 64 * 1024            # reject request bodies > 64 KB
    HISTORY_DAYS = 30                          # saved analyses are deleted after this
    API_KEY = os.environ.get("API_KEY")        # if set, /api/v1/* needs header X-API-Key

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("APP_ENV") == "production"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 24 * 30
    WTF_CSRF_TIME_LIMIT = None

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    @staticmethod
    def database_uri():
        url = os.environ.get("DATABASE_URL")
        if url:
            return url.replace("postgres://", "postgresql://", 1)
        return "sqlite:///" + os.path.join(BASE_DIR, "instance", "fos.db")


def get_config():
    cfg = Config()
    cfg.SQLALCHEMY_DATABASE_URI = Config.database_uri()
    if not cfg.SECRET_KEY:
        if os.environ.get("APP_ENV") == "production":
            raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
        cfg.SECRET_KEY = "dev-only-not-secret"
    return cfg
