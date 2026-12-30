. "$PSScriptRoot\common.ps1"
if (!(Test-Path $python)) { throw 'Run scripts/setup.ps1 first' }
$port = Get-ProjectSetting backend PORT 8000
$address = Get-ProjectSetting backend HOST 127.0.0.1
if ((Test-Path "$runtime\mysql8\bin\mysqld.exe") -and (Get-ProjectSetting backend DB_PORT 0) -eq '3308' -and (Get-ProjectSetting backend DB_HOST '') -eq '127.0.0.1') {
    try {Start-ProjectProcess mysql $null $null $null 3308}
    catch {Write-Warning $_}
}
Start-ProjectProcess backend $python 'run.py' "$root\backend" $port
Write-Host "http://$address$($null):$port/docs"
