$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "venv missing. Run: python -m venv .venv ; .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    exit 1
}

if (-not (Test-Path (Join-Path $PSScriptRoot ".env"))) {
    Write-Host "Create .env with MCP_ENDPOINT=wss://api.xiaozhi.me/mcp/?token=..."
    exit 1
}

Write-Host "Starting XiaoZhi MCP bridge (keep this window open)..."
Write-Host "Then in Console > Pixel agent > Extensions > MCP Endpoint > refresh"
Write-Host "Ask the device: diga ping, ou some 37 mais 58, ou que horas sao"
& $python mcp_pipe.py xiaozhi_tools.py
