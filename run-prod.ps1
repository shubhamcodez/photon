# Build React frontend and run API + preview (separate processes)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Push-Location frontend
npm install
npm run build
Pop-Location

Write-Host "API:      http://127.0.0.1:8000"
Write-Host "Frontend: http://127.0.0.1:4173 (vite preview)"

Start-Process -NoNewWindow -FilePath ".\.venv\Scripts\uvicorn.exe" -ArgumentList @(
    "app.main:app",
    "--host", "0.0.0.0",
    "--port", "8000",
    "--app-dir", "backend"
)
Set-Location frontend
npm run preview -- --host 0.0.0.0 --port 4173
