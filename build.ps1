param([string]$Python = "python", [switch]$Winter)
$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
New-Item -ItemType Directory -Force -Path tmp | Out-Null
$env:PYTHONDONTWRITEBYTECODE='1'
$tests = @("test_app")
if ($Winter) { $tests += "test_winter" }
& $Python -m unittest -v @tests
if ($LASTEXITCODE) {throw "测试失败"}
$name = "StarKeep"
$entry = "app.py"
$icon = "$PSScriptRoot/docs/StarKeep.ico"
$checksum = "SHA256SUMS.txt"
$extra = @()
if ($Winter) {
    $name = "StarKeep-1zzz"
    $entry = "winter.py"
    $icon = "$PSScriptRoot/tmp/1zzz.ico"
    $checksum = "$name.sha256"
    $extra = @("--add-data", "$PSScriptRoot/winter_art/light.png:winter_art", "--add-data", "$PSScriptRoot/winter_art/dark.png:winter_art")
    @'
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from winter import emblem

app = QApplication([])
if not emblem(True).scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation).save("tmp/1zzz.ico"):
    raise OSError("1zzz.ico")
'@ | & $Python -
    if ($LASTEXITCODE) {throw "图标生成失败"}
}
& $Python -m PyInstaller --noupx --onefile --noconsole --name $name --icon $icon @extra --add-data "$PSScriptRoot/docs/check.png:docs" --add-data "$PSScriptRoot/docs/up.png:docs" --add-data "$PSScriptRoot/docs/down.png:docs" --add-data "$PSScriptRoot/notices:notices" --specpath "$PSScriptRoot/tmp" --workpath "$PSScriptRoot/tmp/build" --distpath "$PSScriptRoot" --noconfirm --clean $entry
if ($LASTEXITCODE) {throw "构建失败"}
if ($Winter) {
    & $Python verify_winter.py
    if ($LASTEXITCODE) {throw "打包资源检查失败"}
}
$hash=(Get-FileHash -LiteralPath "$name.exe" -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $name.exe" | Set-Content -Encoding ascii -LiteralPath $checksum
