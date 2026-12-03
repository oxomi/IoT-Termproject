# Local dev setup (Windows): create PostgreSQL role/databases and write .env
# Usage (labgpu-app folder):  powershell -ExecutionPolicy Bypass -File scripts\setup_local_db.ps1
$ErrorActionPreference = "Stop"
$psql = "C:\Program Files\PostgreSQL\16\bin\psql.exe"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"

function Read-Secret([string]$prompt) {
    $s = Read-Host -Prompt $prompt -AsSecureString
    [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}
function New-Token { -join ((1..48) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) }) }

if (Test-Path $envFile) { Write-Host ".env already exists: $envFile (delete it to recreate)"; exit 1 }

$pgPass = Read-Secret "postgres superuser password"
$appPass = Read-Secret "new password for app user 'labgpu' (letters/numbers)"
if ($appPass -notmatch '^[A-Za-z0-9_]{8,}$') { Write-Host "Use 8+ letters/numbers/_ only."; exit 1 }

$env:PGPASSWORD = $pgPass
try {
    $exists = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='labgpu'"
    if ($exists -eq "1") {
        & $psql -U postgres -h localhost -c "ALTER USER labgpu WITH PASSWORD '$appPass';" | Out-Null
    } else {
        & $psql -U postgres -h localhost -c "CREATE USER labgpu WITH PASSWORD '$appPass';" | Out-Null
    }
    foreach ($db in "labgpu", "labgpu_test") {
        $has = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"
        if ($has -ne "1") { & $psql -U postgres -h localhost -c "CREATE DATABASE $db OWNER labgpu;" | Out-Null }
    }
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

$content = @"
DATABASE_URL=postgresql+psycopg://labgpu:$appPass@localhost:5432/labgpu
TEST_DATABASE_URL=postgresql+psycopg://labgpu:$appPass@localhost:5432/labgpu_test
SESSION_SECRET=$(New-Token)
AGENT_TOKEN=$(New-Token)
AGENT_TOKENS=mock-server-01=$(New-Token)
SESSION_HTTPS_ONLY=false
"@
[IO.File]::WriteAllText($envFile, $content, (New-Object Text.UTF8Encoding $false))
Write-Host "OK: databases labgpu, labgpu_test ready; wrote $envFile"
