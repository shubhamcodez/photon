# Photon

Photo sharing with face match: index an album, then find every photo of a person by name or selfie.

| | |
|---|---|
| **Frontend** | React + Vite + TypeScript (`frontend/`) |
| **Backend** | FastAPI + PyTorch FaceNet (`backend/`) |

Anyone can create an account and share an album. Find photos works without logging in.

## Requirements

- **Python 3.12** (CUDA PyTorch wheels)
- **Node.js 18+**
- **PostgreSQL** (user accounts)
- NVIDIA GPU + recent driver (optional; falls back to CPU)

Copy `.env.example` to `.env` and set `DATABASE_URL` for the `photon` database.

On first API start (or `python backend/scripts/init_photon_db.py`) Photon creates the database if needed, plus `users` and `tokens` tables.

## Quick start (dev)

```powershell
cd photon
.\run.ps1
```

This starts two processes:

- API at http://127.0.0.1:8000
- React app at http://127.0.0.1:5173  ← open this

### Manual (separate terminals)

```powershell
# Backend
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r backend\requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --app-dir backend

# Frontend
cd frontend
npm install
npm run dev
```

## Production (separate ports)

```powershell
.\run-prod.ps1
```

Builds the React app and serves it with Vite preview on :4173; API stays on :8000.

## Layout

```
photon/
  backend/          # FastAPI API only
    app/
    requirements.txt
    Dockerfile
  frontend/         # Vite React + TypeScript app
  event/            # photo album (indexed in place)
  people/           # reference faces, e.g. mia.png
  data/             # SQLite face index + model cache
```

User accounts live in PostgreSQL (`photon.users`). Face embeddings stay in SQLite.

1. Create an account at **Create account**, then open **Album**
2. Scan & index album → Index people names
3. Open **Find photos** → click a person or upload a selfie

## GPU

`GET /api/index/status` → `providers` should include `cuda`.

```powershell
$env:DEVICE = "cuda"   # or cpu / auto
$env:MATCH_THRESHOLD = "0.50"
```

## API (selected)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/auth/signup` | Create an account |
| `POST` | `/api/auth/login` | Sign in |
| `POST` | `/api/auth/logout` | End session |
| `GET`  | `/api/auth/me` | Current user |
| `GET`  | `/api/health` | Liveness |
| `POST` | `/api/scan/event` | Register `event/` + index |
| `POST` | `/api/people/index` | Embed `people/` faces |
| `POST` | `/api/search/person/{slug}` | Match by named person |
| `POST` | `/api/search` | Match by selfie |
| `GET`  | `/api/index/status` | Progress + stats |
