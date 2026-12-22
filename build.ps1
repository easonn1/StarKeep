param([string]$Python = "python")
$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
New-Item -ItemType Directory -Force -Path tmp | Out-Null
$env:PYTHONDONTWRITEBYTECODE='1'
& $Python -m unittest -v
if ($LASTEXITCODE) {throw "测试失败"}
& $Python -m PyInstaller --noupx --onefile --noconsole --name StarKeep --icon "$PSScriptRoot/docs/StarKeep.ico" --add-data "$PSScriptRoot/docs/check.png:docs" --add-data "$PSScriptRoot/docs/up.png:docs" --add-data "$PSScriptRoot/docs/down.png:docs" --add-data "$PSScriptRoot/notices:notices" --specpath "$PSScriptRoot/tmp" --workpath "$PSScriptRoot/tmp/build" --distpath "$PSScriptRoot" --noconfirm --clean app.py
if ($LASTEXITCODE) {throw "构建失败"}
$hash=(Get-FileHash -LiteralPath StarKeep.exe -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  StarKeep.exe" | Set-Content -Encoding ascii -LiteralPath SHA256SUMS.txt
