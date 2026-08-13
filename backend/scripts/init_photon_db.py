"""Create the PostgreSQL `photon` database and auth tables.

Usage (from repo root, venv active):

    python backend/scripts/init_photon_db.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth.pg import init_auth_db  # noqa: E402
from app.config import DATABASE_URL  # noqa: E402


def main() -> None:
    print(f"Bootstrapping auth database from DATABASE_URL ({DATABASE_URL.split('@')[-1]})")
    init_auth_db()
    print("Done. Database `photon` and tables `users`, `tokens` are ready.")


if __name__ == "__main__":
    main()
