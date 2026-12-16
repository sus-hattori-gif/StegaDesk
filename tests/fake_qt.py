"""A tiny stand-in for PySide6 so the GUI *logic* can be exercised where Qt is not installed.

It models only what the pages use: widgets that hold values, signals that call their slots,
a thread pool that runs jobs inline, and message boxes with scripted answers.
It cannot prove that real Qt renders or lays out correctly: that is covered by
tests/test_ui_qt_smoke.py, which runs on a machine with PySide6 installed.
"""
import contextlib
import sys
import types


class _Enum:
    def __init__(self, path):
        self.path = path

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Enum(f"{self.path}.{name}")

    def __eq__(self, other):
        return isinstance(other, _Enum) and other.path == self.path

    def __hash__(self):
        return hash(self.path)

    def __or__(self, other):
        return _Enum(f"{self.path}|{other.path}")

    def __repr__(self):
        return f"<{self.path}>"


class _Chain:
    """Absorbs any call/attribute (layout calls, styling, ...)."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Chain()

    def __call__(self, *a, **k):
        return _Chain()

    def __iter__(self):
        return iter(())


class _BoundSignal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def disconnect(self, *a):
        self.slots.clear()

    def emit(self, *args):
        for fn in list(self.slots):
            fn(*args)


class Signal:
    def __init__(self, *types):
        self.name = None

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.setdefault("_sig_" + self.name, _BoundSignal())


def Slot(*a, **k):
    return lambda fn: fn


_SIGNALS = {"clicked", "toggled", "textChanged", "editingFinished", "currentIndexChanged", "currentRowChanged",
            "anchorClicked"}


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Enum(f"{cls.__name__}.{name}")


class _Base(metaclass=_Meta):
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        if name.startswith("__") or name.startswith("_sig_"):
            raise AttributeError(name)
        if name in _SIGNALS:
            return self.__dict__.setdefault("_sig_" + name, _BoundSignal())
        return _Chain()


QObject = type("QObject", (_Base,), {})
QWidget = type("QWidget", (QObject,), {})
QRunnable = type("QRunnable", (_Base,), {})


class QThreadPool:
    _inst = None

    @classmethod
    def globalInstance(cls):
        cls._inst = cls._inst or cls()
        return cls._inst

    def start(self, worker):
        worker.run()  # inline: results arrive synchronously


class _Font:
    def __init__(self):
        self._pt = 10

    def pointSize(self):
        return self._pt

    def setPointSize(self, n):
        self._pt = n

    def setBold(self, b):
        pass


class QLabel(QWidget):
    def __init__(self, text="", *a):
        super().__init__()
        self._t = text

    def setText(self, t):
        self._t = t

    def text(self):
        return self._t

    def setPixmap(self, p):
        self._pix = p

    def font(self):
        return _Font()

    def clear(self):
        self._t = ""


class QPushButton(QWidget):
    def __init__(self, text="", *a):
        super().__init__()
        self._t, self._enabled = text, True

    def setEnabled(self, v):
        self._enabled = v

    def isEnabled(self):
        return self._enabled

    def text(self):
        return self._t


class QCheckBox(QWidget):
    def __init__(self, text="", *a):
        super().__init__()
        self._on, self._t = False, text
        self._vis = True

    def setChecked(self, v):
        if bool(v) != self._on:
            self._on = bool(v)
            self.toggled.emit(self._on)

    def isChecked(self):
        return self._on

    def setVisible(self, v):
        self._vis = v


class QLineEdit(QWidget):
    EchoMode = _Enum("QLineEdit.EchoMode")

    def __init__(self, *a):
        super().__init__()
        self._t, self._enabled = "", True

    def setText(self, t):
        self._t = t
        self.textChanged.emit(t)

    def text(self):
        return self._t

    def clear(self):
        self.setText("")

    def setEnabled(self, v):
        self._enabled = v


class QPlainTextEdit(QWidget):
    LineWrapMode = _Enum("QPlainTextEdit.LineWrapMode")

    def __init__(self, *a):
        super().__init__()
        self._t = ""
        self.readonly = False

    def setReadOnly(self, v):
        self.readonly = v

    def setPlainText(self, t):
        self._t = t
        self.textChanged.emit()

    def toPlainText(self):
        return self._t

    def clear(self):
        self.setPlainText("")

    def setVisible(self, v):
        pass


class QComboBox(QWidget):
    def __init__(self, *a):
        super().__init__()
        self._items, self._i = [], -1

    def addItem(self, text, data=None):
        self._items.append((text, data))
        if self._i < 0:
            self._i = 0

    def currentData(self):
        return self._items[self._i][1] if self._i >= 0 else None

    def currentText(self):
        return self._items[self._i][0] if self._i >= 0 else ""

    def currentIndex(self):
        return self._i

    def setCurrentIndex(self, i):
        if i != self._i:
            self._i = i
            self.currentIndexChanged.emit(i)

    def findData(self, d):
        return next((i for i, (_, x) in enumerate(self._items) if x == d), -1)


class QSpinBox(QWidget):
    def __init__(self, *a):
        super().__init__()
        self._v = 0

    def setValue(self, v):
        self._v = v

    def value(self):
        return self._v


class QListWidget(QWidget):
    def __init__(self, *a):
        super().__init__()
        self.items, self._row = [], -1

    def addItem(self, t):
        self.items.append(t)

    def count(self):
        return len(self.items)

    def setCurrentRow(self, r):
        if r != self._row:
            self._row = r
            self.currentRowChanged.emit(r)

    def currentRow(self):
        return self._row


class QTextBrowser(QWidget):
    def __init__(self, *a):
        super().__init__()
        self.html = ""

    def setHtml(self, h):
        self.html = h


class QStackedWidget(QWidget):
    def __init__(self, *a):
        super().__init__()
        self.pages, self._i = [], 0

    def addWidget(self, w):
        self.pages.append(w)

    def setCurrentIndex(self, i):
        self._i = i


class QTabWidget(QWidget):
    def __init__(self, *a):
        super().__init__()
        self.tabs = []

    def addTab(self, w, title):
        self.tabs.append((w, title))


class QMainWindow(QWidget):
    def setCentralWidget(self, w):
        self.central = w

    def statusBar(self):
        return _Chain()


class QApplication(QObject):
    layout_direction = None

    @classmethod
    def setLayoutDirection(cls, d):
        cls.layout_direction = d


class QMessageBox(_Base):
    answer = _Enum("QMessageBox.StandardButton.Yes")
    warnings: list = []
    questions: list = []

    @classmethod
    def question(cls, parent, title, text, *a):
        cls.questions.append(text)
        return cls.answer

    @classmethod
    def warning(cls, parent, title, text, *a):
        cls.warnings.append(text)


class QFileDialog(_Base):
    pass


class QPixmap:
    def __init__(self, *a):
        pass

    def isNull(self):
        return False

    def scaled(self, *a):
        return self

    def loadFromData(self, d):
        return True


class QUrl:
    def __init__(self, s=""):
        self.s = s

    def toString(self):
        return self.s


class _Clipboard:
    text = ""

    def setText(self, t):
        _Clipboard.text = t


class QGuiApplication:
    @staticmethod
    def clipboard():
        return _Clipboard()


def _module(name, **attrs):
    m = types.ModuleType(name)
    cache = {}

    def __getattr__(attr):  # any other widget/class used by the pages
        if attr.startswith("__"):
            raise AttributeError(attr)
        cache.setdefault(attr, type(attr, (QWidget,), {}))
        return cache[attr]

    m.__getattr__ = __getattr__
    m.__dict__.update(attrs)
    return m


@contextlib.contextmanager
def installed():
    """Temporarily install the fake PySide6 and import the pages fresh."""
    names = ["PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"]
    saved = {n: sys.modules.get(n) for n in names}
    saved_ui = {n: m for n, m in sys.modules.items() if n.startswith("app.ui")}
    for n in saved_ui:
        del sys.modules[n]
    widgets = {k: v for k, v in globals().items() if k.startswith("Q") and k not in
               ("QObject", "QRunnable", "QThreadPool", "QUrl", "QPixmap", "QGuiApplication")}
    sys.modules["PySide6"] = _module("PySide6")
    sys.modules["PySide6.QtCore"] = _module("PySide6.QtCore", Qt=_Enum("Qt"), Signal=Signal, Slot=Slot, QObject=QObject,
                                            QRunnable=QRunnable, QThreadPool=QThreadPool, QUrl=QUrl)
    sys.modules["PySide6.QtGui"] = _module("PySide6.QtGui", QGuiApplication=QGuiApplication, QPixmap=QPixmap)
    sys.modules["PySide6.QtWidgets"] = _module("PySide6.QtWidgets", **widgets)
    QMessageBox.warnings, QMessageBox.questions = [], []
    QMessageBox.answer = _Enum("QMessageBox.StandardButton.Yes")
    try:
        yield
    finally:
        for n in [n for n in sys.modules if n.startswith("app.ui")]:
            del sys.modules[n]
        sys.modules.update(saved_ui)
        for n, m in saved.items():
            if m is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = m
