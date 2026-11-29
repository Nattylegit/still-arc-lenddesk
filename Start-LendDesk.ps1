$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is not on PATH. Start Docker Desktop, reopen PowerShell, and try again.'
}
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait until it is running, then try again.' }
if (-not (Test-Path '.env')) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 48
    $rng.GetBytes($bytes)
    $jwtSecret = ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
    $rng.GetBytes($bytes)
    $initialPassword = 'Ld-' + [Convert]::ToBase64String($bytes).Replace('+','A').Replace('/','B').TrimEnd('=')
    $rng.Dispose()
    $config = "JWT_SECRET=$jwtSecret`nADMIN_EMAIL=admin@stillarcfunding.com`nADMIN_PASSWORD=$initialPassword`n"
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot '.env'), $config, (New-Object Text.UTF8Encoding($false)))
    Write-Host "First login: admin@stillarcfunding.com" -ForegroundColor Green
    Write-Host "Temporary password: $initialPassword" -ForegroundColor Yellow
    Write-Host 'Keep this password locally. Change it in Settings after signing in.'
}
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Build/start failed. The output above contains the cause.' }
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    try {
        $r = Invoke-RestMethod 'http://localhost:8765/api/health' -TimeoutSec 2
        if ($r.ok) { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 2
}
if (-not $ready) { docker compose logs --tail 50 app; throw 'App did not become ready; see the logs above.' }
Write-Host 'LendDesk is ready at http://localhost:8765' -ForegroundColor Green
Start-Process 'http://localhost:8765'
