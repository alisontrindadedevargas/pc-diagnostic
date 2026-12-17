"""Own one asynchronous child at a time, including shutdown."""

import sys

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from pc_diagnostic.inventory import protocol as inventory_protocol
from pc_diagnostic.monitoring.protocol import Receiver

from .protocol import MAX_BYTES, decode

CANCELLED = "Diagnóstico cancelado."
TIMEOUT = "Tempo limite atingido."
FAILED = "Falha operacional durante o diagnóstico."
INVALID = "Resposta inválida ou incompleta."
TOO_LARGE = "Resposta acima do limite permitido."
START_FAILED = "Não foi possível iniciar o diagnóstico."
SILENT = "Tempo limite de comunicação atingido."
UNEXPECTED = "O processo foi encerrado inesperadamente."
STARTUP_MS = 10_000
INACTIVITY_MS = 5_000


def worker_command(include_storage: bool) -> tuple[str, list[str]]:
    option = "--include-storage" if include_storage else "--skip-storage"
    return sys.executable, ["-I", "-m", "pc_diagnostic.gui.worker", option]


def inventory_command() -> tuple[str, list[str]]:
    return sys.executable, ["-I", "-m", "pc_diagnostic.inventory.worker"]


def monitoring_command() -> tuple[str, list[str]]:
    return sys.executable, ["-I", "-m", "pc_diagnostic.monitoring.worker"]


class Controller(QObject):
    started = Signal()
    stopping = Signal(str)
    completed = Signal(object, str)
    waiting = Signal()
    sampled = Signal(object)

    def __init__(self, parent=None, *, timeout_ms: int = 60_000):
        super().__init__(parent)
        self.timeout_ms = timeout_ms
        self._process: QProcess | None = None
        self.inventory = False
        self.monitoring = False

    @property
    def active(self) -> bool:
        return self._process is not None

    def start(self, include_storage: bool) -> None:
        self._launch(worker_command(include_storage), include_storage=include_storage)

    def start_inventory(self) -> None:
        self._launch(inventory_command(), include_storage=None)

    def start_monitoring(self) -> None:
        self._launch(monitoring_command(), include_storage=None, monitoring=True)

    def _launch(
        self,
        command: tuple[str, list[str]],
        *,
        include_storage: bool | None,
        monitoring: bool = False,
    ):
        if self.active:
            return
        self.monitoring = monitoring
        self.inventory = include_storage is None and not monitoring
        self._limit = inventory_protocol.MAX_BYTES if self.inventory else MAX_BYTES
        process = QProcess(self)
        self._process = process
        self._include_storage = include_storage
        self._reason = ""
        self._data = bytearray()
        process.setStandardErrorFile(QProcess.nullDevice())
        process.setStandardInputFile(QProcess.nullDevice())
        process.started.connect(lambda: self._on_started(process))
        process.readyReadStandardOutput.connect(lambda: self._read(process))
        process.errorOccurred.connect(lambda error: self._error(process, error))
        process.finished.connect(
            lambda code, status: self._finish(process, code, status)
        )
        timer = QTimer(process)
        timer.setSingleShot(True)
        if monitoring:
            self._receiver = Receiver()
            self._watchdog = timer
            self._drain = QTimer(process)
            self._drain.setSingleShot(True)
            self._drain.timeout.connect(lambda: self._read(process))
            timer.timeout.connect(lambda: self._stop(process, SILENT))
            timer.start(STARTUP_MS)
        else:
            timer.timeout.connect(lambda: self._stop(process, TIMEOUT))
            timer.start(self.timeout_ms)
        self.started.emit()
        process.start(*command)

    def cancel(self) -> None:
        if self._process is not None:
            self._stop(self._process, CANCELLED)

    def _on_started(self, process: QProcess) -> None:
        if process is not self._process:
            return
        if self._reason:
            process.kill()
        elif self.monitoring:
            self.waiting.emit()

    def _stop(self, process: QProcess, reason: str) -> None:
        if process is not self._process or self._reason:
            return
        self._reason = reason
        self.stopping.emit(reason)
        # No cooperative event loop in the worker. Await finished asynchronously.
        if process.state() == QProcess.ProcessState.Running:
            process.kill()

    def _read(self, process: QProcess) -> None:
        if process is not self._process or self._reason:
            return
        if self.monitoring:
            self._read_samples(process)
            return
        self._data.extend(process.read(self._limit + 1 - len(self._data)))
        if len(self._data) > self._limit:
            process.closeReadChannel(QProcess.ProcessChannel.StandardOutput)
            self._stop(process, TOO_LARGE)

    def _read_samples(self, process: QProcess) -> None:
        size = process.bytesAvailable()
        if size > self._receiver.capacity:
            process.closeReadChannel(QProcess.ProcessChannel.StandardOutput)
            self._stop(process, TOO_LARGE)
            return
        try:
            for sample in self._receiver.feed(bytes(process.read(size))):
                self._watchdog.start(INACTIVITY_MS)
                self.sampled.emit(sample)
                if self._reason or process is not self._process:
                    return
        except ValueError:
            self._stop(process, INVALID)
            return
        if self._receiver.pending and process.state() == QProcess.ProcessState.Running:
            self._drain.start(0)

    def _error(self, process: QProcess, error: QProcess.ProcessError) -> None:
        if process is not self._process:
            return
        if error == QProcess.ProcessError.FailedToStart:
            # Qt does not emit finished if startup failed.
            self._complete(process, None, self._reason or START_FAILED)
        elif error != QProcess.ProcessError.Crashed:
            self._stop(process, FAILED)

    def _finish(
        self, process: QProcess, code: int, status: QProcess.ExitStatus
    ) -> None:
        if process is not self._process:
            return
        if self.monitoring:
            # finished can arrive before the next deferred batch. Keep the slot
            # reserved until the last complete frames have been delivered.
            self._drain.stop()
            if not self._reason and (
                process.bytesAvailable() or self._receiver.pending
            ):
                self._read(process)
                if not self._reason and self._receiver.pending:
                    QTimer.singleShot(
                        0, self, lambda: self._finish(process, code, status)
                    )
                    return
            failure = (
                FAILED
                if code and status == QProcess.ExitStatus.NormalExit
                else UNEXPECTED
            )
            self._complete(process, None, self._reason or failure)
            return
        self._read(process)
        report = None
        reason = self._reason
        if not reason:
            if status != QProcess.ExitStatus.NormalExit:
                reason = UNEXPECTED
            elif code != 0:
                reason = FAILED
            else:
                try:
                    if self.inventory:
                        report = inventory_protocol.decode(bytes(self._data))
                    else:
                        report = decode(bytes(self._data))
                        if report.storage_skipped == self._include_storage:
                            report = None
                            reason = INVALID
                except ValueError:
                    reason = INVALID
        self._complete(process, report, reason)

    def _complete(self, process, report, reason: str) -> None:
        self._process = None
        self._data.clear()
        process.deleteLater()
        self.completed.emit(report, reason)
