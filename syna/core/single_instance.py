"""Single-instance guard using Qt local IPC sockets."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstanceGuard(QObject):
    """Prevents multiple SYNA desktop cats from running at the same time."""

    activate_requested = Signal()

    def __init__(self, server_name: str = "SYNA_Desktop_Assistant_SingleInstance") -> None:
        super().__init__()
        self.server_name = server_name
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """Return True if this process is the primary instance, else ping existing & return False."""
        probe = QLocalSocket()
        probe.connectToServer(self.server_name)
        if probe.waitForConnected(250):
            probe.write(b"activate\n")
            probe.flush()
            probe.waitForBytesWritten(250)
            probe.disconnectFromServer()
            return False

        # Clean up any stale socket left after a crash
        QLocalServer.removeServer(self.server_name)
        server = QLocalServer(self)
        if not server.listen(self.server_name):
            # Fallback: allow running if local socket creation fails
            return True
        server.newConnection.connect(self._on_connection)
        self._server = server
        return True

    def _on_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                continue
            sock.waitForReadyRead(100)
            sock.readAll()
            sock.disconnectFromServer()
            sock.deleteLater()
            self.activate_requested.emit()

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
