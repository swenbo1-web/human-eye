param(
    [Parameter(Mandatory)][string]$Output,
    [Parameter(Mandatory)][string]$PeerReceipt
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath('D:/HumanEye/runs/M6-036-POST032-PROFILE')
$destination = [IO.Path]::GetFullPath($Output)
$peerPath = [IO.Path]::GetFullPath($PeerReceipt)
foreach($candidate in @($destination,$peerPath)) {
    if (-not $candidate.StartsWith($root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Window evidence must stay under the owned 036 directory'
    }
}
$peer = Get-Content -LiteralPath $peerPath -Raw | ConvertFrom-Json
$slot = $peer.polls[0]
if ($slot.thread.id -ne '01a15a65-561c-7420-bc32-2fb6fd7dba41' -or
    $slot.thread.status.type -notin @('idle','notLoaded') -or $slot.latestTurn.status -ne 'completed' -or
    $peer.wake.reason -ne 'inactiveStatus') {
    throw 'The competing M4 task is still active'
}
$processes = @(Get-CimInstance Win32_Process -Filter "Name='blender.exe'")
$foreign = @($processes | Where-Object {
    $_.CommandLine -match 'm4_source_region_live|m4_surface_scan_compact|m4_active_observation.*qualification|m4_visual' -or
    $_.CommandLine -match 'M6-036-POST032-PROFILE|m6_scoped_batch_entry_035|m6_same_frame_scoped_batch_034|m6_bvh_work_credit_031|b32g-hook-001'
} | ForEach-Object {[int]$_.ProcessId})
if ($foreign.Count -ne 0) {throw 'A competing timing or stale 036 Blender process is present'}
$receipt = [ordered]@{
    cycle_id = 'M6-036-POST032-PROFILE'
    token = [Guid]::NewGuid().ToString('N')
    status = 'available'
    checked_utc = [DateTime]::UtcNow.ToString('o')
    m4_peer_receipt = [ordered]@{path=$peerPath; sha256=(Get-FileHash -LiteralPath $peerPath).Hash.ToLowerInvariant()}
    foreign_timed_native_pids = $foreign
    existing_other_blender = @($processes | ForEach-Object {
        [ordered]@{pid=$_.ProcessId; parent=$_.ParentProcessId; creation=$_.CreationDate; image=$_.ExecutablePath}
    })
}
$writer = [IO.StreamWriter]::new([IO.FileStream]::new($destination,[IO.FileMode]::CreateNew),[Text.UTF8Encoding]::new($false))
try {$writer.WriteLine(($receipt | ConvertTo-Json -Depth 10))} finally {$writer.Dispose()}
