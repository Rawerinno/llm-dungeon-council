$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (Get-Command py -ErrorAction SilentlyContinue) {
    py -3 -m dungeon.server @args
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    python -m dungeon.server @args
} else {
    Write-Error "Python 3.10+ is required. Install Python and retry."
}
