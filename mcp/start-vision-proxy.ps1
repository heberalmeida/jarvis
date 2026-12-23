$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not $env:XIAOZHI_WS) {
    $env:XIAOZHI_WS = "wss://api.tenclass.net/xiaozhi/v1/"
}

Write-Host "Device bridge (vision rewrite + controle volume/brilho/listen)"
Write-Host "Upstream: $env:XIAOZHI_WS"
Write-Host "Aponte o websocket do ESP para ws://<IP_LAN>:8765/ para injecao MCP direta."
Write-Host "Mesmo sem isso, os botoes falam o comando no PC para o ESP ouvir."
& $python ws_vision_proxy.py
