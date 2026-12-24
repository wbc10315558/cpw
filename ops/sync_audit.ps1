# Pull the server-side /var/log/bd-ops transcripts into ops/audit/remote.
# Optional restore script: the delivery-time scheduled task "CPW-BD-Audit-Mirror"
# was removed after delivery; re-register only if you want continuous mirroring.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$remoteParent = Join-Path $root 'ops\audit\remote'
$log = Join-Path $root 'ops\audit\sync.log'
New-Item -ItemType Directory -Force -Path $remoteParent | Out-Null
$ts = (Get-Date).ToString('o')
& scp -r -q -o BatchMode=yes -o ConnectTimeout=15 bigdata:/var/log/bd-ops $remoteParent 2>> $log
$rc = $LASTEXITCODE
$count = 0
$dir = Join-Path $remoteParent 'bd-ops'
if (Test-Path $dir) { $count = (Get-ChildItem -Recurse -File $dir | Measure-Object).Count }
Add-Content -Path $log -Value "$ts mirror_rc=$rc files=$count" -Encoding UTF8
exit $rc
