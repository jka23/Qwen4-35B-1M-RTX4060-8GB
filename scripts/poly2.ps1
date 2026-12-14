# Windows PowerShell 5.1+ | use a separate shell for this test server.
[CmdletBinding()]
param(
    [ValidateSet('Plan', 'Start', 'Status', 'Stop', 'Check')][string]$Action = 'Plan',
    [ValidateSet('A6', 'M1', 'M2', 'M3')][string]$Profile = 'M3',
    [string]$Bundle,
    [string]$Models,
    [switch]$VerifyHashes
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$aliasName = 'qwen4-35b-a3b-gsq-rco-iq3_xxs-poly2'
$port = 18212
$baseUrl = "http://127.0.0.1:$port"
$localRoot = Join-Path (Split-Path -Parent $PSScriptRoot) 'artifacts'
$record = Join-Path $localRoot 'test-server.json'
$context = if ($Profile -eq 'A6') { 262144 } else { 1048576 }
$diskMiB = if ($Profile -eq 'A6') { 4096 } else { 16384 }
$hostMiB = if ($Profile -in 'M2', 'M3') { 1024 } else { 2048 }
$swaps = if ($Profile -in 'M2', 'M3') { '32' } else { 'auto' }
$score = if ($Profile -eq 'M3') { 'max' } else { 'mean' }
$mainName = 'Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf'
$pleName = 'Qwen4-35B-A3B-abliterated-UD-Q4_K_XL-00002-of-00002.gguf'

function Get-TestListener {
    $listeners = @(Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -eq $port })
    if ($listeners.Count -eq 0) { return }
    if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1') {
        throw 'Test port is in use by an unexpected listener.'
    }
    return $listeners[0]
}

function Get-TestOwner {
    $listener = Get-TestListener
    if (!$listener -or !(Test-Path -LiteralPath $record -PathType Leaf)) {
        throw 'No test server owned by this checkout.'
    }
    $saved = Get-Content -LiteralPath $record -Raw -Encoding UTF8 | ConvertFrom-Json
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
    if (!$owner -or $owner.ExecutablePath -ne $saved.python -or
        !$owner.CommandLine.Contains($saved.server) -or !$owner.CommandLine.Contains($saved.log) -or
        !$owner.CommandLine.Contains(" --port $port ") -or
        !$owner.CommandLine.Contains(" --model-alias $aliasName ")) {
        throw 'Listener identity does not match the saved test launch.'
    }
    return Get-Process -Id $owner.ProcessId
}

if ($Action -eq 'Plan') {
    [pscustomobject]@{
        Profile = $Profile; Context = $context; HostMiB = $hostMiB; DiskMiB = $diskMiB
        Swaps = $swaps; Score = $score; TestAPI = "$baseUrl/v1"
        Main = $mainName; PLE = $pleName
    }
    return
}

if ($Action -in 'Status', 'Stop') {
    $proc = Get-TestOwner
    $client = New-Object System.Net.WebClient
    $client.Proxy = $null
    try {
        $state = $client.DownloadString("$baseUrl/v1/status") | ConvertFrom-Json
        if ($state.model -ne $aliasName) { throw 'Unexpected model.' }
        if ($Action -eq 'Status') {
            [pscustomobject]@{
                Loaded = $state.loaded; Context = $state.context.native
                Active = $state.activity.in_flight; LastTimings = $state.last_timings
            } | ConvertTo-Json -Depth 4
            return
        }
        if ($state.activity.in_flight -ne 0) { throw 'Busy. Wait until the request has finished.' }
        if ($proc.HasExited -or (Get-TestOwner).Id -ne $proc.Id) { throw 'Server changed.' }
        if ($state.loaded) {
            $client.Headers['Content-Type'] = 'application/json'
            $reply = $client.UploadString("$baseUrl/unload", 'POST', '{}') | ConvertFrom-Json
            if ($reply.status -ne 'unloaded') { throw 'Unload refused.' }
        }
        $after = $client.DownloadString("$baseUrl/v1/status") | ConvertFrom-Json
        if ($after.loaded -or $after.activity.in_flight -ne 0 -or $after.model -ne $aliasName) {
            throw 'Server became active again.'
        }
        if (!$proc.HasExited -and (Get-TestOwner).Id -eq $proc.Id) {
            Stop-Process -InputObject $proc -ErrorAction Stop
        }
        Write-Output 'Test worker unloaded and test frontend stopped.'
    } finally { $client.Dispose() }
    return
}

if (!$Bundle -or !$Models) { throw 'Supply -Bundle and -Models for Check or Start.' }
$dist = (Resolve-Path -LiteralPath $Bundle).Path
$modelRoot = (Resolve-Path -LiteralPath $Models).Path
$tools = Join-Path $dist 'tools\polystrata'
$server = Join-Path $tools 'server.py'
$source = Join-Path $dist 'backends\polystrata'
$worker = Join-Path $dist 'workers\polystrata\strata-poly.exe'
$python = Join-Path $dist 'runtime\python\python.exe'
$model = Join-Path $modelRoot $mainName
$ple = Join-Path $modelRoot $pleName
foreach ($file in $model, $ple, $python, $server, $worker) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing file $file" }
}
if ((Get-Item -LiteralPath $model).Length -ne 15537914144 -or
    (Get-Item -LiteralPath $ple).Length -ne 11520258240) { throw 'Unexpected GGUF size.' }
if ($VerifyHashes) {
    if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne
        '8c10000e08a4c97def0fdddf0aeda3bb9c801c832eb256d56aee03c0b5e4b4f3' -or
        (Get-FileHash -LiteralPath $ple -Algorithm SHA256).Hash -ne
        '419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4') {
        throw 'Unexpected GGUF SHA-256.'
    }
}
if ($Action -eq 'Check') { Write-Output 'Bundle layout and weight checks passed.'; return }

if (Get-TestListener) { throw 'Dedicated test port already in use.' }
if (Get-Process -Name 'strata', 'strata-poly' -ErrorAction SilentlyContinue) {
    throw 'Another Strata worker is running. No action taken.'
}
$cards = @(& nvidia-smi --query-gpu=uuid,name,memory.free --format=csv,noheader,nounits |
    Where-Object { $_ -match 'RTX 4060 Laptop GPU' })
if ($LASTEXITCODE -ne 0 -or $cards.Count -ne 1) { throw 'Expected one RTX 4060 Laptop GPU.' }
$gpu, $gpuName, $free = $cards[0] -split ',\s*'
if ($gpu -notmatch '^GPU-' -or [int]$free -lt 6700) { throw 'Need at least 6700 MiB of free VRAM.' }
$space = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($localRoot)).AvailableFreeSpace
if ($space -lt ($diskMiB * 1MB + 5GB)) { throw 'Insufficient free space for KV and working files.' }

$run = Join-Path $localRoot ([guid]::NewGuid().ToString('N'))
$log = Join-Path $run 'engine.log'
$store = (New-Item -ItemType Directory -Path (Join-Path $run 'kv-store') -Force).FullName
$cache = Join-Path $run 'tokenizer-cache'
$previous = @{}
$settings = @{
    STRATA_KEEP_LEFTOVERS = '1'; STRATA_POLY_MIRROR = '0'; STRATA_QWEN4_PLE_AHEAD = '1'
    PYTHONIOENCODING = 'utf-8'; TEMP = $run; TMP = $run
}
try {
    foreach ($key in $settings.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, $settings[$key], 'Process')
    }
    $export = 'from assets import tokenizer_path; from pathlib import Path; import sys; print(tokenizer_path(Path(sys.argv[1]), Path(sys.argv[2]), prepare=True, cache=Path(sys.argv[3])))'
    Push-Location -LiteralPath $tools
    try {
        $tokenizer = & $python -B -c $export $model $source $cache | Select-Object -Last 1
        if ($LASTEXITCODE -ne 0 -or !$tokenizer) { throw 'Tokenizer export failed.' }
    } finally { Pop-Location }
    $flags = @(
        '--source', $source, '--worker', $worker, '--model', $model, '--tokenizer', $tokenizer,
        '--backend', 'cuda', '--gpu', $gpu, '--host', '127.0.0.1', '--port', "$port",
        '--model-alias', $aliasName, '--context', "$context", '--budget', '16384', '--reserve', '2048',
        '--host-mib', "$hostMiB", '--kv-type', 'q8_0', '--prefill', '1024', '--max-tokens', '1024',
        '--thinking-mode', 'off', '--concurrency', '1', '--retained-sessions', '1',
        '--cache-min-tokens', '2048', '--mtp-drafts', '3', '--vram-reserve-mib', '512',
        '--log', $log, '--disk-path', $store, '--disk-mib', "$diskMiB"
    )
    if ($score -eq 'max') { $flags += @('--score-agg', 'max') }
    $flags += @('--', '--ple-gguf', $ple, '--ple-direct', '--ram-experts-mib', '2500')
    if ($swaps -ne 'auto') { $flags += @('--expert-swaps', $swaps) }
    & $python -B -u $server --dry-run @flags | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'KVMem preflight rejected these options.' }
    if (Get-TestListener) { throw 'Test port taken during preflight.' }
    @{ python = $python; server = $server; log = $log } |
        ConvertTo-Json | Set-Content -LiteralPath $record -Encoding UTF8
    Write-Output "Starting $Profile in this console. Test URL $baseUrl/v1"
    & $python -B -u $server @flags
} finally {
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
    }
}
