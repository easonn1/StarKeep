import logging
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication

import app
import engine as e


class Checks(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir="tmp")
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.c = e.defaults(self.root)
        self.c.update(
            manual=["o/example"], stars=["o/example", "x/tools"], paused=["x/tools"]
        )

    def release(self, i):
        p = self.root / f"example v{i} Latest"
        p.mkdir()
        (p / "a.zip").write_bytes(b"abc")
        e.write(
            p / "release_info.json",
            {
                "repo": "o/example",
                "tag": f"v{i}",
                "published_at": f"2025-01-0{i}T00:00:00Z",
                "assets": [{"name": "a.zip", "size": 3}],
            },
        )
        return p

    def test_selection(self):
        self.assertEqual(e.selected(self.c), ["o/example"])
        self.assertEqual(e.repo("https://github.com/owner/repo.git"), "owner/repo")
        for x in ["../repo", "aa/..", "x/CON", "x/r:e", "bad", "a/re.po."]:
            with self.assertRaises(ValueError):
                e.repo(x)

    def test_assets(self):
        for x in ["tool-x64-setup.exe", "win-amd64.msi", "app-x86_64.msix"]:
            self.assertTrue(e.win(x))
        for x in [
            "tool.exe",
            "linux-x64.zip",
            "windows-arm64.exe",
            "darwin-x64.exe",
            "tool-x64.exe.sha256",
        ]:
            self.assertFalse(e.win(x))

    def test_history(self):
        a = self.release(1)
        b = self.release(2)
        self.release(3)
        self.assertEqual(set(e.old(self.root, 1)), {a, b})
        self.assertEqual(e.old(self.root, 2), [a])
        self.assertEqual(e.old(self.root, 0), [])
        self.assertEqual(e.old(self.root, 1, "o/example"), [])
        (a / "notes.txt").touch()
        self.assertEqual(e.old(self.root, 1), [b])
        (self.root / "example v3 Latest/a.zip").unlink()
        self.assertFalse(e.old(self.root, 1))

    def test_duplicates(self):
        self.release(1)
        b = self.release(2)
        self.assertEqual(len(e.duplicates(self.root)), 1)
        (b / "a.zip").write_bytes(b"xyz")
        self.assertFalse(e.duplicates(self.root))

    def test_schedule(self):
        self.assertFalse(e.due(self.c, "2026-01-01 10:00"))
        self.c.update(auto=True, time="10:00")
        self.assertTrue(e.due(self.c, "2026-01-01 10:00"))
        self.c.update(last="2026-01-01")
        self.assertFalse(e.due(self.c, "2026-01-01 10:00"))

    def test_backup(self):
        self.c.update(git=False, mode=1)
        data = {
            "tag_name": "v1",
            "zipball_url": "https://api.github.com/test",
            "published_at": "2026-04-01T00:00:00Z",
            "assets": [],
        }

        def download(url, path, *args):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("a", "abc")
            return True

        with (
            patch.object(e, "latest", return_value=data),
            patch.object(e, "download_file", side_effect=download),
        ):
            self.assertTrue(
                e.release(self.root, "o/example", self.c, logging.getLogger())
            )
            self.assertFalse(
                e.release(self.root, "o/example", self.c, logging.getLogger())
            )
            data.update(tag_name="v2", published_at="2026-05-01T00:00:00Z")
            e.release(self.root, "o/example", self.c, logging.getLogger())
            self.assertEqual(len(e.old(self.root, 1, "o/example")), 1)

    def test_ui(self):
        qt = QApplication.instance() or QApplication([])
        w = app.Window(self.root / "settings.json", self.c)
        w.show()
        qt.processEvents()
        self.assertEqual(w.table.rowCount(), 2)
        w.search.setText("tools")
        self.assertEqual(w.table.rowCount(), 1)
        w.nav[3].click()
        self.assertEqual(w.pages.currentIndex(), 3)
        w.dark.click()
        self.assertTrue(w.c["dark"])
        w.hide()
        w.tray.hide()
        w.deleteLater()
        qt.processEvents()

    def test_recycle(self):
        p = self.release(1)
        self.release(2)
        with patch.object(e, "QFile") as f:
            f.moveToTrash.return_value = True
            e.recycle(self.root, 1, [p])
            f.moveToTrash.assert_called_once_with(str(p))

    def test_incomplete(self):
        a = self.release(1)
        p = self.release(2)
        info = p / "release_info.json"
        meta = e.read(info)
        e.write(info, dict(meta, pending=True))
        self.assertFalse(e.old(self.root, 1))
        e.write(info, dict(meta, sha256={"a.zip": "incorrect"}))
        self.assertFalse(e.old(self.root, 1))
        with self.assertRaises(ValueError):
            e.recycle(self.root, 1, [a])

    def test_no_release(self):
        self.c.update(git=False)
        with patch.object(e, "latest", return_value=None):
            e.backup(self.c, logging.getLogger(), lambda _: None)
            self.assertEqual(self.c["status"]["o/example"], "无发布")

    def test_repair(self):
        data = {
            "tag_name": "v1",
            "zipball_url": "https://api.github.com/test",
            "published_at": "2026-04-01T00:00:00Z",
            "assets": [
                {
                    "name": "x64.exe",
                    "browser_download_url": "https://github.com/test",
                    "size": 3,
                }
            ],
        }

        def download(url, path, *args):
            if path.exists():
                return True
            if path.suffix == ".zip":
                with zipfile.ZipFile(path, "w") as z:
                    z.writestr("a", "abc")
            else:
                path.write_bytes(b"abc")
            return True

        with (
            patch.object(e, "latest", return_value=data),
            patch.object(e, "download_file", side_effect=download),
        ):
            e.release(self.root, "o/example", self.c, logging.getLogger())
            p = self.root / "example v1 Latest"
            (p / "x64.exe").unlink()
            with zipfile.ZipFile(p / "example-v1-source.zip", "w") as z:
                z.writestr("a", "xyz")
            with self.assertRaises(ValueError):
                e.release(self.root, "o/example", self.c, logging.getLogger())

    def test_rate_limit(self):
        import urllib.error

        import sync

        err = urllib.error.HTTPError(
            "https://api.github.com/users/octocat/starred",
            403,
            "rate limit exceeded",
            {},
            None,
        )
        with (
            patch("urllib.request.urlopen", side_effect=err),
            patch.object(
                sync,
                "run_cmd",
                return_value=(0, '[{"full_name":"octocat/example"}]', ""),
            ),
        ):
            self.assertEqual(
                e.stars("octocat", logging.getLogger()), ["octocat/example"]
            )

    def test_other_upstream(self):
        import sync

        (self.root / "example/.git").mkdir(parents=True)
        with patch.object(
            sync,
            "run_cmd",
            side_effect=[
                (0, "origin", ""),
                (0, "", ""),
                (0, "", ""),
                (0, "refs/remotes/other/main", ""),
            ],
        ):
            self.assertEqual(
                sync.sync_repo(
                    {
                        "name": "example",
                        "full_name": "o/example",
                        "ssh_url": "",
                        "clone_url": "",
                    },
                    self.root,
                    False,
                    False,
                    False,
                    logging.getLogger(),
                ),
                "skipped_upstream",
            )

    def test_release_after_diverged_git(self):
        with (
            patch.object(e, "sync_repo", return_value="pull_failed"),
            patch.object(e, "latest", return_value={"tag_name": "v1"}),
            patch.object(e, "release", return_value=True) as save,
            self.assertLogs("partial", level="ERROR"),
        ):
            self.assertEqual(
                e.backup(self.c, logging.getLogger("partial"), lambda _: None), 1
            )
            save.assert_called_once()
            self.assertEqual(self.c["status"]["o/example"], "失败")

    def test_schedule_busy(self):
        self.c.update(auto=True, time="10:00")
        self.assertTrue(e.due(self.c, "2026-01-01 10:01", "2026-01-01 09:59"))
        self.assertFalse(e.due(self.c, "2026-01-01 10:01", "2026-01-01 10:01"))
