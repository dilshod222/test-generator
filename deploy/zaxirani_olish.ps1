# Serverdagi oxirgi zaxirani shu kompyuterga ko'chiradi. Bu yerda ham oxirgi 7 nusxa qoladi.
param([Parameter(Mandatory)][string]$Server, [string]$Kalit = "$HOME\.ssh\test_generator", [string]$Papka)
$ErrorActionPreference = 'Stop'
if (-not $Papka) { $Papka = Join-Path (Split-Path $PSScriptRoot) 'server_zaxira' }
$ssh = '-i', $Kalit, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20'
$kun = (& ssh @ssh $Server "sudo ls /opt/test-generator/deploy/zaxira | grep '^20' | tail -1").Trim()
if (-not $kun) { throw 'Serverda zaxira topilmadi' }
New-Item -ItemType Directory -Force $Papka | Out-Null
$fayl = Join-Path $Papka "$kun.tar"
if (Test-Path $fayl) { "Bugungi nusxa bor: $fayl"; exit }
cmd /c "ssh -i `"$Kalit`" -o BatchMode=yes $Server `"sudo tar -C /opt/test-generator/deploy/zaxira -cf - $kun`" > `"$fayl.qisman`""
if ($LASTEXITCODE -ne 0) { Remove-Item "$fayl.qisman"; throw 'Nusxa olinmadi' }
& "$env:SystemRoot\System32\tar.exe" -tf "$fayl.qisman" | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Nusxa buzuq' }
Move-Item "$fayl.qisman" $fayl
Get-ChildItem $Papka -Filter '20*.tar' | Sort-Object Name -Descending | Select-Object -Skip 7 | Remove-Item
"Olindi: $fayl"
