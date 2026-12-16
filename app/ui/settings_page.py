"""Settings page. Saving applies immediately (language switch rebuilds the UI)."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout

from app.i18n import tr
from app.ui.widgets import BasePage, FileField


class SettingsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        s = ctx.settings
        root = QVBoxLayout(self)
        form = QFormLayout()
        self.lang = QComboBox()
        self.lang.addItem("English", "en")
        self.lang.addItem("فارسی", "fa")
        self.lang.setCurrentIndex(max(0, self.lang.findData(s.language)))
        self.max_secret = QSpinBox()
        self.max_secret.setRange(1, 1_000_000)
        self.max_secret.setValue(s.max_secret_bytes)
        self.max_cover = QSpinBox()
        self.max_cover.setRange(1, 5_000_000)
        self.max_cover.setValue(s.max_cover_chars)
        self.strict = QCheckBox(tr("set.strict"))
        self.strict.setChecked(s.strict_zwc_decode)
        self.outdir = FileField("dir", "", s.default_output_dir)
        self.outdir.set_path(s.default_output_dir)
        self.log_box = QCheckBox(tr("set.log"))
        self.log_box.setChecked(s.log_to_file)
        form.addRow(tr("set.language"), self.lang)
        form.addRow(tr("set.max_secret"), self.max_secret)
        form.addRow(tr("set.max_cover"), self.max_cover)
        form.addRow(self.strict)
        form.addRow(tr("set.outdir"), self.outdir)
        form.addRow(self.log_box)
        root.addLayout(form)
        btn = QPushButton(tr("set.apply"))
        btn.clicked.connect(self._save)
        root.addWidget(btn)
        root.addWidget(self.status)
        root.addStretch(1)

    def _save(self):
        s = self.ctx.settings
        s.language = self.lang.currentData()
        s.max_secret_bytes = self.max_secret.value()
        s.max_cover_chars = self.max_cover.value()
        s.strict_zwc_decode = self.strict.isChecked()
        s.default_output_dir = self.outdir.path()
        s.log_to_file = self.log_box.isChecked()
        try:
            s.save()
        except OSError:
            pass  # settings still apply for this session
        self.ctx.apply_settings()
