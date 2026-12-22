import os
import tempfile
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import engine
from winter import WinterWindow


class TestWinter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir="tmp")
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).absolute()
        c = engine.defaults(root)
        c["manual"] = ["octocat/Hello-World"]
        self.w = WinterWindow(root / "settings.json", c)
        self.w.show()
        self.qt.processEvents()

    def tearDown(self):
        self.w.tray.hide()
        self.w.hide()
        self.w.deleteLater()
        self.qt.processEvents()

    def test_themes(self):
        w = self.w
        self.assertIn("1zzz", w.windowTitle())
        light = w.windowIcon().pixmap(96).toImage()
        self.assertFalse(light.isNull())
        self.assertEqual(light.pixelColor(0, 0).alpha(), 0)
        w.search.setText("octocat")
        w.dark.click()
        self.assertNotEqual(light, w.windowIcon().pixmap(96).toImage())
        self.assertEqual(w.tray.icon().cacheKey(), w.windowIcon().cacheKey())
        self.assertEqual(w.search.text(), "octocat")
        self.assertTrue(engine.read(w.path)["dark"])
        self.assertFalse(w.c["auto"])
        w.dark.click()
        self.assertEqual(w.windowIcon().pixmap(96).toImage(), light)

    def test_switch(self):
        w = self.w
        for i in [1, 2, 3, 0]:
            w.nav[i].click()
            self.assertEqual(w.pages.currentIndex(), i)
        box = w.table.cellWidget(0, 4)
        QTest.mouseClick(box, Qt.LeftButton)
        self.assertFalse(engine.selected(w.c))
        QTest.mouseClick(w.table.cellWidget(0, 4), Qt.LeftButton)
        self.assertEqual(engine.selected(w.c), ["octocat/Hello-World"])

    def test_palette(self):
        w = self.w
        w.c["manual"] += ["example/other"]
        w.c["status"] = {"octocat/hello-world": "已同步", "example/other": "失败"}
        for dark in [False, True]:
            if w.c["dark"] != dark:
                w.dark.click()
            w.refresh()
            colors = w.colors
            for k in range(4):
                w.go(k)
                self.assertIn(colors.primary, w.styleSheet())
                self.assertNotIn("#4065eb", w.styleSheet())
            self.assertEqual(
                w.table.item(0, 3).foreground().color().name(), colors.accent
            )
            self.assertEqual(
                w.table.item(1, 3).foreground().color().name(), colors.error
            )
            self.assertEqual(
                w.table.cellWidget(0, 0)
                .findChild(type(w.portrait), "avatar")
                .styleSheet(),
                w.table.cellWidget(1, 0)
                .findChild(type(w.portrait), "avatar")
                .styleSheet(),
            )

    def test_small_assets(self):
        from PySide6.QtGui import QImage

        from winter import ART

        for name in ["light.png", "dark.png"]:
            path = ART / name
            self.assertEqual(QImage(str(path)).width(), 264)
            self.assertLess(path.stat().st_size, 300 * 1024)
