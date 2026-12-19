"""Own one asynchronous child at a time, including shutdown."""

import os
import sys
from enum import IntEnum
from pathlib import Path

from PySide6.QtCore import (
    QCoreApplication,
    QObject,
    QProcess,
    QProcessEnvironment,
    Qt,
    QTimer,
    Signal,
)

from pc_diagnostic._workers import Worker
from pc_diagnostic.inventory import protocol as inventory_protocol
from pc_diagnostic.monitoring.protocol import Receiver
from pc_diagnostic.sensors.models import Source
from pc_diagnostic.sensors.protocol import Receiver as SensorReceiver
from pc_diagnostic.sensors.providers import check_port
from pc_diagnostic.storage_health import commands, parser
from pc_diagnostic.storage_health.models import Device, Discovery, Operation

from .protocol import MAX_BYTES, decode

CANCELLED = "Diagnóstico cancelado."
TIMEOUT = "Tempo limite atingido."
FAILED = "Falha operacional durante o diagnóstico."
INVALID = "Resposta inválida ou incompleta."
TOO_LARGE = "Resposta acima do limite permitido."
START_FAILED = "Não foi possível iniciar o diagnóstico."
DLL_RESTORE_FAILED = "Falha ao restaurar a busca de DLLs. Encerrando o aplicativo."
SILENT = "Tempo limite de comunicação atingido."
UNEXPECTED = "O processo foi encerrado inesperadamente."
STARTUP_MS = 10_000
INACTIVITY_MS = 5_000
SENSOR_INACTIVITY_MS = 7_000
STORAGE_MS = 30_000


class Mode(IntEnum):
    DIAGNOSTIC = 0
    INVENTORY = 1
    MONITORING = 2
    STORAGE = 3
    SENSORS = 4


def worker_command(include_storage: bool) -> tuple[str, list[str]]:
    option = "--include-storage" if include_storage else "--skip-storage"
    return Worker.DIAGNOSTIC.command(option)


def inventory_command() -> tuple[str, list[str]]:
    return Worker.INVENTORY.command()


def monitoring_command() -> tuple[str, list[str]]:
    return Worker.MONITORING.command()


def sensors_command(
    source: Source, port: int, confirmed: bool
) -> tuple[str, list[str]]:
    if source is Source.WINDOWS and confirmed is True:
        return Worker.SENSORS.command(
            "--loopback-confirmed", "--port", str(check_port(port))
        )
    if source is not Source.LINUX:
        raise ValueError("Local provider not confirmed")
    return Worker.SENSORS.command()


class _DllRestoreError(RuntimeError):
    """The packaged application can no longer safely load DLLs."""


def _start_external(process: QProcess, command: tuple[str, list[str]]) -> bool:
    """Keep PyInstaller's DLL search directory out of the external smartctl."""
    import ctypes
    from ctypes import wintypes

    root = Path(sys._MEIPASS)
    env = QProcessEnvironment.systemEnvironment()
    paths = env.value("PATH").split(os.pathsep)
    env.insert(
        "PATH",
        os.pathsep.join(p for p in paths if p and not Path(p).is_relative_to(root)),
    )
    process.setProcessEnvironment(env)
    set_directory = ctypes.WinDLL("kernel32").SetDllDirectoryW
    set_directory.argtypes = [wintypes.LPCWSTR]
    set_directory.restype = wintypes.BOOL
    if not set_directory(None):
        return False
    try:
        process.start(*command)
    finally:
        if not set_directory(str(root)):
            raise _DllRestoreError
    return process.state() != QProcess.ProcessState.NotRunning


class Controller(QObject):
    started = Signal()
    stopping = Signal(str)
    completed = Signal(object, str)
    waiting = Signal()
    sampled = Signal(object)
    sensor_sampled = Signal(object)
    sensor_waiting = Signal()

    def __init__(self, parent=None, *, timeout_ms: int = 60_000):
        super().__init__(parent)
        self.timeout_ms = timeout_ms
        self._process: QProcess | None = None
        self._dll_restore_failed = False
        self.mode = Mode.DIAGNOSTIC
        self.exporting = False
        self.source = {"win32": Source.WINDOWS, "linux": Source.LINUX}.get(sys.platform)
        self._provider = ""
        self.discovery = Discovery(Operation.ABSENT)

    @property
    def active(self) -> bool:
        return self._process is not None

    @property
    def inventory(self) -> bool:
        return self.mode == Mode.INVENTORY

    @property
    def monitoring(self) -> bool:
        return self.mode == Mode.MONITORING

    @property
    def storage_health(self) -> bool:
        return self.mode == Mode.STORAGE

    @property
    def sensors(self) -> bool:
        return self.mode == Mode.SENSORS

    def start_sensors(self, port: int = 8085, *, confirmed: bool = False) -> None:
        if self.active or self.source is None:
            return
        command = sensors_command(self.source, port, confirmed)
        self._launch(command, Mode.SENSORS)

    def start(self, include_storage: bool) -> None:
        self._launch(
            worker_command(include_storage),
            Mode.DIAGNOSTIC,
            include_storage=include_storage,
        )

    def start_inventory(self) -> None:
        self._launch(inventory_command(), Mode.INVENTORY)

    def start_monitoring(self) -> None:
        self._launch(monitoring_command(), Mode.MONITORING)

    def select_provider(self, path: str) -> bool:
        if self.active:
            return False
        self.discovery = Discovery(Operation.ABSENT)
        try:
            self._provider = commands.executable(path)
        except ValueError:
            self._provider = ""
        return bool(self._provider)

    def start_storage(self, index: int | None = None) -> Operation | None:
        if self.active or self.exporting:
            return None
        target = None
        if index is None:
            self.discovery = Discovery(Operation.ABSENT)
        elif (
            type(index) is not int
            or not 0 <= index < len(self.discovery.devices)
            or not self.discovery.devices[index].supported
        ):
            return Operation.UNSUPPORTED
        try:
            if index is None:
                command = commands.scan_command(self._provider)
            else:
                command = commands.query_command(self._provider, self.discovery, index)
                target = self.discovery.devices[index]
        except ValueError:
            self.select_provider("")
            return Operation.ABSENT
        self._launch(command, Mode.STORAGE, target=target)
        return None

    def _launch(
        self,
        command: tuple[str, list[str]],
        mode: Mode,
        *,
        include_storage: bool | None = None,
        target: Device | None = None,
    ):
        if self.active or self.exporting or self._dll_restore_failed:
            return
        self.mode = mode
        self.target = target
        self._limit = inventory_protocol.MAX_BYTES if self.inventory else MAX_BYTES
        process = QProcess(self)
        if self.storage_health:
            self._limit = parser.MAX_BYTES
            process.setWorkingDirectory(str(Path(command[0]).parent))
        self._process = process
        self._include_storage = include_storage
        self._reason = ""
        self._data = bytearray()
        process.setStandardErrorFile(QProcess.nullDevice())
        process.setStandardInputFile(QProcess.nullDevice())
        process.started.connect(lambda: self._on_started(process))
        process.readyReadStandardOutput.connect(lambda: self._read(process))
        external = (
            self.storage_health
            and sys.platform == "win32"
            and getattr(sys, "frozen", False)
        )
        # Windows can emit FailedToStart inside start(), before DLL restoration.
        process.errorOccurred.connect(
            lambda error: self._error(process, error),
            Qt.ConnectionType.QueuedConnection
            if external
            else Qt.ConnectionType.AutoConnection,
        )
        process.finished.connect(
            lambda code, status: self._finish(process, code, status)
        )
        timer = QTimer(process)
        timer.setSingleShot(True)
        if self.monitoring or self.sensors:
            self._receiver = SensorReceiver(self.source) if self.sensors else Receiver()
            self._watchdog = timer
            self._drain = QTimer(process)
            self._drain.setSingleShot(True)
            self._drain.timeout.connect(lambda: self._read(process))
            timer.timeout.connect(lambda: self._stop(process, SILENT))
            timer.start(STARTUP_MS)
        else:
            timer.timeout.connect(lambda: self._stop(process, TIMEOUT))
            if self.storage_health:
                timer.setTimerType(Qt.TimerType.PreciseTimer)
            timer.start(STORAGE_MS if self.storage_health else self.timeout_ms)
        self.started.emit()
        if not external:
            process.start(*command)
            return
        try:
            started = _start_external(process, command)
        except _DllRestoreError:
            self._dll_restore_failed = True
            if process.state() == QProcess.ProcessState.NotRunning:
                self._complete(process, None, DLL_RESTORE_FAILED)
            else:
                self._stop(process, DLL_RESTORE_FAILED)
            return
        if not started:
            self._complete(process, None, START_FAILED)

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
        elif self.sensors:
            self.sensor_waiting.emit()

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
        if self.monitoring or self.sensors:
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
                if self.sensors:
                    self._watchdog.start(SENSOR_INACTIVITY_MS)
                    if not sample.state.terminal:
                        self.sensor_sampled.emit(sample)
                else:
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
        if self.monitoring or self.sensors:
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
            if (
                self.sensors
                and not self._reason
                and code == 0
                and status == QProcess.ExitStatus.NormalExit
                and self._receiver.terminal
            ):
                self._complete(process, self._receiver.terminal, "")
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
            elif self.storage_health:
                if self.target is None:
                    self.discovery = parser.discovery(bytes(self._data), code)
                    report = self.discovery
                else:
                    report = parser.result(bytes(self._data), code, self.target)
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
        if process is not self._process:
            return
        self._process = None
        self._data.clear()
        process.deleteLater()
        if self._dll_restore_failed:
            self.completed.emit(None, DLL_RESTORE_FAILED)
            QCoreApplication.exit(1)
            return
        self.completed.emit(report, reason)
