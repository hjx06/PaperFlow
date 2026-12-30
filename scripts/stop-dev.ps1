. "$PSScriptRoot\common.ps1"
foreach ($name in 'frontend','backend','mysql') {
    $proc=Get-ProjectProcess $name
    if (!$proc) {continue}
    if ($name -eq 'mysql') {
        Push-Location $runtime
        try { & ".\mysql8\bin\mysqladmin.exe" --defaults-file=admin.ini shutdown } finally { Pop-Location }
        if ($LASTEXITCODE) {throw 'MySQL shutdown failed'}
    } else {
        taskkill.exe /PID $proc.Id /T /F
        if ($LASTEXITCODE) {throw "Could not stop $name"}
    }
    if (!$proc.WaitForExit(15000)) { throw "Timeout stopping $name" }
    Remove-Item -LiteralPath "$runtime\$name.json"
}
