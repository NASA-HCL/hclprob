$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $env:LOCALAPPDATA 'HCLTicketAssistant/venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    python -m venv (Join-Path $env:LOCALAPPDATA 'HCLTicketAssistant/venv')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $pythonPath -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $pythonPath -m streamlit run (Join-Path $PSScriptRoot 'app.py') --server.address 127.0.0.1 --browser.gatherUsageStats false
