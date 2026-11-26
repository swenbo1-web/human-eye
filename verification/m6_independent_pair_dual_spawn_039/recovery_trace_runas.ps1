$ErrorActionPreference = 'Stop'
# This fixed command is launched only by root after the user's UAC coordination.
# It never elevates the experiment parent, accepts a command, or changes policy.
$collectorPython = 'D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe'
$collectorSource = 'C:/Users/Administrator/.codex/worktrees/m6-model-selection/hefe/verification/m6_independent_pair_dual_spawn_039/recovery_trace_collector.py'
$collectorConfig = 'D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/recovery/trace/generations/repair_002/control/SERVICE_CONFIG.json'
if (-not (Test-Path -LiteralPath $collectorConfig)) { throw 'Prepare and freeze the fixed collector configuration first.' }
$collectorArgs = '-I -B "' + $collectorSource + '" --serve'
$collectorProcess = Start-Process -FilePath $collectorPython -ArgumentList $collectorArgs -Verb RunAs -WindowStyle Hidden -PassThru
[pscustomobject]@{ pid = $collectorProcess.Id; source = $collectorSource; python = $collectorPython; ordinary_parent_elevated = $false } | ConvertTo-Json -Compress
