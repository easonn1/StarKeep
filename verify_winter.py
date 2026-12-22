"""检查冬至版最终归档，防止再次打入整张原图。"""

from PyInstaller.archive.readers import CArchiveReader
from PySide6.QtGui import QImage

archive = CArchiveReader("StarKeep-1zzz.exe")
assets = {k.replace(chr(92), "/"): k for k in archive.toc if "winter_art" in k}
if set(assets) != {"winter_art/light.png", "winter_art/dark.png"}:
    raise ValueError(f"主题资源列表异常 {assets}")
for path, key in assets.items():
    data = archive.extract(key)
    image = QImage.fromData(data)
    print(path, image.size(), len(data))
    if image.width() != 264 or image.height() != 264 or len(data) > 300 * 1024:
        raise ValueError(f"主题资源尺寸或容量超出预期 {path}")
