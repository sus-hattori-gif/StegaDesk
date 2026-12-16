"""Dashboard: entry cards for the three media types."""
from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.i18n import tr


class DashboardPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self)
        title = QLabel(tr("dash.welcome"))
        f = title.font()
        f.setPointSize(f.pointSize() + 8)
        f.setBold(True)
        title.setFont(f)
        sub = QLabel(tr("dash.sub"))
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)
        row = QHBoxLayout()
        for key, page in (("dash.text", 1), ("dash.image", 2), ("dash.audio", 3)):
            card = QFrame()
            card.setFrameShape(QFrame.Shape.StyledPanel)
            cl = QVBoxLayout(card)
            head = QLabel(tr(key))
            hf = head.font()
            hf.setBold(True)
            head.setFont(hf)
            desc = QLabel(tr(key + ".desc"))
            desc.setWordWrap(True)
            btn = QPushButton(tr("dash.open"))
            btn.clicked.connect(lambda _=False, p=page: ctx.go(p))
            cl.addWidget(head)
            cl.addWidget(desc, 1)
            cl.addWidget(btn)
            row.addWidget(card)
        lay.addLayout(row)
        lay.addStretch(1)
