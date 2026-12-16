"""Text steganography page: Encode / Decode / Scan. Thin layer over app.services.text_service."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from app.i18n import tr
from app.services import text_service as ts
from app.services.errors import ServiceError
from app.services.files import read_text_file, read_text_file_exact, write_text_file
from app.ui.presenters import method_label, notices_text, scan_lines
from app.ui.widgets import BasePage, PasswordField, ResultBox, make_text_edit


class TextPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self._build_encode(), tr("text.encode"))
        tabs.addTab(self._build_decode(), tr("text.decode"))
        tabs.addTab(self._build_scan(), tr("text.scan"))
        root.addWidget(tabs, 1)
        root.addWidget(self.notes)
        root.addWidget(self.progress)
        root.addWidget(self.status)

    # ------------------------------------------------------------------ encode
    def _build_encode(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("c.method")))
        self.enc_method = QComboBox()
        for m in ts.METHODS:
            self.enc_method.addItem(method_label(m), m)
        self.enc_method.currentIndexChanged.connect(self._method_changed)
        row.addWidget(self.enc_method, 1)
        lay.addLayout(row)

        self.cover_label = QLabel(tr("c.cover"))
        self.cover_edit = make_text_edit()
        self.cover_edit.textChanged.connect(self._update_capacity)
        self.load_cover_btn = QPushButton(tr("c.load"))
        self.load_cover_btn.clicked.connect(self._load_cover)
        self.cap_label = QLabel("")
        self.no_cover_label = QLabel(tr("text.no_cover"))
        self.no_cover_label.setWordWrap(True)
        for x in (self.cover_label, self.cover_edit, self.load_cover_btn, self.cap_label, self.no_cover_label):
            lay.addWidget(x)

        lay.addWidget(QLabel(tr("c.secret")))
        self.secret_edit = make_text_edit()
        lay.addWidget(self.secret_edit)

        self.encrypt_box = QCheckBox(tr("c.encrypt"))
        self.enc_password = PasswordField()
        self.enc_password.setEnabled(False)
        self.encrypt_box.toggled.connect(self.enc_password.setEnabled)
        lay.addWidget(self.encrypt_box)
        lay.addWidget(self.enc_password)

        self.encode_btn = QPushButton(tr("c.encode"))
        self.encode_btn.clicked.connect(self._encode_clicked)
        lay.addWidget(self.encode_btn)
        lay.addWidget(QLabel(tr("text.stego")))
        self.enc_result = ResultBox(on_save=self._save_stego, save_label=tr("text.save_txt"))
        lay.addWidget(self.enc_result)
        self._method_changed()
        return w

    def _method(self) -> str:
        return self.enc_method.currentData()

    def _method_changed(self, *_):
        needs = self._method() in ts.NEEDS_COVER
        for x in (self.cover_label, self.cover_edit, self.load_cover_btn, self.cap_label):
            x.setVisible(needs)
        self.no_cover_label.setVisible(not needs)
        self._update_capacity()

    def _update_capacity(self, *_):
        if self._method() not in ts.NEEDS_COVER or not self.cover_edit.toPlainText().strip():
            self.cap_label.setText("")
            return
        try:
            cap = ts.text_capacity(self._method(), self.cover_edit.toPlainText())
            self.cap_label.setText(tr("text.capacity", n=cap["capacity"]))
        except ServiceError:
            self.cap_label.setText("")

    def _load_cover(self):
        path, _ = QFileDialog.getOpenFileName(self, "", "", tr("c.texts"))
        if not path:
            return
        try:
            self.cover_edit.setPlainText(read_text_file(path))
        except ServiceError as e:
            self.show_error(e)

    def _encode_clicked(self):
        self._encode(False)

    def _encode(self, force: bool):
        method = self._method()
        secret = self.secret_edit.toPlainText()
        cover = self.cover_edit.toPlainText()
        password = None
        if self.encrypt_box.isChecked():
            password = self.enc_password.value()
            if not password:
                self.show_error(ServiceError("password_required", "Password required."))
                return
        settings = self.ctx.settings
        self.run(lambda: ts.encode_text(method, secret, cover, password, settings, force),
                 self._encoded, controls=(self.encode_btn,), on_error=self._encode_error)

    def _encode_error(self, exc) -> bool:
        if isinstance(exc, ServiceError) and exc.code == "emoji_unrecoverable":
            from app.ui.presenters import error_text
            box = QMessageBox.question(self, tr("c.warning"), error_text(exc) + "\n\n" + tr("text.emoji_force") + "?",
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                       QMessageBox.StandardButton.No)
            if box == QMessageBox.StandardButton.Yes:
                self._encode(True)
            return True
        return False

    def _encoded(self, r):
        self.enc_result.set_text(r.stego)
        self.status.setText(tr("c.verified") if r.verified else tr("c.done"))
        self.show_notices(notices_text(r.notices))

    def _save_stego(self):
        text = self.enc_result.text()
        if not text:
            return
        path, _ = QFileDialog.getSaveFileName(self, "", "", tr("c.texts"), "", QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return
        try:
            try:
                out = write_text_file(path, text)
            except ServiceError as e:
                if e.code == "output_exists" and self.confirm_overwrite(path):
                    out = write_text_file(path, text, overwrite=True)
                else:
                    raise
            self.status.setText(tr("c.saved", path=str(out)))
        except ServiceError as e:
            if e.code != "output_exists":
                self.show_error(e)

    # ------------------------------------------------------------------ decode
    def _build_decode(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(tr("text.input")))
        self.dec_input = make_text_edit(min_height=120)
        lay.addWidget(self.dec_input)
        load = QPushButton(tr("text.load_stego"))
        load.clicked.connect(self._load_stego)
        lay.addWidget(load)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("c.method")))
        self.dec_method = QComboBox()
        self.dec_method.addItem(tr("c.auto"), "auto")
        for m in ts.METHODS:
            self.dec_method.addItem(method_label(m), m)
        row.addWidget(self.dec_method, 1)
        lay.addLayout(row)
        self.dec_password = PasswordField(tr("c.password_opt"))
        lay.addWidget(self.dec_password)
        self.decode_btn = QPushButton(tr("c.decode"))
        self.decode_btn.clicked.connect(self._decode)
        lay.addWidget(self.decode_btn)
        self.dec_info = QLabel("")
        self.dec_info.setWordWrap(True)
        lay.addWidget(self.dec_info)
        lay.addWidget(QLabel(tr("text.decoded")))
        self.dec_result = ResultBox()
        lay.addWidget(self.dec_result)
        return w

    def _load_stego(self):
        path, _ = QFileDialog.getOpenFileName(self, "", "", tr("c.texts"))
        if not path:
            return
        try:
            self.dec_input.setPlainText(read_text_file_exact(path))
        except ServiceError as e:
            self.show_error(e)

    def _decode(self):
        text = self.dec_input.toPlainText()
        method = self.dec_method.currentData()
        password = self.dec_password.value()
        settings = self.ctx.settings
        self.run(lambda: ts.decode_text(text, method, password, settings), self._decoded, controls=(self.decode_btn,))

    def _decoded(self, r):
        notes = [notices_text(r.notices)] if r.notices else []
        if not r.found:
            self.dec_result.clear()
            self.dec_info.setText(tr("c.not_found"))
        else:
            self.dec_result.set_text(r.message)
            info = tr("text.detected", method=method_label(r.method))
            if len(r.candidates) > 1:
                info += "  —  " + tr("text.candidates", list=", ".join(method_label(m) for m in r.candidates))
            self.dec_info.setText(info)
            if r.looks_encrypted:
                notes.append("• " + tr("c.looks_encrypted"))
        self.show_notices("\n".join(notes))

    # ------------------------------------------------------------------ scan
    def _build_scan(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(tr("text.input")))
        self.scan_input = make_text_edit(min_height=140)
        lay.addWidget(self.scan_input)
        self.scan_btn = QPushButton(tr("c.scan"))
        self.scan_btn.clicked.connect(self._scan)
        lay.addWidget(self.scan_btn)
        self.scan_out = QLabel("")
        self.scan_out.setWordWrap(True)
        lay.addWidget(self.scan_out)
        lay.addStretch(1)
        return w

    def _scan(self):
        text = self.scan_input.toPlainText()
        self.run(lambda: ts.scan_text(text), self._scanned, controls=(self.scan_btn,))

    def _scanned(self, rep):
        lines = scan_lines(rep)
        self.scan_out.setText(tr("text.scan_clean") if rep.clean else "\n".join(lines))
