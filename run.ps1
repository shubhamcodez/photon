# Start Photon API (backend) + React frontend (dev)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .\.venv\Scripts\uvicorn.exe)) {
    Write-Host "Creating Python 3.12 venv and installing backend dependencies..."
    py -3.12 -m venv .venv
    .\.venv\Scripts\python -m pip install --upgrade pip
    .\.venv\Scripts\pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
    .\.venv\Scripts\pip install -r .\backend\requirements.txt
}

if (-not (Test-Path .\frontend\node_modules)) {
    Write-Host "Installing frontend dependencies..."
    Push-Location frontend
    npm install
    Pop-Location
}

Write-Host "API:      http://127.0.0.1:8000"
Write-Host "Frontend: http://127.0.0.1:5173"
Write-Host "Open the frontend URL in your browser."

Start-Process -NoNewWindow -FilePath ".\.venv\Scripts\uvicorn.exe" -ArgumentList @(
    "app.main:app",
    "--reload",
    "--host", "0.0.0.0",
    "--port", "8000",
    "--app-dir", "backend"
)
Set-Location frontend
npm run dev
