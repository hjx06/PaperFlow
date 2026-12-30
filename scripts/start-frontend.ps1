. "$PSScriptRoot\common.ps1"
$port = Get-ProjectSetting frontend VITE_PORT 5173
Start-ProjectProcess frontend (Get-Command node.exe).Source 'node_modules/vite/bin/vite.js' "$root\frontend" $port
Write-Host "http://localhost:$port"
