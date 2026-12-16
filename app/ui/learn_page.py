"""Learn center: topics, method cards, capacity guide and the two live demos (ported from the bot)."""
from __future__ import annotations

import os
import shutil
import tempfile

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QPlainTextEdit, QPushButton, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from app.content import learn
from app.i18n import tr
from app.services import image_service as im
from app.ui.presenters import error_text, zwc_visible
from app.ui.widgets import BasePage
from app.settings import Settings
from stegano.zwc import encode_zwc, decode_zwc


def _browser() -> QTextBrowser:
    b = QTextBrowser()
    b.setOpenLinks(False)
    b.setOpenExternalLinks(False)
    return b


class LearnPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._build_topics(), tr("learn.topics"))
        tabs.addTab(self._build_methods(), tr("learn.methods"))
        tabs.addTab(self._build_capacity(), tr("learn.capacity"))
        tabs.addTab(self._build_demo(), tr("learn.demo"))
        root.addWidget(tabs, 1)

    # ------------------------------------------------------------------ topics
    def _build_topics(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        self.topic_list = QListWidget()
        self.topic_list.setMaximumWidth(260)
        self._keys = learn.topic_keys()
        for k in self._keys:
            self.topic_list.addItem(learn.get_topic(k)["title"])
        self.topic_list.currentRowChanged.connect(self._topic_row)
        self.topic_view = _browser()
        self.topic_view.anchorClicked.connect(self._link)
        lay.addWidget(self.topic_list)
        lay.addWidget(self.topic_view, 1)
        self._show_menu()
        return w

    def _show_menu(self):
        self.topic_view.setHtml(learn.md_to_html(learn.load()["menu"]))

    def _topic_row(self, row: int):
        if 0 <= row < len(self._keys):
            self._show_topic(self._keys[row])

    def _show_topic(self, key: str):
        if key == "main":
            self._show_menu()
            return
        try:
            t = learn.get_topic(key)
        except KeyError:
            self._show_menu()
            return
        html = f"<h2>{t['title']}</h2>" + t["html"]
        links = "".join(f'<a href="topic:{k}">{label}</a><br>' for row in t["links"] for label, k in row)
        self.topic_view.setHtml(html + ("<hr>" + links if links else ""))

    def _link(self, url: QUrl):
        s = url.toString()
        if s.startswith("topic:"):
            key = s[len("topic:"):]
            self._show_topic(key)
            if key in self._keys:
                self.topic_list.blockSignals(True)
                self.topic_list.setCurrentRow(self._keys.index(key))
                self.topic_list.blockSignals(False)

    # ------------------------------------------------------------------ methods / capacity
    def _build_methods(self) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        methods = learn.load()["methods"]
        self._method_keys = list(methods)
        lst = QListWidget()
        lst.setMaximumWidth(260)
        for k in self._method_keys:
            lst.addItem(methods[k]["name"])
        view = _browser()
        lst.currentRowChanged.connect(lambda r: view.setHtml(
            f"<h2>{methods[self._method_keys[r]]['name']}</h2>" + learn.md_to_html(methods[self._method_keys[r]]["desc"]))
            if 0 <= r < len(self._method_keys) else None)
        lay.addWidget(lst)
        lay.addWidget(view, 1)
        if self._method_keys:
            lst.setCurrentRow(0)
        return w

    def _build_capacity(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        view = _browser()
        view.setHtml(learn.md_to_html(learn.load()["capacity"]))
        lay.addWidget(view)
        return w

    # ------------------------------------------------------------------ demos
    def _build_demo(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        self.demo_text_btn = QPushButton(tr("learn.demo_text"))
        self.demo_text_btn.clicked.connect(self._demo_text)
        self.demo_img_btn = QPushButton(tr("learn.demo_image"))
        self.demo_img_btn.clicked.connect(self._demo_image)
        row.addWidget(self.demo_text_btn)
        row.addWidget(self.demo_img_btn)
        lay.addLayout(row)
        self.demo_out = QPlainTextEdit()
        self.demo_out.setReadOnly(True)
        lay.addWidget(self.demo_out, 1)
        pics = QHBoxLayout()
        self.pic_cover, self.pic_stego = QLabel(), QLabel()
        pics.addWidget(self.pic_cover)
        pics.addWidget(self.pic_stego)
        lay.addLayout(pics)
        lay.addWidget(self.progress)
        return w

    def _demo_text(self):
        cover, secret = "The weather in Jakarta is nice today and everyone is happy.", "SECRET"
        stego = encode_zwc(cover, secret)
        self.pic_cover.clear()
        self.pic_stego.clear()
        self.demo_out.setPlainText(tr("learn.demo_text_out", cover=cover, secret=secret, stego=stego,
                                      visible=zwc_visible(stego), decoded=decode_zwc(stego)))

    def _demo_image(self):
        def job():
            from PIL import Image
            d = tempfile.mkdtemp(prefix="stegadesk_demo_")
            try:
                img = Image.new("RGB", (200, 200))
                for x in range(200):
                    for y in range(200):
                        img.putpixel((x, y), (x % 256, y % 256, (x + y) % 256))
                cover, out = os.path.join(d, "cover.png"), os.path.join(d, "stego.png")
                img.save(cover)
                im.encode_image(cover, "DEMO", out, depth=1, settings=Settings())
                decoded = im.decode_image(out).message
                return open(cover, "rb").read(), open(out, "rb").read(), decoded
            finally:
                shutil.rmtree(d, ignore_errors=True)

        self.run(job, self._demo_image_done, controls=(self.demo_img_btn,))

    def _demo_image_done(self, res):
        cover_bytes, stego_bytes, decoded = res
        for label, data in ((self.pic_cover, cover_bytes), (self.pic_stego, stego_bytes)):
            pix = QPixmap()
            pix.loadFromData(data)
            label.setPixmap(pix)
        self.demo_out.setPlainText(tr("learn.demo_image_out", secret="DEMO", decoded=decoded))
