. "$PSScriptRoot\common.ps1"
node.exe -v
npm.cmd -v
git --version
if (Test-Path $python) {
    & $python -V
    & $python -m pip check
} else {Write-Warning 'Run setup.ps1'}
if (Test-Path "$runtime\mysql8\bin\mysqld.exe") {& "$runtime\mysql8\bin\mysqld.exe" --no-defaults --version}
Get-Service *mysql* -ErrorAction SilentlyContinue | Format-Table
Get-PSDrive -Name (Get-Item $root).PSDrive.Name | Format-Table
Get-NetTCPConnection -State Listen | Where-Object {$_.LocalPort -in 5173,8000,3306,3308} | Format-Table LocalAddress,LocalPort,OwningProcess
npm.cmd --prefix "$root\frontend" ls --depth=0
