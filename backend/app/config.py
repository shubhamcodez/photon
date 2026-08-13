"""Application configuration via environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent  # .../backend
_repo_root = BACKEND_DIR.parent
# Prefer monorepo root when frontend/ or event/ sits beside backend/; else backend itself (Docker).
_default_root = (
    _repo_root
    if (_repo_root / "frontend").is_dir() or (_repo_root / "event").is_dir()
    else BACKEND_DIR
)
ROOT_DIR = Path(os.getenv("ROOT_DIR", _default_root)).resolve()
load_dotenv(ROOT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT_DIR / "data")).resolve()
PHOTOS_DIR = DATA_DIR / "photos"
MODELS_DIR = DATA_DIR / "models"
DB_PATH = DATA_DIR / "photon.db"

# Local album folders (in-place indexing; no copy)
EVENT_DIR = Path(os.getenv("EVENT_DIR", ROOT_DIR / "event")).resolve()
PEOPLE_DIR = Path(os.getenv("PEOPLE_DIR", ROOT_DIR / "people")).resolve()

# FaceNet pretrained weights: vggface2 | casia-webface
FACE_MODEL = os.getenv("FACE_MODEL", "vggface2")
# cuda | cpu | auto
DEVICE = os.getenv("DEVICE", "auto").lower()

# Cosine similarity threshold for FaceNet embeddings (typical 0.45–0.65)
MATCH_THRESHOLD = float(os.getenv("MATCH_THRESHOLD", "0.50"))
# Max results returned from a search
SEARCH_LIMIT = int(os.getenv("SEARCH_LIMIT", "200"))

# Allowed image extensions
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

PHOTON_ENV = os.getenv("PHOTON_ENV", os.getenv("FLASK_ENV", "development")).lower()
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/photon",
).strip()
REFRESH_TOKEN_MAX_AGE_SECONDS = int(
    os.getenv("REFRESH_TOKEN_MAX_AGE_SECONDS", str(30 * 24 * 3600))
)
AUTH_TOKEN_CACHE_TTL = int(os.getenv("AUTH_TOKEN_CACHE_TTL", "60"))
REFRESH_COOKIE_NAME = "photon_rt"


def ensure_dirs() -> None:
    """Create data directories if missing."""
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "thumbs").mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EVENT_DIR.mkdir(parents=True, exist_ok=True)
    PEOPLE_DIR.mkdir(parents=True, exist_ok=True)
