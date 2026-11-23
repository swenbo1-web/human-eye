param(
    [Parameter(Mandatory)][string]$Output,
    [string]$PriorFormal = 'D:/he_m4_source_region_live_bounds_qualification_001'
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot)
$destination = [IO.Path]::GetFullPath($Output)
if (-not $destination.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Window receipt must stay in the owned 028 directory'
}
$start = Get-Item -LiteralPath (Join-Path $PriorFormal 'FORMAL_START.json')
$finish = Get-Item -LiteralPath (Join-Path $PriorFormal 'FORMAL_END.json')
$opening = Get-Content -LiteralPath $start.FullName -Raw | ConvertFrom-Json
$closed = Get-Content -LiteralPath $finish.FullName -Raw | ConvertFrom-Json
$released = @($closed.budget.records |
    Where-Object {$_.claim.kind -eq 'Blender_start'} |
    ForEach-Object {$_.settlement.pid})
$processes = @(Get-CimInstance Win32_Process -Filter "Name='blender.exe'")
$foreign = @($processes | Where-Object {
    $_.CommandLine -match 'm4_source_region_live_bounds_qualification_001|m4_surface_scan_compact_facts_001' -or
    $_.ProcessId -in $released
} | ForEach-Object {[int]$_.ProcessId})
$available = $opening.started_ns -lt $closed.closed_ns -and
    $closed.results.RAIL -eq 'passed' -and $closed.results.ASSEMBLY -eq 'passed' -and
    $released.Count -eq 2 -and $foreign.Count -eq 0
$coordination = [ordered]@{
    m4_formal_closed = [bool]$available
    m4_formal_results = $closed.results
    m4_formal_controller_pid = $opening.pid
    m4_formal_native_pids = $released
    foreign_timed_native_pids = $foreign
    other_existing_blender_processes = @($processes | ForEach-Object {
        [ordered]@{pid=$_.ProcessId; parent=$_.ParentProcessId; creation=$_.CreationDate; image=$_.ExecutablePath}
    })
    formal_start = [ordered]@{path=$start.FullName; sha256=(Get-FileHash -LiteralPath $start.FullName).Hash.ToLowerInvariant()}
    formal_end = [ordered]@{path=$finish.FullName; sha256=(Get-FileHash -LiteralPath $finish.FullName).Hash.ToLowerInvariant()}
}
$status = if ($available) {'available'} else {'occupied_or_unverified'}
$record = [ordered]@{
    cycle_id = 'M6-BOUNDED-SURFACE-SCAN-LIVE-028'
    token = [Guid]::NewGuid().ToString('N')
    checked_utc = [DateTime]::UtcNow.ToString('o')
    status = $status
    coordination = $coordination
    scope = 'existing serial QA coordination, original M4 formal-close receipt and live PID check'
}
$mode = [IO.FileMode]::CreateNew
$writer = [IO.StreamWriter]::new([IO.FileStream]::new($destination,$mode),[Text.UTF8Encoding]::new($false))
try {$writer.WriteLine(($record | ConvertTo-Json -Depth 10))} finally {$writer.Dispose()}
if (-not $available) {throw 'The existing Blender QA window has not been released'}
