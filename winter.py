"""StarKeep 冬至版，与简洁版共用备份设置和单实例锁。"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLineEdit, QVBoxLayout

from app import Window, lab, main

ART = Path(__file__).with_name("winter_art")


@lru_cache(maxsize=2)
def emblem(dark):
    image = QPixmap(str(ART / ("dark.png" if dark else "light.png")))
    if image.isNull():
        raise FileNotFoundError("未找到冬至版主题图")
    return image


@dataclass(frozen=True)
class Colors:
    background: str
    paper: str
    text: str
    muted: str
    line: str
    soft: str
    accent: str
    gold: str
    primary: str
    hover: str
    ink: str
    off: str
    error: str


PORCELAIN = Colors(
    "#f7f7f4",
    "#ffffff",
    "#112b53",
    "#53657e",
    "#e2e6eb",
    "#eaf0fb",
    "#15489a",
    "#95520b",
    "#123f8c",
    "#092e6e",
    "#ffffff",
    "#b2bfd0",
    "#b53430",
)
MIDNIGHT = Colors(
    "#090f1c",
    "#111c30",
    "#f7f3eb",
    "#a5b5cf",
    "#26354c",
    "#1b3154",
    "#a2c7ff",
    "#ffc571",
    "#ffc571",
    "#ffda9d",
    "#1c2332",
    "#465876",
    "#ff9991",
)


class PorcelainBand(QFrame):
    """在数据栏两侧绘制釉色和花枝，装饰不占用数值区域。"""

    @staticmethod
    def blossom(p, x, y, radius):
        p.save()
        p.translate(x, y)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#5883c6"))
        for _ in range(5):
            p.drawEllipse(QRectF(-radius * 0.31, -radius, radius * 0.62, radius * 0.88))
            p.rotate(72)
        p.setBrush(QColor("#ffce82"))
        p.drawEllipse(QPointF(0, 0), radius * 0.2, radius * 0.2)
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        dark = self.window().c["dark"]
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, w, h), 14, 14)
        p.setClipPath(shape)
        glaze = QLinearGradient(0, 0, w, h)
        glaze.setColorAt(0, QColor("#112750" if dark else "#0c3274"))
        glaze.setColorAt(0.55, QColor("#163971" if dark else "#164a9d"))
        glaze.setColorAt(1, QColor("#0c2048" if dark else "#0c3374"))
        p.fillPath(shape, glaze)
        p.setPen(QPen(QColor("#eeb365"), 1.4))
        p.drawLine(0, h - 3, w, h - 3)
        p.translate(w, h)
        p.setOpacity(0.65)
        stem = QPainterPath()
        stem.moveTo(-128, 4)
        stem.cubicTo(-60, -34, -39, -6, 8, -83)
        stem.moveTo(-55, -26)
        stem.quadTo(-42, -47, -50, -80)
        p.setPen(QPen(QColor("#94b5e6"), 1.4))
        p.drawPath(stem)
        for x, y, r in [(-72, -23, 14), (-22, -48, 20), (-49, -70, 9), (-12, -11, 9)]:
            self.blossom(p, x, y, r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#80a6e1"))
        for x, y, angle in [
            (-93, -17, 43),
            (-52, -32, -30),
            (-36, -28, 22),
            (-45, -51, -56),
            (-84, -15, -16),
        ]:
            p.save()
            p.translate(x, y)
            p.rotate(angle)
            p.drawEllipse(QRectF(-15, -3, 17, 6))
            p.restore()
        p.end()


def symbol(code, color):
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    font = QFont("Segoe MDL2 Assets")
    font.setPixelSize(50)
    p.setFont(font)
    p.setPen(QColor(color))
    if code in ("storage", "folder"):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 3.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if code == "storage":
            p.drawEllipse(11, 9, 42, 14)
            for y in (16, 32):
                p.drawLine(11, y, 11, y + 16)
                p.drawLine(53, y, 53, y + 16)
                p.drawArc(11, y + 9, 42, 14, 180 * 16, 180 * 16)
        else:
            path = QPainterPath()
            path.moveTo(9, 14)
            for x, y in [(26, 14), (32, 21), (55, 21), (55, 50), (9, 50), (9, 14)]:
                path.lineTo(x, y)
            p.drawPath(path)
            p.drawLine(9, 27, 55, 27)
    else:
        p.drawText(pix.rect(), Qt.AlignCenter, code)
    p.end()
    return QIcon(pix)


class Switch(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x = (self.width() - 36) // 2
        y = (self.height() - 20) // 2
        colors = self.window().colors
        active, base = colors.primary, colors.off
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(active if self.isChecked() else base))
        p.drawRoundedRect(x, y, 36, 20, 10, 10)
        p.setBrush(QColor(colors.ink if self.isChecked() else "#ffffff"))
        p.drawEllipse(x + (19 if self.isChecked() else 3), y + 3, 14, 14)
        if self.hasFocus():
            p.setPen(QPen(QColor(active), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(x - 3, y - 3, 42, 26, 13, 13)
        p.end()


class WinterWindow(Window):
    side_width = 212
    switch_type = Switch

    def branding(self, bar):
        bar.setContentsMargins(18, 20, 18, 20)
        bar.setSpacing(6)
        self.portrait = lab("")
        self.portrait.setAlignment(Qt.AlignCenter)
        self.portrait.setFixedSize(132, 132)
        bar.addWidget(self.portrait, 0, Qt.AlignHCenter)
        brand = lab("StarKeep", "brand")
        bar.addWidget(brand, 0, Qt.AlignHCenter)
        bar.addWidget(lab("1zzz  ·  冬 至", "season"), 0, Qt.AlignHCenter)
        bar.addSpacing(18)
        self.setWindowTitle("StarKeep   ·   1zzz 冬至版")
        self.resize(1110, 752)

    def statistics(self, layout):
        stripe = PorcelainBand()
        stripe.setObjectName("stripe")
        line = QHBoxLayout(stripe)
        line.setContentsMargins(28, 18, 72, 20)
        line.setSpacing(16)
        layout.addWidget(stripe)
        self.nums = []
        self.badges = []
        for i, text in enumerate(["管理仓库", "备份占用", "今日更新"]):
            if i:
                divider = QFrame()
                divider.setObjectName("divider")
                divider.setFixedSize(1, 42)
                line.addWidget(divider)
            badge = lab("")
            badge.setFixedSize(44, 44)
            badge.setAlignment(Qt.AlignCenter)
            line.addWidget(badge)
            self.badges.append(badge)
            column = QVBoxLayout()
            column.setSpacing(1)
            column.addWidget(lab(text, "muted"))
            num = lab("—", "num")
            self.nums.append(num)
            column.addWidget(num)
            line.addLayout(column, 1)

    def home(self, layout):
        super().home(layout)
        self.table.horizontalHeaderItem(4).setTextAlignment(Qt.AlignCenter)
        self.table.verticalHeader().setDefaultSectionSize(60)
        self.search.setClearButtonEnabled(True)
        self.searchIcon = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.searchIcon.triggered.connect(self.search.setFocus)
        self.search.setPlaceholderText("搜索仓库或作者")
        self.addBtn.setText("添加仓库")
        self.addBtn.setIconSize(QSize(18, 18))

    def go(self, k):
        super().go(k)
        self.navigation()

    @property
    def colors(self):
        return MIDNIGHT if self.c["dark"] else PORCELAIN

    def theme_colors(self, dark):
        c = self.colors
        return c.background, c.text, c.paper, c.line, c.muted, c.soft, c.accent

    def control_colors(self):
        c = self.colors
        return c.primary, c.hover, "#2455a1" if self.c["dark"] else c.primary, c.muted

    def avatar_color(self, key):
        return self.colors.accent

    def status_color(self, state):
        c = self.colors
        return {"已同步": c.accent, "失败": c.error, "待备份": c.gold}.get(
            state, c.muted
        )

    def navigation(self):
        c = self.colors
        for button, glyph in zip(self.nav, ["\ue80f", "storage", "\ue81c", "\ue713"]):
            button.setIcon(symbol(glyph, c.primary if button.isChecked() else c.muted))

    def style_ui(self):
        super().style_ui()
        dark = self.c["dark"]
        c = self.colors
        pix = emblem(dark)
        self.setWindowIcon(QIcon(pix))
        self.tray.setIcon(self.windowIcon())
        self.tray.setToolTip(self.windowTitle())
        portrait = QPixmap(pix)
        portrait.setDevicePixelRatio(2)
        self.portrait.setPixmap(portrait)
        self.navigation()
        for badge, code in zip(self.badges, ["folder", "storage", "\ue895"]):
            badge.setStyleSheet("background:#16ffffff;border-radius:22px;")
            badge.setPixmap(symbol(code, "#ffcf87").pixmap(26, 26))
        self.searchIcon.setIcon(symbol("\ue721", c.muted))
        self.addBtn.setIcon(symbol("\ue710", c.accent))
        self.importBtn.setIcon(symbol("\ue734", c.gold))
        self.runBtn.setIcon(symbol("\ue768", c.ink))
        self.dark.setIcon(symbol("\ue706" if dark else "\ue708", c.gold))
        self.setStyleSheet(
            self.styleSheet()
            + f"""
        WinterWindow{{background:{c.background}}}
        QLabel#brand{{font:700 23px 'Segoe UI';color:{c.text}}}
        QLabel#season{{color:{c.gold};font-weight:600;font-size:13px}}
        QLabel#title,QLabel#heading{{color:{c.text if dark else c.primary}}}
        QFrame#stripe QLabel#muted{{color:#d9e6ff}}
        QFrame#stripe QLabel#num{{color:#fffaf1;font:600 27px 'Segoe UI'}}
        QFrame#divider{{background:#45e6efff}}
        QLineEdit:focus,QComboBox:focus,QTimeEdit:focus{{border:1px solid {c.accent}}}
        QPushButton#nav{{background:transparent;padding:12px 17px;color:{c.muted}}}
        QPushButton#nav:hover{{background:{c.background};color:{c.text}}}
        QPushButton#nav:checked{{background:{c.soft};color:{c.primary};border-left:3px solid #e6a043;padding-left:14px}}
        QPushButton#primary{{color:{c.ink}}}
        QPushButton#primary:hover{{color:{c.ink}}}
        QHeaderView::section{{color:{c.muted};padding:12px 5px}}
        QMenu::item{{padding:7px 20px}}
        QMenu::item:selected{{background:{c.soft};color:{c.primary}}}
        """
        )


if __name__ == "__main__":
    main(WinterWindow)
