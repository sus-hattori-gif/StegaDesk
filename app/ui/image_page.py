"""Image steganography page: Encode / Decode / Scan. Thin layer over app.services.image_service."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from app.i18n import tr
from app.services import image_service as im
from app.services.errors import ServiceError
from app.ui.presenters import notices_text
from app.ui.widgets import BasePage, FileField, PasswordField, ResultBox, ensure_suffix, make_text_edit


class ImagePage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self._info = None
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._build_encode(), tr("c.encode"))
        tabs.addTab(self._build_decode(), tr("c.decode"))
        tabs.addTab(self._build_scan(), tr("c.scan"))
        root.addWidget(tabs, 1)
        root.addWidget(self.notes)
        root.addWidget(self.progress)
        root.addWidget(self.status)

    # ------------------------------------------------------------------ encode
    def _build_encode(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(tr("img.cover")))
        self.cover = FileField("open", tr("c.images"), self.ctx.settings.default_output_dir)
        self.cover.committed.connect(self._cover_chosen)
        lay.addWidget(self.cover)
        top = QHBoxLayout()
        self.preview = QLabel("")
        self.preview.setMinimumSize(160, 120)
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        top.addWidget(self.preview)
        top.addWidget(self.info_label, 1)
        lay.addLayout(top)

        row = QHBoxLayout()
        row.addWidget(QLabel(tr("img.depth")))
        self.depth = QComboBox()
        for d in (1, 2, 3):
            self.depth.addItem(tr(f"img.depth{d}"), d)
        self.depth.currentIndexChanged.connect(self._update_secure_cap)
        row.addWidget(self.depth, 1)
        lay.addLayout(row)
        self.alpha_box = QCheckBox(tr("img.alpha"))
        self.alpha_box.setVisible(False)
        self.alpha_box.toggled.connect(self._update_secure_cap)
        lay.addWidget(self.alpha_box)

        self.secure_box = QCheckBox(tr("img.secure"))
        self.secure_box.toggled.connect(self._secure_toggled)
        self.password = PasswordField()
        self.password.setEnabled(False)
        self.secure_cap = QLabel("")
        lay.addWidget(self.secure_box)
        lay.addWidget(self.password)
        lay.addWidget(self.secure_cap)

        lay.addWidget(QLabel(tr("c.secret")))
        self.secret = make_text_edit()
        lay.addWidget(self.secret)
        lay.addWidget(QLabel(tr("c.output")))
        self.output = FileField("save", tr("c.pngs"), self.ctx.settings.default_output_dir)
        lay.addWidget(self.output)
        self.encode_btn = QPushButton(tr("c.encode"))
        self.encode_btn.clicked.connect(self._encode_clicked)
        lay.addWidget(self.encode_btn)
        self.result_label = QLabel("")
        self.result_label.setWordWrap(True)
        lay.addWidget(self.result_label)
        note = QLabel(tr("img.save_note"))
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    def _cover_chosen(self, path: str):
        if not path or not os.path.isfile(path):
            return
        settings = self.ctx.settings
        self.run(lambda: im.inspect_image(path, settings), self._info_ready)

    def _info_ready(self, info):
        self._info = info
        c = info.capacity_chars
        self.info_label.setText(tr("img.info", w=info.width, h=info.height, mode=info.mode) + "\n" +
                                tr("img.cap", d1=c[1], d2=c[2], d3=c[3]))
        pix = QPixmap(info.path)
        if not pix.isNull():
            self.preview.setPixmap(pix.scaled(160, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.alpha_box.setVisible(info.has_alpha)
        if not info.has_alpha:
            self.alpha_box.setChecked(False)
        if not self.output.path():
            base = self.ctx.settings.default_output_dir or os.path.dirname(info.path)
            stem = os.path.splitext(os.path.basename(info.path))[0]
            self.output.set_path(os.path.join(base, stem + "_stego.png"))
        self._update_secure_cap()

    def _secure_toggled(self, on: bool):
        self.password.setEnabled(on)
        self._update_secure_cap()

    def _update_secure_cap(self, *_):
        if not (self._info and self.secure_box.isChecked()):
            self.secure_cap.setText("")
            return
        n = im.secure_capacity_estimate(self._info, self.depth.currentData(), self.alpha_box.isChecked())
        self.secure_cap.setText(tr("img.secure_cap", n=n))

    def _encode_clicked(self):
        self._encode(False)

    def _encode(self, overwrite: bool):
        cover = self.cover.path()
        out = ensure_suffix(self.output.path(), ".png")
        secure = self.secure_box.isChecked()
        password = self.password.value() if secure else None
        if secure and not password:
            self.show_error(ServiceError("password_required", "Secure mode needs a password."))
            return
        secret, depth, alpha = self.secret.toPlainText(), self.depth.currentData(), self.alpha_box.isChecked()
        settings = self.ctx.settings
        self.run(lambda: im.encode_image(cover, secret, out, depth=depth, secure=secure, password=password,
                                         use_alpha=alpha, overwrite=overwrite, settings=settings),
                 self._encoded, controls=(self.encode_btn,), retry_overwrite=(out, lambda: self._encode(True)))

    def _encoded(self, r):
        self.result_label.setText(tr("img.done", path=r.output_path))
        self.status.setText(tr("c.verified"))

    # ------------------------------------------------------------------ decode
    def _build_decode(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(tr("img.stego")))
        self.dec_file = FileField("open", tr("c.images"), self.ctx.settings.default_output_dir)
        lay.addWidget(self.dec_file)
        self.dec_password = PasswordField(tr("c.password_opt"))
        lay.addWidget(self.dec_password)
        self.decode_btn = QPushButton(tr("c.decode"))
        self.decode_btn.clicked.connect(self._decode)
        lay.addWidget(self.decode_btn)
        self.dec_info = QLabel("")
        self.dec_info.setWordWrap(True)
        lay.addWidget(self.dec_info)
        self.dec_result = ResultBox()
        lay.addWidget(self.dec_result)
        return w

    def _decode(self):
        path, password, settings = self.dec_file.path(), self.dec_password.value(), self.ctx.settings
        self.run(lambda: im.decode_image(path, password, settings), self._decoded, controls=(self.decode_btn,))

    def _decoded(self, r):
        self.show_notices(notices_text(r.notices))
        if not r.found:
            self.dec_result.clear()
            self.dec_info.setText(tr("img.needs_pw") if r.needs_password else tr("c.not_found"))
            return
        self.dec_result.set_text(r.message)
        info = tr("img.mode_std") if r.mode == "standard" else tr("img.mode_sec")
        if r.looks_encrypted and not r.decrypted:
            info += "\n" + tr("c.looks_encrypted")
        self.dec_info.setText(info)

    # ------------------------------------------------------------------ scan
    def _build_scan(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.scan_file = FileField("open", tr("c.images"), self.ctx.settings.default_output_dir)
        lay.addWidget(self.scan_file)
        self.scan_btn = QPushButton(tr("c.scan"))
        self.scan_btn.clicked.connect(self._scan)
        lay.addWidget(self.scan_btn)
        self.scan_out = QLabel("")
        self.scan_out.setWordWrap(True)
        lay.addWidget(self.scan_out)
        lay.addStretch(1)
        return w

    def _scan(self):
        path, settings = self.scan_file.path(), self.ctx.settings
        self.run(lambda: im.scan_image(path, settings), self._scanned, controls=(self.scan_btn,))

    def _scanned(self, rep):
        self.show_notices(notices_text(rep.notices))
        self.scan_out.setText(tr("img.scan_found", n=rep.message_length, preview=rep.preview) if rep.standard_data_found
                              else tr("img.scan_clean"))
