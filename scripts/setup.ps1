. "$PSScriptRoot\common.ps1"
Push-Location $root
try {
    if (!(Test-Path $python)) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {uv venv --python 3.11 --seed backend/.venv}
        elseif (Get-Command py -ErrorAction SilentlyContinue) {py -3.11 -m venv backend/.venv}
        else {python -c "import sys;assert sys.version_info[:2]==(3,11)"
            if ($LASTEXITCODE) {throw 'Python 3.11 required'}
            python -m venv backend/.venv}
        if ($LASTEXITCODE) {throw 'venv failed'}
    }
    & $python -c "import sys;assert sys.version_info[:2]==(3,11)"
    if ($LASTEXITCODE) {throw 'Python 3.11 required'}
    & $python -m pip install -r backend/requirements.lock --disable-pip-version-check
    if ($LASTEXITCODE) {throw 'pip failed'}
    if (!(Test-Path backend/.env)) {
        & $python -c "from pathlib import Path;import secrets;Path('backend/.env').write_text(Path('backend/.env.example').read_text(encoding='utf8').replace('JWT_SECRET=','JWT_SECRET='+secrets.token_hex(32)),encoding='utf8')"
        if ($LASTEXITCODE) {throw 'Configuration failed'}
    }
    if (!(Test-Path frontend/.env)) {Copy-Item frontend/.env.example frontend/.env}
    Set-Location frontend
    npm.cmd install --no-fund --no-audit
    if ($LASTEXITCODE) {throw 'npm failed'}
} finally {Pop-Location}
