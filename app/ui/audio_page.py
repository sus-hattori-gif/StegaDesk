"""Audio steganography page: Encode / Decode / Scan. Thin layer over app.services.audio_service."""
from __future__ import annotations

import os

from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget

from app.i18n import tr
from app.services import audio_service as au
from app.services.errors import ServiceError
from app.ui.presenters import error_text, notices_text
from app.ui.widgets import BasePage, FileField, ResultBox, ensure_suffix, make_text_edit


class AudioPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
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
        lay.addWidget(QLabel(tr("aud.input")))
        self.src = FileField("open", tr("c.wavs"), self.ctx.settings.default_output_dir)
        self.src.committed.connect(self._src_chosen)
        lay.addWidget(self.src)
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        lay.addWidget(self.info_label)
        lay.addWidget(QLabel(tr("c.secret")))
        self.secret = make_text_edit()
        lay.addWidget(self.secret)
        lay.addWidget(QLabel(tr("c.output")))
        self.output = FileField("save", tr("c.wavs"), self.ctx.settings.default_output_dir)
        lay.addWidget(self.output)
        self.encode_btn = QPushButton(tr("c.encode"))
        self.encode_btn.clicked.connect(self._encode_clicked)
        lay.addWidget(self.encode_btn)
        self.result_label = QLabel("")
        self.result_label.setWordWrap(True)
        lay.addWidget(self.result_label)
        return w

    def _src_chosen(self, path: str):
        if not path or not os.path.isfile(path):
            return
        settings = self.ctx.settings
        self.run(lambda: au.inspect_audio(path, settings), self._info_ready)

    def _info_ready(self, info):
        if info.supported:
            self.info_label.setText(tr("aud.info", sec=info.duration, rate=info.sample_rate, ch=info.channels, cap=info.capacity_bytes))
        else:
            self.info_label.setText(tr("aud.unsupported", reason=info.reason))
        if not self.output.path():
            base = self.ctx.settings.default_output_dir or os.path.dirname(info.path)
            stem = os.path.splitext(os.path.basename(info.path))[0]
            self.output.set_path(os.path.join(base, stem + "_stego.wav"))

    def _encode_clicked(self):
        self._encode(False, False)

    def _encode(self, overwrite: bool, downmix: bool):
        src, out = self.src.path(), ensure_suffix(self.output.path(), ".wav")
        secret, settings = self.secret.toPlainText(), self.ctx.settings
        self.run(lambda: au.encode_audio_file(src, secret, out, overwrite=overwrite, accept_mono_downmix=downmix, settings=settings),
                 self._encoded, controls=(self.encode_btn,),
                 retry_overwrite=(out, lambda: self._encode(True, downmix)),
                 on_error=lambda exc: self._stereo(exc, overwrite))

    def _stereo(self, exc, overwrite: bool) -> bool:
        if isinstance(exc, ServiceError) and exc.code == "stereo_needs_confirmation":
            r = QMessageBox.question(self, tr("aud.stereo_title"), tr("aud.stereo_body", ch=exc.details.get("channels", 2)),
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                     QMessageBox.StandardButton.No)
            if r == QMessageBox.StandardButton.Yes:
                self._encode(overwrite, True)
            return True
        return False

    def _encoded(self, r):
        self.result_label.setText(tr("aud.done", path=r.output_path))
        self.status.setText(tr("c.verified"))
        self.show_notices(notices_text(r.notices))

    # ------------------------------------------------------------------ decode
    def _build_decode(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(tr("aud.stego")))
        self.dec_file = FileField("open", tr("c.wavs"), self.ctx.settings.default_output_dir)
        lay.addWidget(self.dec_file)
        self.decode_btn = QPushButton(tr("c.decode"))
        self.decode_btn.clicked.connect(self._decode)
        lay.addWidget(self.decode_btn)
        self.dec_info = QLabel("")
        lay.addWidget(self.dec_info)
        self.dec_result = ResultBox()
        lay.addWidget(self.dec_result)
        return w

    def _decode(self):
        path, settings = self.dec_file.path(), self.ctx.settings
        self.run(lambda: au.decode_audio_file(path, settings), self._decoded, controls=(self.decode_btn,))

    def _decoded(self, r):
        self.show_notices(notices_text(r.notices))
        self.dec_result.set_text(r.message if r.found else "")
        self.dec_info.setText(tr("c.found") if r.found else tr("c.not_found"))

    # ------------------------------------------------------------------ scan
    def _build_scan(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.scan_file = FileField("open", tr("c.wavs"), self.ctx.settings.default_output_dir)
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
        self.run(lambda: au.scan_audio_file(path, settings), self._scanned, controls=(self.scan_btn,))

    def _scanned(self, rep):
        self.show_notices(notices_text(rep.notices))
        self.scan_out.setText(tr("aud.scan_found") if rep.data_found else tr("aud.scan_clean"))
