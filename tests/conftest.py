import socket
import threading

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


class UdawanaDrukarka:
    """Serwer TCP udajacy drukarke TSPL: zbiera dane, odpowiada na <ESC>!?."""

    def __init__(self):
        self.gniazdo = socket.socket()
        self.gniazdo.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.gniazdo.bind(("127.0.0.1", 0))
        self.gniazdo.listen(8)
        self.port = self.gniazdo.getsockname()[1]
        self.odebrane = bytearray()
        self.dziala = True
        self.status = True
        self.smieci = b""
        threading.Thread(target=self._petla, daemon=True, name="waitpid-drukarka").start()

    def _petla(self):
        while self.dziala:
            try:
                polaczenie, _ = self.gniazdo.accept()
            except OSError:
                return
            threading.Thread(target=self._obsluz, args=(polaczenie,), daemon=True, name="waitpid-polaczenie").start()

    def _obsluz(self, polaczenie):
        with polaczenie:
            if self.smieci:
                # stary tekst z bufora modulu sieciowego, oddawany nowemu klientowi
                polaczenie.sendall(self.smieci)
            while True:
                try:
                    dane = polaczenie.recv(65536)
                except OSError:
                    return
                if not dane:
                    return
                self.odebrane += dane
                if b"\x1b!?" in dane and self.status:
                    polaczenie.sendall(b"\x00")
                if b"~!T" in dane:
                    polaczenie.sendall(b"XP-TEST\r")

    def zamknij(self):
        self.dziala = False
        self.gniazdo.close()


@pytest.fixture
def drukarka(socket_enabled):
    d = UdawanaDrukarka()
    yield d
    d.zamknij()
