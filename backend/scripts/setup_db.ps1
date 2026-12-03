<#
.SYNOPSIS
  One-shot PostgreSQL setup for OmniNotary (Step B of Part 2).
  - creates role "omninotary" (LOGIN, CREATEDB) with a strong random password
  - creates database "omninotary" owned by it
  - CREATE EXTENSION btree_gist in omninotary and template1 (so test DBs inherit it)
  - writes DB_PASSWORD / DB_PORT / DB_HOST into backend/.env (never committed)
  - runs migrate and verifies the exclusion constraint + journal triggers

.EXAMPLE
  cd backend
  powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1            # prompts for the postgres password
  powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1 -Port 7000 -SuperPassword 'xxx'
#>
param(
    [string]$PgHost = "localhost",
    [int]$Port = 7000,
    [string]$SuperUser = "postgres",
    [string]$SuperPassword = "",
    [string]$DbName = "omninotary",
    [string]$DbUser = "omninotary",
    [string]$EnvFile = "",
    [switch]$SkipMigrate
)
$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
if (-not $EnvFile) { $EnvFile = Join-Path $backend ".env" }

$psql = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
if (-not $psql) { throw "psql.exe not found under C:\Program Files\PostgreSQL\<version>\bin" }

if (-not $SuperPassword) {
    $sec = Read-Host "Password for PostgreSQL superuser '$SuperUser'" -AsSecureString
    $SuperPassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
$env:PGPASSWORD = $SuperPassword

function Invoke-Psql([string]$db, [string]$sql) {
    $out = & $psql -h $PgHost -p $Port -U $SuperUser -d $db -v ON_ERROR_STOP=1 -w -tA -c $sql 2>&1
    if ($LASTEXITCODE -ne 0) { throw "psql failed on '$db': $out" }
    return $out
}

# Strong random password (letters + digits only, so no quoting issues in SQL / .env)
$chars = [char[]]((48..57) + (65..90) + (97..122))
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 40; $rng.GetBytes($bytes)
$dbPassword = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })

$exists = Invoke-Psql "postgres" "SELECT 1 FROM pg_roles WHERE rolname = '$DbUser';"
if ($exists -eq "1") {
    Invoke-Psql "postgres" "ALTER ROLE $DbUser WITH LOGIN CREATEDB PASSWORD '$dbPassword';" | Out-Null
    Write-Host "Role $DbUser existed: password rotated."
} else {
    Invoke-Psql "postgres" "CREATE ROLE $DbUser WITH LOGIN CREATEDB PASSWORD '$dbPassword';" | Out-Null
    Write-Host "Role $DbUser created."
}
$dbExists = Invoke-Psql "postgres" "SELECT 1 FROM pg_database WHERE datname = '$DbName';"
if ($dbExists -ne "1") {
    Invoke-Psql "postgres" "CREATE DATABASE $DbName OWNER $DbUser ENCODING 'UTF8';" | Out-Null
    Write-Host "Database $DbName created."
}
Invoke-Psql $DbName "CREATE EXTENSION IF NOT EXISTS btree_gist;" | Out-Null
Invoke-Psql "template1" "CREATE EXTENSION IF NOT EXISTS btree_gist;" | Out-Null
Write-Host "btree_gist enabled in $DbName and template1."

# Write credentials into .env (create from .env.example if missing)
if (-not (Test-Path $EnvFile)) { Copy-Item (Join-Path $backend ".env.example") $EnvFile }
$lines = Get-Content $EnvFile
$set = @{ "DB_PASSWORD" = $dbPassword; "DB_PORT" = "$Port"; "DB_HOST" = $PgHost; "DB_NAME" = $DbName; "DB_USER" = $DbUser }
foreach ($k in $set.Keys) {
    if ($lines -match "^$k=") { $lines = $lines -replace "^$k=.*", "$k=$($set[$k])" } else { $lines += "$k=$($set[$k])" }
}
[IO.File]::WriteAllLines($EnvFile, $lines, (New-Object Text.UTF8Encoding $false))
Write-Host "Credentials written to $EnvFile (git-ignored)."

if (-not $SkipMigrate) {
    Push-Location $backend
    try {
        & .\.venv\Scripts\python.exe manage.py migrate --noinput
        if ($LASTEXITCODE -ne 0) { throw "migrate failed" }
    } finally { Pop-Location }
    $c = Invoke-Psql $DbName "SELECT conname FROM pg_constraint WHERE conname = 'appointment_no_notary_overlap';"
    $t = Invoke-Psql $DbName "SELECT string_agg(tgname, ',' ORDER BY tgname) FROM pg_trigger WHERE tgrelid = 'notary_notaryjournalentry'::regclass AND NOT tgisinternal;"
    Write-Host "Exclusion constraint: $c"
    Write-Host "Journal triggers:     $t"
    if ($c -ne "appointment_no_notary_overlap" -or $t -notmatch "notary_journal_immutable") { throw "Verification failed" }
    Write-Host "Database ready."
}
