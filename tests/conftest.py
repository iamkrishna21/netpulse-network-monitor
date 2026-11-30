import socket

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Automated tests must mock external network calls")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "sendto", reject)
    monkeypatch.setattr(socket, "getaddrinfo", reject)
