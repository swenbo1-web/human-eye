param(
    [Parameter(Mandatory)][string]$Peer,
    [Parameter(Mandatory)][string]$Output
)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN')
foreach($candidate in @($Peer,$Output)) {
    if (-not [IO.Path]::GetFullPath($candidate).StartsWith($root + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) {
        throw 'Schedule evidence must remain under 038'
    }
}
$doc=Get-Content -Raw -LiteralPath $Peer|ConvertFrom-Json
$slot=$doc.polls[0]
if($slot.thread.id -ne '01a15a65-561c-7420-bc32-2fb6fd7dba41' -or $doc.wake.reason -ne 'inactiveStatus' -or
    $slot.thread.status.type -notin @('idle','notLoaded') -or $slot.latestTurn.status -ne 'completed'){
    throw 'M4 timing peer is not confirmed inactive'
}
$rows=@(Get-CimInstance Win32_Process -Filter "Name='blender.exe' OR Name='python.exe'")
$matching=@($rows|Where-Object {
    $_.CommandLine -match 'm4_source_region_live|m4_surface_scan_compact|m4_active_observation.*qualification|m4_visual|b32g-hook-001|M6-038-NEAREST-WINDOWS-SPAWN|m6_nearest_windows_spawn_038'
}|ForEach-Object {[int]$_.ProcessId})
if($matching.Count -ne 0){throw 'Competing timing process or old 038 process'}
$doc=[ordered]@{cycle_id='M6-038-NEAREST-WINDOWS-SPAWN';status='available';time_unix=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000;
    peer_status=$slot.thread.status.type;peer_sha256=(Get-FileHash -LiteralPath $Peer).Hash.ToLowerInvariant();
    matching_pids=$matching;other_blender_pids=@($rows|Where-Object Name -eq 'blender.exe'|ForEach-Object {[int]$_.ProcessId})}
$stream=[IO.StreamWriter]::new([IO.FileStream]::new([IO.Path]::GetFullPath($Output),[IO.FileMode]::CreateNew),[Text.UTF8Encoding]::new($false))
try {$stream.WriteLine(($doc|ConvertTo-Json -Depth 6))} finally {$stream.Dispose()}
