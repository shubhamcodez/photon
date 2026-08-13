"""Convenience launcher: python app.py  (from backend/ or repo root with --app-dir)."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
