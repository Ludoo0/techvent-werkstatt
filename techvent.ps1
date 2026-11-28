# Wrapper so you can run: .\techvent check 1
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py (Join-Path $PSScriptRoot 'techvent.py') @args
exit $LASTEXITCODE
