"""Reusable widgets and the base page (busy state, background jobs, overwrite confirmation)."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal, QThreadPool
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

from app.i18n import tr
from app.services.errors import ServiceError
from app.ui.presenters import error_text
from app.ui.workers import Worker


def make_text_edit(readonly: bool = False, min_height: int = 90) -> QPlainTextEdit:
    """Plain-text editor that keeps tabs, trailing spaces and invisible Unicode exactly as typed."""
    e = QPlainTextEdit()
    e.setReadOnly(readonly)
    e.setMinimumHeight(min_height)
    e.setTabChangesFocus(False)
    opt = e.document().defaultTextOption()
    opt.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto)  # Persian and English per paragraph
    e.document().setDefaultTextOption(opt)
    return e


def ensure_suffix(path: str, suffix: str) -> str:
    return path if not path or path.lower().endswith(suffix) else path + suffix


class FileField(QWidget):
    changed = Signal(str)
    committed = Signal(str)  # editing finished or a file was chosen in the dialog

    def __init__(self, mode: str = "open", filters: str = "", start_dir: str = ""):
        super().__init__()
        self.mode, self.filters, self.start_dir = mode, filters, start_dir
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.textChanged.connect(self._text_changed)
        self.edit.editingFinished.connect(self._commit)
        self.button = QPushButton(tr("c.browse"))
        self.button.clicked.connect(self._browse)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.button)

    def path(self) -> str:
        return self.edit.text().strip()

    def set_path(self, p: str) -> None:
        self.edit.setText(p)

    def _text_changed(self, text: str) -> None:
        self.changed.emit(text.strip())

    def _commit(self) -> None:
        self.committed.emit(self.path())

    def _browse(self) -> None:
        start = self.path() or self.start_dir
        if self.mode == "open":
            p, _ = QFileDialog.getOpenFileName(self, "", start, self.filters)
        elif self.mode == "save":
            # we ask for overwrite confirmation ourselves, once, in BasePage
            p, _ = QFileDialog.getSaveFileName(self, "", start, self.filters, "", QFileDialog.Option.DontConfirmOverwrite)
        else:
            p = QFileDialog.getExistingDirectory(self, "", start)
        if p:
            self.edit.setText(os.path.normpath(p))
            self.committed.emit(self.path())


class PasswordField(QWidget):
    def __init__(self, label: str | None = None):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setPlaceholderText(label or tr("c.password"))
        self.show_box = QCheckBox(tr("c.show"))
        self.show_box.toggled.connect(self._toggle)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.show_box)

    def _toggle(self, on: bool) -> None:
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)

    def text(self) -> str:
        return self.edit.text()

    def value(self) -> str | None:
        return self.edit.text() or None

    def clear(self) -> None:
        self.edit.clear()


class ResultBox(QWidget):
    """Read-only result with Copy (and optional Save) buttons."""

    def __init__(self, on_save=None, save_label: str | None = None):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = make_text_edit(readonly=True, min_height=110)
        row = QHBoxLayout()
        self.copy_btn = QPushButton(tr("c.copy"))
        self.copy_btn.clicked.connect(self._copy)
        row.addWidget(self.copy_btn)
        self.save_btn = None
        if on_save:
            self.save_btn = QPushButton(save_label or tr("c.save"))
            self.save_btn.clicked.connect(on_save)
            row.addWidget(self.save_btn)
        row.addStretch(1)
        lay.addWidget(self.view)
        lay.addLayout(row)

    def set_text(self, text: str) -> None:
        self.view.setPlainText(text)

    def text(self) -> str:
        return self.view.toPlainText()

    def clear(self) -> None:
        self.view.clear()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.text())


class BasePage(QWidget):
    """Background jobs, busy state, status line and the single overwrite-confirmation path."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self._jobs: dict = {}
        self._next = 1
        self.status = QLabel(tr("c.ready"))
        self.status.setWordWrap(True)
        self.notes = QLabel("")
        self.notes.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # indeterminate: the core algorithms report no progress
        self.progress.hide()

    # -- jobs ----------------------------------------------------------------------------------
    def run(self, fn, ok, controls=(), retry_overwrite=None, on_error=None):
        token = self._next
        self._next += 1
        self._jobs[token] = (ok, controls, retry_overwrite, on_error)
        for c in controls:
            c.setEnabled(False)
        self.progress.show()
        self.status.setText(tr("c.busy"))
        worker = Worker(token, fn)
        worker.signals.done.connect(self._job_done)      # bound methods => delivered on the GUI thread
        worker.signals.failed.connect(self._job_failed)
        self._jobs[token] += (worker,)                   # keep the worker (and its signals) alive
        QThreadPool.globalInstance().start(worker)

    def _finish(self, token: int):
        entry = self._jobs.pop(token, None)
        if entry:
            for c in entry[1]:
                c.setEnabled(True)
        self.progress.hide()
        return entry

    def _job_done(self, token: int, result) -> None:
        entry = self._finish(token)
        if entry:
            self.status.setText(tr("c.done"))
            entry[0](result)

    def _job_failed(self, token: int, exc) -> None:
        entry = self._finish(token)
        if not entry:
            return
        _, _, retry, on_error, *_ = entry
        if on_error and on_error(exc):
            return
        if isinstance(exc, ServiceError) and exc.code in ("output_exists", "output_is_input") and retry:
            path, again = retry
            if self.confirm_overwrite(path):
                again()
                return
            self.status.setText(tr("c.ready"))
            return
        self.show_error(exc)

    # -- feedback ------------------------------------------------------------------------------
    def show_error(self, exc) -> None:
        msg = error_text(exc)
        self.status.setText("⚠ " + msg)
        QMessageBox.warning(self, tr("c.error"), msg)

    def show_notices(self, text: str) -> None:
        self.notes.setText(text)

    def confirm_overwrite(self, path: str) -> bool:
        r = QMessageBox.question(self, tr("c.overwrite_title"), tr("c.overwrite_body", path=path),
                                 QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                 QMessageBox.StandardButton.No)
        return r == QMessageBox.StandardButton.Yes
