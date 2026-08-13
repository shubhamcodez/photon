# Photon backend

FastAPI API for face indexing and search. No HTML UI — the React app lives in `../frontend`.

```powershell
# from repo root
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend
```

Docs: http://127.0.0.1:8000/docs

```powershell
# from backend/
pytest
```
