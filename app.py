import copy
import logging
import math
import os
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLockFile, QSize, Qt, QThread, QTime, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

import engine as e


def logo():
    pix = QPixmap(128, 128)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#315ce9"))
    p.drawRoundedRect(2, 2, 124, 124, 34, 34)
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPolygonF

    for y, s, col in [(62, 36, "#86baff"), (48, 36, "#ffffff")]:
        p.setBrush(QColor(col))
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(64 + x, y + dy)
                    for x, dy in [(0, -21), (s, 0), (s, 14), (0, 36), (-s, 14), (-s, 0)]
                ]
            )
        )
    p.setBrush(QColor("#315ce9"))
    p.drawPolygon(
        QPolygonF(
            [
                QPointF(
                    64 + math.sin(i * math.pi / 5) * (8 if i % 2 else 18),
                    51 - math.cos(i * math.pi / 5) * (8 if i % 2 else 18),
                )
                for i in range(10)
            ]
        )
    )
    p.end()
    return QIcon(pix)


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.1f} {u}" if n else "0 B"
        n /= 1024


def lab(text, kind=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    return w


def btn(text, fn, kind=""):
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(fn)
    return b


def row(layout, *widgets):
    line = QHBoxLayout()
    line.setSpacing(10)
    for w in widgets:
        if w is None:
            line.addStretch()
        else:
            line.addWidget(w)
    layout.addLayout(line)
    return line


def panel(layout):
    f = QFrame()
    f.setObjectName("card")
    layout.addWidget(f)
    l = QVBoxLayout(f)
    l.setContentsMargins(19, 15, 19, 15)
    l.setSpacing(12)
    return l


class Worker(QThread):
    progress = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.error = ""

    def run(self):
        try:
            self.value = self.fn(self.progress.emit)
        except Exception as ex:  # noqa: BLE001 - 将后台任务错误交给主窗口显示
            self.error = str(ex) or type(ex).__name__


class Window(QWidget):
    switch_type = QCheckBox
    side_width = 190

    def __init__(self, path, c):
        super().__init__()
        self.path = path
        self.c = c
        self.data = {}
        self.task = None
        self.log = logging.getLogger("StarKeep")
        self.log.setLevel(logging.INFO)
        self.setWindowTitle("StarKeep  ·  GitHub 备份")
        self.setWindowIcon(logo())
        self.resize(1080, 748)
        self.setMinimumSize(950, 654)
        main = QHBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(self.side_width)
        main.addWidget(side)
        bar = QVBoxLayout(side)
        bar.setContentsMargins(16, 29, 16, 22)
        bar.setSpacing(7)
        self.branding(bar)
        self.pages = QStackedWidget()
        main.addWidget(self.pages)
        self.nav = []
        for i, (glyph, title, build) in enumerate(
            zip(
                ["\ue8a9", "\ue74d", "\ue81c", "\ue713"],
                ["仓库总览", "空间管理", "运行日志", "备份设置"],
                [self.home, self.storage, self.logs, self.settings],
            )
        ):
            b = btn("   " + title, lambda checked=False, k=i: self.go(k), "nav")
            b.setCheckable(True)
            pix = QPixmap(24, 24)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setFont(QFont("Segoe MDL2 Assets", 13))
            p.setPen(QColor("#6784da"))
            p.drawText(pix.rect(), Qt.AlignCenter, glyph)
            p.end()
            b.setIcon(QIcon(pix))
            b.setIconSize(QSize(22, 22))
            bar.addWidget(b)
            self.nav.append(b)
            page = QWidget()
            self.pages.addWidget(page)
            layout = QVBoxLayout(page)
            layout.setContentsMargins(30, 26, 30, 12)
            layout.setSpacing(17)
            build(layout)
        bar.addStretch()
        self.timerLabel = lab("", "muted")
        bar.addWidget(self.timerLabel)
        bar.addWidget(btn("打开备份目录", self.folder))
        self.dark = btn("切换深色模式", self.theme)
        bar.addWidget(self.dark)
        bar.addSpacing(7)
        bar.addWidget(lab("   StarKeep   /   v1.1.0", "muted"))
        self.note = lab("准备就绪", "muted")
        self.note.setFixedHeight(26)
        self.note.setMinimumWidth(0)
        self.note.setMaximumWidth(770)
        for i in range(4):
            self.pages.widget(i).layout().addSpacing(25)
        self.note.setParent(self)
        self.note.show()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu(self)
        menu.addAction("显示主窗口", self.restore)
        menu.addAction("立即备份", lambda: self.run_backup())
        menu.addAction("退出", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.restore() if reason == QSystemTrayIcon.Trigger else None
        )
        self.tray.setToolTip("StarKeep")
        self.tray.show()
        self.previous = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(15000)
        self.go(0)
        self.style_ui()
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "note"):
            self.note.setGeometry(
                self.side_width + 30,
                self.height() - 37,
                self.width() - self.side_width - 60,
                26,
            )

    def branding(self, bar):
        icon = lab("")
        icon.setPixmap(self.windowIcon().pixmap(36, 36))
        row(bar, icon, lab("StarKeep", "brand"), None)
        bar.addSpacing(30)
        bar.addWidget(lab("  工作区", "muted"))
        bar.addSpacing(4)

    def statistics(self, l):
        stats = QHBoxLayout()
        l.addLayout(stats)
        stats.setSpacing(14)
        self.nums = []
        for text, mark, col in [
            ("管理仓库", "▦", "#4573ec"),
            ("备份占用", "◉", "#10ad90"),
            ("今日更新", "↗", "#9765ec"),
        ]:
            card = panel(stats)
            num = lab("—", "num")
            self.nums.append(num)
            badge = lab(mark)
            badge.setStyleSheet(f"color:{col}; font-size:21px;font-weight:bold")
            row(card, lab(text, "muted"), None, badge)
            card.addWidget(num)
            card.setSpacing(3)

    def home(self, l):
        self.importBtn = btn("同步 Star", self.import_stars)
        self.runBtn = btn("立即备份", lambda: self.run_backup(), "primary")
        row(l, lab("仓库总览", "title"), None, self.importBtn, self.runBtn)
        self.statistics(l)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索仓库或作者…")
        self.search.textChanged.connect(self.refresh)
        self.filter = QComboBox()
        self.filter.addItems(["全部仓库", "已启用", "已暂停", "仅本地", "失败"])
        self.filter.currentIndexChanged.connect(self.refresh)
        self.addBtn = btn("＋  添加仓库", self.add)
        row(l, self.search, self.filter, self.addBtn).setStretch(0, 1)
        self.table = t = QTableWidget(0, 5)
        l.addWidget(t, 1)
        t.setHorizontalHeaderLabels(
            ["  仓库名称", "本地版本", "占用空间", "状态", "备份"]
        )
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(59)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, x in enumerate([130, 110, 104, 72], 1):
            t.setColumnWidth(i, x)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        t.setShowGrid(False)
        t.setFocusPolicy(Qt.NoFocus)
        t.cellDoubleClicked.connect(self.open_repo)
        self.empty = lab("", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        l.addWidget(self.empty)
        self.scanBtn = btn("刷新占用", self.scan)
        self.summary = lab("", "muted")
        row(l, self.summary, None, self.scanBtn, btn("清理旧版本", lambda: self.go(1)))

    def storage(self, l):
        row(
            l,
            lab("空间管理", "title"),
            None,
            btn("检查旧版本", self.preview),
            btn("查找重复文件", self.find_dupes),
        )
        card = panel(l)
        self.explain = lab("", "muted")
        self.explain.setWordWrap(True)
        card.addWidget(self.explain)
        self.list = QListWidget()
        l.addWidget(self.list, 1)
        self.remove = btn("移入回收站", self.clean, "primary")
        self.selectAll = btn("全选", self.all_items)
        row(
            l,
            lab("仅检查发布目录，重复文件只列出供核对。", "muted"),
            None,
            self.selectAll,
            self.remove,
        )
        self.reset_list()

    def reset_list(self):
        self.list.clear()
        self.remove.hide()
        self.selectAll.hide()
        self.explain.setText(
            "先检查旧版本，再勾选需要清理的目录。保留数量可在备份设置中调整。"
        )

    def logs(self, l):
        row(l, lab("运行日志", "title"), None, btn("刷新", self.reload))
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        l.addWidget(self.logbox)

    def settings(self, l):
        row(
            l,
            lab("备份设置", "title"),
            None,
            btn("保存设置", self.save_settings, "primary"),
        )
        a = panel(l)
        a.addWidget(lab("备份来源", "heading"))
        self.user = QLineEdit(self.c["user"])
        self.user.setPlaceholderText("GitHub 用户名，留空仅使用手动列表")
        self.root = QLineEdit(self.c["root"])
        self.root.setReadOnly(True)
        row(a, lab("GitHub 账号   "), self.user)
        row(a, lab("本地文件夹    "), self.root, btn("浏览", self.browse))
        b = panel(l)
        b.addWidget(lab("备份内容", "heading"))

        def check(name, key):
            w = QCheckBox(name)
            w.setChecked(self.c[key])
            return w

        self.git = check("同步 Git 仓库", "git")
        self.ssh = check("优先使用 SSH", "ssh")
        row(b, self.git, self.ssh, None)
        self.mode = QComboBox()
        self.mode.addItems(
            [
                "不下载发布包",
                "Windows x64 安装包 + 源码 ZIP",
                "全部附件 + 源码 ZIP",
                "仅源码 ZIP",
            ]
        )
        self.mode.setCurrentIndex(self.c["mode"])
        row(b, lab("发布附件"), None, self.mode)
        self.keep = QComboBox()
        self.keep.addItems(["全部保留", "最近 1 版", "最近 2 版", "最近 3 版"])
        self.keep.setCurrentIndex(self.c["keep"])
        self.cleanCheck = check("新版本备份成功后自动清理已校验的旧版", "clean")
        row(b, self.cleanCheck, None, self.keep)
        d = panel(l)
        self.auto = check("每天自动备份", "auto")
        self.time = QTimeEdit(QTime.fromString(self.c["time"], "HH:mm"))
        self.time.setDisplayFormat("HH:mm")
        row(d, self.auto, None, lab("执行时间", "muted"), self.time)
        d.addWidget(
            lab(
                "主窗口或托盘运行时生效。关闭窗口会收至托盘，退出程序后暂停定时任务。",
                "muted",
            )
        )
        l.addStretch()

    def avatar_color(self, key):
        return ["#416bdc", "#067d76", "#9262cf", "#c76c2b", "#b64c76"][
            sum(map(ord, key)) % 5
        ]

    def status_color(self, state):
        return {"失败": "#de5966", "已同步": "#0da383", "待备份": "#5682e8"}.get(
            state, "#8997ac"
        )

    def theme_colors(self, dark):
        return (
            (
                "#101622",
                "#e7edf9",
                "#192232",
                "#2a364b",
                "#9eafcb",
                "#25385c",
                "#94b5ff",
            )
            if dark
            else (
                "#f5f7fb",
                "#162441",
                "#ffffff",
                "#e3e8f2",
                "#61718b",
                "#eaf0ff",
                "#305bd6",
            )
        )

    def control_colors(self):
        return "#365fe8", "#244ed0", "#4065eb", "#8699bc"

    def style_ui(self):
        dark = self.c["dark"]
        self.dark.setText("切换浅色模式" if dark else "切换深色模式")
        bg, fg, paper, line, sub, soft, blue = self.theme_colors(dark)
        primary, hover, tick, outline = self.control_colors()
        self.setStyleSheet(
            """
  QWidget{font:14px "Microsoft YaHei UI";color:FG;background:transparent}
  Window,QDialog,QMenu{background:BG}
  QFrame#side{background:PAPER;border-right:1px solid LINE}
  QFrame#card,QTableWidget,QListWidget,QPlainTextEdit{background:PAPER;border:1px solid LINE;border-radius:12px}
  QLabel#title{font-size:25px;font-weight:700}
  QLabel#heading{font-size:16px;font-weight:600}
  QLabel#brand{font:700 22px "Segoe UI"}
  QLabel#num{font:600 27px "Segoe UI"}
  QLabel#muted{color:SUB;font-size:13px}
  QPushButton,QLineEdit,QTimeEdit,QComboBox{border-radius:8px;padding:8px 14px;border:1px solid LINE;background:PAPER;min-height:20px}
  QPushButton:hover,QMenu::item:selected,QComboBox QAbstractItemView::item:selected{background:SOFT;color:BLUE}
  QPushButton#primary{background:PRIMARY;color:white;font-weight:600;border-color:PRIMARY;padding:8px 20px}
  QPushButton#primary:hover{background:HOVER}
  QPushButton#nav{text-align:left;border:none;padding:12px 13px}
  QPushButton#nav:checked{background:SOFT;color:BLUE;font-weight:600}
  QPushButton:disabled{color:SUB}
  QHeaderView::section{background:PAPER;color:SUB;padding:12px 5px;border:none;border-bottom:1px solid LINE;font-size:13px}
  QTableWidget::item,QListWidget::item{border-bottom:1px solid LINE;padding:5px}
  QTableWidget::item:selected,QListWidget::item:selected{background:SOFT;color:BLUE}
  QCheckBox{spacing:9px}
  QCheckBox::indicator,QListWidget::indicator{width:16px;height:16px;border-radius:5px;border:1px solid OUTLINE;background:PAPER}
  QCheckBox::indicator:checked,QListWidget::indicator:checked{background:TICK;border:1px solid TICK;image:url(CHECK)}
  QComboBox::drop-down{border:0;width:25px}
  QComboBox::down-arrow{image:url(ARROW);width:12px;height:12px}
  QTimeEdit::up-button,QTimeEdit::down-button{border:none;width:17px}
  QTimeEdit::down-arrow{image:url(ARROW);width:10px;height:10px}
  QTimeEdit::up-arrow{image:url(UPICON);width:10px;height:10px}
  QComboBox QAbstractItemView,QMenu{background:PAPER;selection-background-color:SOFT;selection-color:BLUE}
  QPlainTextEdit{padding:12px;font:13px "Microsoft YaHei UI"}
  QScrollBar:vertical{width:8px;border:none;background:transparent}
  QScrollBar::handle:vertical{background:LINE;min-height:24px;border-radius:4px}
  QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
  """.replace("ARROW", Path(__file__).with_name("docs").joinpath("down.png").as_posix())
            .replace(
                "UPICON", Path(__file__).with_name("docs").joinpath("up.png").as_posix()
            )
            .replace(
                "CHECK",
                Path(__file__).with_name("docs").joinpath("check.png").as_posix(),
            )
            .replace("PAPER", paper)
            .replace("SOFT", soft)
            .replace("BLUE", blue)
            .replace("OUTLINE", outline)
            .replace("PRIMARY", primary)
            .replace("HOVER", hover)
            .replace("TICK", tick)
            .replace("LINE", line)
            .replace("SUB", sub)
            .replace("FG", fg)
            .replace("BG", bg)
        )

    def go(self, k):
        for i, b in enumerate(self.nav):
            b.setChecked(i == k)
        self.pages.setCurrentIndex(k)
        if k == 2:
            self.reload()

    def persist(self):
        e.write(self.path, self.c)

    def theme(self):
        self.c["dark"] = not self.c["dark"]
        self.persist()
        self.style_ui()
        self.refresh()

    def folder(self):
        p = Path(self.c["root"])
        p.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def browse(self):
        p = QFileDialog.getExistingDirectory(self, "选择备份目录", self.root.text())
        if p:
            self.root.setText(str(Path(p)))

    def save_settings(self):
        if self.task:
            return self.say("任务运行中，请稍后保存")
        user = self.user.text().strip()
        if user and not e.re.fullmatch("[a-zA-Z0-9-]+", user):
            return self.say("请填写 GitHub 用户名，不需要完整网址")
        if not self.git.isChecked() and not self.mode.currentIndex():
            return self.say("请至少选择一种备份内容")
        root = Path(self.root.text())
        if not root.is_absolute() or not e.plain(root) or root == root.parent:
            return self.say("请选择普通文件夹")
        if self.c["user"] != user:
            self.c["stars"] = []
        if self.c["root"] != str(root):
            self.c.update(status={}, updated={})
            self.data = {}
        self.c.update(
            user=user,
            root=str(root),
            mode=self.mode.currentIndex(),
            keep=self.keep.currentIndex(),
            time=self.time.time().toString("HH:mm"),
        )
        for key, box in [
            ("auto", self.auto),
            ("clean", self.cleanCheck),
            ("ssh", self.ssh),
            ("git", self.git),
        ]:
            self.c[key] = box.isChecked()
        self.reset_list()
        self.persist()
        self.refresh()
        self.scan("设置已保存")

    def say(self, s):
        self.note.setText(s)
        self.note.setToolTip(s)

    def refresh(self):
        c = self.c
        known = e.unique(c["stars"] + c["manual"])
        enabled = {r.lower() for r in e.selected(c)}
        names = {k: v[0] for k, v in self.data.items()}
        names.update({r.lower(): r for r in known})
        today = datetime.now().date().isoformat()
        for w, t in zip(
            self.nums,
            [
                len(names),
                human(sum(v[2] for v in self.data.values())),
                sum(c["updated"].get(k) == today for k in names),
            ],
        ):
            w.setText(str(t))
        self.timerLabel.setText(
            "  每日  " + c["time"] if c["auto"] else "  自动备份已关闭"
        )
        self.summary.setText(f"已启用 {len(enabled)} 个仓库   ·   双击查看 GitHub 项目")
        self.table.setRowCount(0)
        known = {r.lower() for r in known}
        for k, r in sorted(
            names.items(), key=lambda item: item[1].split("/")[1].lower()
        ):
            if self.search.text().strip().lower() not in k:
                continue
            local = k not in known
            on = k in enabled
            state = (
                ("仅本地" if local else "已暂停")
                if not on
                else c["status"].get(k, "待备份")
            )
            if not [True, on, not on and not local, local, state == "失败"][
                self.filter.currentIndex()
            ]:
                continue
            _, tag, n = self.data.get(k, [r, "", 0])
            i = self.table.rowCount()
            self.table.insertRow(i)
            owner, name = r.split("/")
            cell = QWidget()
            line = QHBoxLayout(cell)
            line.setContentsMargins(13, 3, 3, 3)
            line.setSpacing(12)
            icon = lab(name[0].upper())
            icon.setObjectName("avatar")
            icon.setAlignment(Qt.AlignCenter)
            icon.setFixedSize(34, 34)
            color = self.avatar_color(k)
            icon.setStyleSheet(
                f'font:600 16px "Segoe UI";color:{color};background:{color}20;border-radius:9px'.replace(
                    color + "20", "#20" + color[1:]
                )
            )
            line.addWidget(icon)
            sub = QVBoxLayout()
            sub.setSpacing(0)
            line.addLayout(sub, 1)
            title = lab(name)
            title.setStyleSheet("font-weight:600")
            title.setMinimumWidth(0)
            sub.addWidget(title)
            sub.addWidget(lab(owner, "muted"))
            cell.setToolTip(r)
            self.table.setCellWidget(i, 0, cell)
            for j, val in enumerate([r, tag or "—", human(n) if n else "—", state]):
                item = QTableWidgetItem(val if j else "")
                item.setData(Qt.UserRole, r)
                item.setToolTip(val)
                if j == 3:
                    item.setForeground(QColor(self.status_color(state)))
                    item.setText("●  " + state)
                self.table.setItem(i, j, item)
            box = self.switch_type()
            box.setChecked(on)
            box.setToolTip("启用或暂停 " + r)
            box.clicked.connect(lambda checked, x=r: self.toggle(x, checked))
            self.table.setCellWidget(i, 4, box)
        self.empty.setText(
            "在设置中填写 GitHub 账号，或点击「添加仓库」开始。"
            if not names
            else "没有符合条件的仓库"
        )
        self.empty.setVisible(not self.table.rowCount())

    def open_repo(self, i, j):
        r = self.table.item(i, 0).data(Qt.UserRole)
        QDesktopServices.openUrl(QUrl("https://github.com/" + r))

    def toggle(self, r, on):
        k = r.lower()
        if on and k not in {x.lower() for x in self.c["stars"] + self.c["manual"]}:
            self.c["manual"].append(r)
        self.c["paused"] = sorted(
            (set(self.c["paused"]) - {k}) if on else set(self.c["paused"]) | {k}
        )
        self.persist()
        self.refresh()
        if self.task:
            self.say("仓库选择将在下一次备份生效")

    def add(self):
        text, ok = QInputDialog.getText(self, "添加仓库", "GitHub 地址或 作者/仓库名")
        if not ok:
            return
        try:
            r = e.repo(text)
        except ValueError as ex:
            return self.say(str(ex))
        self.c["manual"] = e.unique(self.c["manual"] + [r])
        self.search.clear()
        self.filter.setCurrentIndex(0)
        self.toggle(r, True)
        self.say("已添加 " + r)

    def job(self, label, fn, done):
        if self.task:
            return self.say("正在执行其他任务")
        self.say(label)
        self.task = Worker(fn)
        self.done = done
        self.task.progress.connect(self.say)
        self.task.finished.connect(self.finish)
        self.task.start()

    def finish(self):
        w = self.task
        self.task = None
        w.deleteLater()
        if w.error:
            self.log.error(w.error)
            self.notify("任务失败 · " + w.error)
            return
        self.done(w.value)

    def notify(self, s):
        self.say(s)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.showMessage("StarKeep", s)

    def scan(self, message=""):
        root = Path(self.c["root"])

        def done(data):
            self.data = data
            self.refresh()
            self.say(
                message
                or (
                    "点击「同步 Star」预览收藏，再勾选需要备份的项目"
                    if self.c["user"] and not self.c["stars"]
                    else "已刷新本地仓库与发布包占用"
                )
            )

        self.job("正在统计本地文件…", lambda _: e.inventory(root), done)

    def import_stars(self):
        if not self.c["user"]:
            self.go(3)
            self.say("请先填写 GitHub 用户名并保存")
            return

        def done(names):
            self.c["stars"] = names
            self.persist()
            self.refresh()
            self.say(f"已同步 {len(names)} 个 Star，未下载文件。可先暂停不需要的仓库。")

        self.job("正在读取收藏…", lambda _: e.stars(self.c["user"], self.log), done)

    def tick(self):
        if self.task:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        previous, self.previous = self.previous, now
        if e.due(self.c, now, previous):
            self.c["last"] = datetime.now().date().isoformat()
            self.persist()
            self.run_backup()

    def run_backup(self):
        if self.task:
            return self.say("请等待当前任务结束")
        c = copy.deepcopy(self.c)
        self.reset_list()
        self.log.info("开始备份")

        def done(errors):
            for k in ("stars", "status", "updated"):
                self.c[k] = c[k]
            self.persist()
            self.refresh()
            msg = (
                f"备份结束 · 共 {len(e.selected(c))} 个仓库，{errors} 个失败，请查看运行日志"
                if errors
                else "备份结束 · 请在列表中查看各仓库状态"
            )
            self.log.info(msg)
            self.notify(msg)
            self.scan(msg)

        self.job(
            "正在准备备份…", lambda progress: e.backup(c, self.log, progress), done
        )

    def preview(self):
        root = Path(self.c["root"])
        keep = self.c["keep"]

        def done(data):
            self.reset_list()
            self.explain.setText(
                f"每个仓库保留最近 {keep} 版，找到 {len(data)} 个可清理目录，共 {human(sum(n for p, n in data))}。"
                if keep
                else "当前设置为全部保留。"
            )
            for p, n in data:
                item = QListWidgetItem(f"  {p.name}    ·    {human(n)}")
                item.setData(Qt.UserRole, p.name)
                item.setCheckState(Qt.Unchecked)
                self.list.addItem(item)
            self.remove.setVisible(bool(data))
            self.selectAll.setVisible(bool(data))
            self.say("检查结束，未删除文件")

        self.job(
            "正在检查发布记录…",
            lambda _: [(p, e.size(p)) for p in e.old(root, keep)],
            done,
        )

    def all_items(self):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked)

    def clean(self):
        if self.task:
            return
        root = Path(self.c["root"])
        keep = self.c["keep"]
        paths = [
            root / self.list.item(i).data(Qt.UserRole)
            for i in range(self.list.count())
            if self.list.item(i).checkState() == Qt.Checked
        ]
        if not paths:
            return self.say("请先勾选要清理的旧版")
        dialog = QMessageBox(self)
        dialog.setWindowTitle("清理确认")
        dialog.setText(f"将以下 {len(paths)} 个目录移入回收站？")
        dialog.setDetailedText("\n".join(map(str, paths)))
        yes = dialog.addButton("移入回收站", QMessageBox.AcceptRole)
        dialog.setDefaultButton(dialog.addButton("取消", QMessageBox.RejectRole))
        dialog.exec()
        if dialog.clickedButton() != yes:
            return
        self.reset_list()
        self.job(
            "正在移入回收站…",
            lambda _: e.recycle(root, keep, paths),
            lambda _: self.scan("已移入回收站"),
        )

    def find_dupes(self):
        def done(groups):
            self.reset_list()
            self.explain.setText(
                f"找到 {len(groups)} 组 SHA-256 相同的文件。不会自动删除。"
            )
            for i, group in enumerate(groups, 1):
                for f in group:
                    self.list.addItem(f"{i:02d}    {f.parent.name}   /   {f.name}")
            self.say("重复检查结束")

        self.job(
            "正在计算发布文件的 SHA-256…",
            lambda _: e.duplicates(Path(self.c["root"])),
            done,
        )

    def reload(self):
        p = self.path.with_suffix(".log")
        self.logbox.setPlainText(
            p.read_text(encoding="utf8", errors="replace")[-60000:]
            if p.exists()
            else "尚无运行记录"
        )
        self.logbox.verticalScrollBar().setValue(
            self.logbox.verticalScrollBar().maximum()
        )

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        if self.task:
            self.restore()
            self.say("任务运行中，结束后可退出")
            return
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        if self.tray.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            self.notify("已收至系统托盘，右键可退出")
        elif self.task:
            event.ignore()
            self.say("任务运行中，结束后可退出")
        else:
            event.accept()


def main(window_type=Window):
    qt = QApplication(sys.argv)
    qt.setStyle("Fusion")
    path = Path(os.environ["LOCALAPPDATA"]) / "StarKeep/settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path.with_suffix(".lock")))
    if not lock.tryLock(100):
        QMessageBox.information(None, "StarKeep", "程序已在运行，请从系统托盘打开。")
        return
    logging.basicConfig(
        filename=path.with_suffix(".log"),
        encoding="utf8",
        format="%(asctime)s  %(levelname)s  %(message)s",
        level=logging.INFO,
    )
    c = e.defaults(Path.home() / "GitHub Backups")
    if path.exists():
        c.update(e.read(path))
    else:
        legacy = Path(r"D:\github backup")
        if (legacy / "sync_backup.py").is_file() and (legacy / "config.json").is_file():
            try:
                conf = e.read(legacy / "config.json")
                c.update(
                    root=str(legacy),
                    user=conf.get("github_username", ""),
                    ssh=bool(conf.get("prefer_ssh")),
                )
            except (ValueError, OSError):
                pass
    w = window_type(path, c)
    w.show()
    w.scan()
    qt.exec()


if __name__ == "__main__":
    main()
