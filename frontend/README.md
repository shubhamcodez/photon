# Photon frontend

Vite + React + TypeScript app. Talks to the FastAPI backend via the Vite proxy (`/api`, `/photos`, `/people` → `:8000`).

```powershell
npm install
npm run dev      # http://127.0.0.1:5173
npm run build
npm run preview  # http://127.0.0.1:4173
```

Start the backend separately (see `../backend` or `..\run.ps1` from the repo root).
