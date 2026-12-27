param([string]$Executable = "dist\LLM-Dungeon-Council.exe")
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path $Executable).Path
$work = Join-Path ([System.IO.Path]::GetTempPath()) ("dungeon-launcher-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
$infoPath = Join-Path $work 'launcher.json'
$arguments = @('--no-browser', '--no-ollama', '--port', '0', '--data-dir', ('"' + $work + '"'))
$proc = Start-Process -FilePath $exe -ArgumentList $arguments -PassThru
try {
    $deadline = (Get-Date).AddSeconds(90)
    $info = $null
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) { throw "Packaged launcher exited prematurely: $($proc.ExitCode)" }
        if (Test-Path $infoPath) {
            $info = Get-Content $infoPath -Raw | ConvertFrom-Json
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if ($null -eq $info) { throw 'Launcher did not publish its local port.' }
    $origin = "http://127.0.0.1:$($info.port)"
    $status = Invoke-RestMethod "$origin/api/launcher-health" -TimeoutSec 5
    if ($status.app -ne 'llm-dungeon-council' -or $status.token -ne $info.token) { throw 'Wrong local service.' }
    $html = Invoke-WebRequest "$origin/" -UseBasicParsing -TimeoutSec 5
    if ($html.Content -notmatch 'Dungeon Council') { throw 'Missing packaged HTML.' }
    foreach ($asset in @('app.js','style.css','Image-Setup.cmd','art/briar-crossing.webp','art/rowan.webp')) {
        $assetResponse = Invoke-WebRequest "$origin/$asset" -UseBasicParsing -TimeoutSec 5
        if ($assetResponse.StatusCode -ne 200 -or $assetResponse.Content.Length -lt 100) { throw "Missing $asset" }
    }
    $payload = @{ title='Windows package smoke'; scenario='A remote village.'; location='Gate'; models=@('llama3.2:3b','qwen3:4b'); mode='demo'; seed=42; concurrency=1 } | ConvertTo-Json
    $created = Invoke-RestMethod "$origin/api/campaigns" -Method Post -ContentType 'application/json' -Body $payload
    $id = $created.campaign.id
    if ($created.campaign.rules -ne "lantern-rules-v3" -or $created.campaign.character.name -ne "Rowan") { throw "Missing v3 campaign character." }
    $suites = Invoke-RestMethod "$origin/api/benchmark-suites" -TimeoutSec 5
    if ($suites.suites.full.Count -ne 6) { throw "Missing benchmark scenarios." }
    $imageStatus = Invoke-RestMethod "$origin/api/art/status" -TimeoutSec 5
    if ($null -eq $imageStatus.ready) { throw 'Missing image API status.' }
    $action = @{ kind='investigate'; text='Inspect the gate'; expected_turn=0 } | ConvertTo-Json
    Invoke-RestMethod "$origin/api/campaigns/$id/turn" -Method Post -ContentType 'application/json' -Body $action | Out-Null
    $turn = $null
    for ($i=0; $i -lt 50; $i++) {
        $turn = Invoke-RestMethod "$origin/api/campaigns/$id"
        if ($turn.campaign.turn -eq 1 -and $null -eq $turn.pending) { break }
        Start-Sleep -Milliseconds 200
    }
    if ($turn.campaign.turn -ne 1 -or $turn.metrics.Count -ne 2) { throw 'Demo campaign did not complete.' }
    if (-not (Test-Path (Join-Path $work 'campaigns.sqlite3'))) { throw 'Campaign database was not persisted.' }
    $again = Start-Process -FilePath $exe -ArgumentList $arguments -Wait -PassThru
    if ($again.ExitCode -ne 0) { throw 'Second launch could not reuse existing instance.' }
    $current = Get-Content $infoPath -Raw | ConvertFrom-Json
    if ($current.port -ne $info.port -or $current.token -ne $info.token) { throw 'Second launcher replaced the first.' }
    Write-Host "Packaged executable smoke test passed."
}
finally {
    if (-not $proc.HasExited) {
        taskkill /PID $proc.Id /T /F | Out-Null
    }
    Start-Sleep -Milliseconds 500
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
}
