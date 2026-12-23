$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "venv missing"
    exit 1
}

Write-Host "API  -> http://0.0.0.0:8787 (LAN: ESP pode postar fotos)"
Write-Host "UI   -> http://127.0.0.1:5173"
Write-Host "Vision POST -> /mcp/vision/explain"
Write-Host "MCP  -> .\start.ps1 (outro terminal)"

Start-Process -FilePath $python -ArgumentList @("-m", "uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8787", "--reload") -WorkingDirectory $PSScriptRoot
Set-Location (Join-Path $PSScriptRoot "web")
yarn dev --host 127.0.0.1 --port 5173
