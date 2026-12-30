$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $root '.runtime'
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
New-Item -ItemType Directory -Force $runtime | Out-Null

function Get-ProjectProcess([string]$Name) {
    $file = "$runtime\$Name.json"
    if (!(Test-Path $file)) { return }
    $record = Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json
    $proc = Get-Process -Id $record.id -ErrorAction SilentlyContinue
    if ($proc -and $proc.StartTime.ToUniversalTime().Ticks.ToString() -eq $record.started -and $proc.Path -eq $record.path) { return $proc }
}
function Start-ProjectProcess($Name,$Exe,$Arguments,$Directory,[int]$Port) {
    if (Get-ProjectProcess $Name) { Write-Host "$Name already running on $Port"; return }
    if ([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $Port) { throw "Port $Port in use. Check .env and .env proxy settings." }
    if ($Name -eq "mysql") {
        $serverId = & $python "$PSScriptRoot\local_mysql.py"
        $proc = Get-Process -Id $serverId
    } else {
        $proc = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Directory -WindowStyle Hidden -PassThru -RedirectStandardOutput "$runtime\$Name.out.log" -RedirectStandardError "$runtime\$Name.err.log"
    }
    @{id=$proc.Id;started=$proc.StartTime.ToUniversalTime().Ticks.ToString();path=$(if ($Name -eq "mysql") {"$runtime\mysql8\bin\mysqld.exe"} else {$Exe})} | ConvertTo-Json | Set-Content "$runtime\$Name.json" -Encoding UTF8
    for ($i=0;$i -lt 60;$i++) {
        if ($proc.HasExited) {throw "$Name failed. Check $runtime\$Name.err.log"}
        if ([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port -contains $Port) { Write-Host "$Name listening on $Port"; return }
        Start-Sleep -Milliseconds 400
    }
    throw "$Name startup timed out. Check $runtime"
}
function Get-ProjectSetting($File,$Key,$Fallback) {
    $line = Get-Content "$root\$File\.env" -Encoding UTF8 | Where-Object { $_ -match "^$Key=" } | Select-Object -Last 1
    if ($line) {return $line.Substring($Key.Length+1).Trim()}
    return $Fallback
}
