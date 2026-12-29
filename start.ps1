# One-command Windows startup script for Tekdi Configurable RAG Assistant
# Works on a fresh Windows clone: checks Python/Node, creates .env & .venv,
# installs backend & frontend dependencies, builds React UI, seeds & evaluates
# the sample corpus, and launches FastAPI + MCP at http://127.0.0.1:8000.

[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$SkipEval,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

# Ensure we always run from the repository root even if invoked from elsewhere.
$RepoRoot = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Get-Location).Path
}
Set-Location -LiteralPath $RepoRoot

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

function Find-Python {
    # Skip broken WindowsApps Store stubs by actually executing a tiny version probe.
    $candidates = @(
        @{ Exe = "python"; Args = @() },
        @{ Exe = "py";     Args = @("-3") }
    )
    foreach ($c in $candidates) {
        $cmd = Get-Command $c.Exe -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        try {
            $out = & $c.Exe @($c.Args) -c "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -match "^3\.\d+$") {
                $parts = $out.Trim().Split(".")
                if ([int]$parts[1] -ge 10) {
                    return @{ Exe = $c.Exe; Args = $c.Args; Version = $out.Trim() }
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

Write-Host ""
Write-Host "=== Tekdi Configurable RAG Assistant (Windows Setup & Launch) ===" -ForegroundColor Cyan

# 1. Verify prerequisites (Python 3.10+ and Node.js / npm)
$sysPy = Find-Python
if (-not $sysPy) {
    Fail "Python 3.10 or newer was not found on PATH. Install Python from https://www.python.org/downloads/ (check 'Add python.exe to PATH') and re-run .\start.ps1."
}
Write-Host "    Using Python $($sysPy.Version) ($($sysPy.Exe) $($sysPy.Args -join ' '))" -ForegroundColor DarkGray

if (-not (Get-Command "node" -ErrorAction SilentlyContinue) -or -not (Get-Command "npm" -ErrorAction SilentlyContinue)) {
    Fail "Node.js (with npm) was not found on PATH. Install Node.js LTS from https://nodejs.org/ and re-run .\start.ps1."
}
$nodeVer = (& node --version 2>$null).Trim()
Write-Host "    Using Node.js $nodeVer" -ForegroundColor DarkGray

# 2. Ensure .env exists (never overwrites an existing .env)
if (-not (Test-Path -LiteralPath ".env") -and (Test-Path -LiteralPath ".env.example")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    Write-Host "    Created .env from .env.example (default offline mode, no API key required)." -ForegroundColor DarkCyan
}

# 3. Create / reuse local virtual environment and install Python packages when needed
Write-Host "1/5 Preparing Python virtual environment & dependencies..." -ForegroundColor Cyan
$venvDir = Join-Path $RepoRoot ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "    Creating .venv..." -ForegroundColor DarkCyan
    & $sysPy.Exe @($sysPy.Args) -m venv $venvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPython)) {
        Fail "Failed to create Python virtual environment at .venv."
    }
}

$reqFile = Join-Path $RepoRoot "requirements.txt"
$stampFile = Join-Path $venvDir ".requirements.sha256"
$reqHash = (Get-FileHash -LiteralPath $reqFile -Algorithm SHA256).Hash
$installedHash = if (Test-Path -LiteralPath $stampFile) { (Get-Content -LiteralPath $stampFile -Raw).Trim() } else { "" }

if ($installedHash -ne $reqHash) {
    Write-Host "    Installing Python packages from requirements.txt (first run may take 1-2 minutes)..." -ForegroundColor DarkCyan
    & $venvPython -m pip install --upgrade pip --quiet
    if ($LASTEXITCODE -ne 0) {
        Fail "Failed to upgrade pip inside .venv."
    }
    & $venvPython -m pip install -r $reqFile
    if ($LASTEXITCODE -ne 0) {
        Fail "Failed to install Python dependencies from requirements.txt."
    }
    Set-Content -LiteralPath $stampFile -Value $reqHash -NoNewline
} else {
    Write-Host "    Python dependencies already up to date." -ForegroundColor DarkGray
}

# 4. Install frontend packages (if missing) & build React + Vite + Tailwind app
Write-Host "2/5 Building React + Vite + Tailwind frontend..." -ForegroundColor Cyan
Push-Location -LiteralPath (Join-Path $RepoRoot "frontend")
try {
    if (-not (Test-Path -LiteralPath "node_modules")) {
        Write-Host "    Installing frontend dependencies..." -ForegroundColor DarkCyan
        if (Test-Path -LiteralPath "package-lock.json") {
            & npm ci
            if ($LASTEXITCODE -ne 0) {
                Write-Host "    npm ci failed; retrying with npm install..." -ForegroundColor Yellow
                & npm install
            }
        } else {
            & npm install
        }
        if ($LASTEXITCODE -ne 0) {
            Fail "Failed to install frontend npm dependencies."
        }
    }
    & npm run build
    if ($LASTEXITCODE -ne 0) {
        Fail "Frontend build (npm run build) failed."
    }
} finally {
    Pop-Location
}

# 5. Generate sample multi-format corpus
Write-Host "3/5 Generating multi-format sample corpus..." -ForegroundColor Cyan
& $venvPython "sample_data/generate_sample_docs.py"
if ($LASTEXITCODE -ne 0) {
    Fail "Failed to generate sample documents."
}

# 6. Index sample corpus & run evaluation harness (unless -SkipEval)
if (-not $SkipEval) {
    Write-Host "4/5 Indexing sample corpus & running evaluation harness..." -ForegroundColor Cyan
    & $venvPython -m app.eval.run_eval --use-live-db
    if ($LASTEXITCODE -ne 0) {
        Fail "Indexing / evaluation harness failed."
    }
} else {
    Write-Host "4/5 Skipping evaluation harness (-SkipEval set)." -ForegroundColor DarkGray
}

# 7. Friendly check if port is already busy
try {
    $tcp = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($tcp) {
        $procId = ($tcp | Select-Object -First 1).OwningProcess
        Fail "Port $Port is already in use (PID $procId). Stop that process or run .\start.ps1 -Port 8005."
    }
} catch {
    # Get-NetTCPConnection may be unavailable in restricted shells; proceed directly.
}

$url = "http://127.0.0.1:$Port"
Write-Host "5/5 Starting FastAPI (React UI + API + Streamable HTTP MCP) at $url ..." -ForegroundColor Green
Write-Host "    Swagger API Docs : $url/docs" -ForegroundColor DarkGray
Write-Host "    MCP HTTP Endpoint: $url/mcp" -ForegroundColor DarkGray
Write-Host "    Press Ctrl+C to stop the server." -ForegroundColor DarkGray
Write-Host ""

if (-not $NoBrowser) {
    try {
        Start-Job -ScriptBlock {
            param($target)
            Start-Sleep -Seconds 2
            Start-Process $target
        } -ArgumentList $url | Out-Null
    } catch {
        # Ignore if browser auto-open is disallowed in headless environments.
    }
}

& $venvPython -m uvicorn app.api.main:app --host 127.0.0.1 --port $Port
exit $LASTEXITCODE
