"""Run service calls off the GUI thread. Results are emitted as signals carrying a job token;
pages connect them to *bound methods* so Qt delivers them on the GUI thread."""
from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    done = Signal(int, object)
    failed = Signal(int, object)


class Worker(QRunnable):
    def __init__(self, token: int, fn):
        super().__init__()
        self.token = token
        self.fn = fn
        self.signals = WorkerSignals()

    @Slot()
    def run(self):
        try:
            result = self.fn()
        except Exception as exc:  # services raise ServiceError; anything else is shown generically
            self.signals.failed.emit(self.token, exc)
        else:
            self.signals.done.emit(self.token, result)
