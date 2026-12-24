# Local helper: fetch validation reports + state + hive status from bigdata into data-pipeline/reports/server
$ErrorActionPreference = "Stop"
Set-Location F:\bd
if (Test-Path data-pipeline\reports\server) { Remove-Item -Recurse -Force data-pipeline\reports\server }
New-Item -ItemType Directory -Force -Path data-pipeline\reports\server | Out-Null
python ops/bd.py get /data/cpw/reports data-pipeline\reports\server\reports | Out-Null
python ops/bd.py get /data/cpw/state data-pipeline\reports\server\state | Out-Null
python ops/bd.py get /data/cpw/out data-pipeline\reports\server\out | Out-Null
python ops/bd.py get /data/cpw/logs/hive/status.tsv data-pipeline\reports\server\hive_status.tsv | Out-Null
New-Item -ItemType Directory -Force -Path data-pipeline\reports\server\logs | Out-Null
python ops/bd.py get /data/cpw/logs/mysql_load.json data-pipeline\reports\server\logs\mysql_load.json | Out-Null
python ops/bd.py get /data/cpw/logs/validate.out data-pipeline\reports\server\logs\validate.out | Out-Null
foreach ($f in @("score_and_format","forecast","quality","build_street_hbase")) {
  python ops/bd.py get "/data/cpw/logs/py/$f.out" "data-pipeline\reports\server\logs\py_$f.out" | Out-Null
}
Get-ChildItem data-pipeline\reports\server -Recurse -File | Select-Object FullName,Length | Format-Table -AutoSize | Out-String -Width 200
