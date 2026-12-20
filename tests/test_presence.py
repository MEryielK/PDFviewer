import json
import socket
import struct
import sys
import threading
import time

import pytest
from PySide6.QtGui import QImage

from pdfviewer import presence
from pdfviewer.app import discord_activity
from pdfviewer.document import Document
from pdfviewer.store import DocumentState
from tests.conftest import app


class FakeDiscord:
    """Listens where Discord would (a named pipe on Windows, a Unix socket
    elsewhere) and answers like it, keeping what it was sent."""

    def __init__(self, folder):
        self.received = []
        if sys.platform == "win32":
            from multiprocessing.connection import Listener  # a plain named pipe, no extra framing

            self.server = Listener(r"\\.\pipe\discord-ipc-0", family="AF_PIPE")
        else:
            self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.server.bind(str(folder / "discord-ipc-0"))
            self.server.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                client = self.server.accept()
            except OSError:
                return
            if sys.platform == "win32":
                pending = [b""]

                def recv(size):
                    while len(pending[0]) < size:
                        pending[0] += client.recv_bytes()
                    data, pending[0] = pending[0][:size], pending[0][size:]
                    return data

                send = client.send_bytes
            else:
                client = client[0]

                def recv(size):
                    return client.recv(size, socket.MSG_WAITALL)

                send = client.sendall
            try:
                while header := recv(8):
                    opcode, length = struct.unpack("<II", header)
                    message = json.loads(recv(length))
                    self.received.append((opcode, message))
                    reply = json.dumps({"cmd": message.get("cmd", "DISPATCH"), "evt": None if opcode else "READY"}).encode()
                    send(struct.pack("<II", 1, len(reply)) + reply)
            except (OSError, EOFError):
                pass
            client.close()

    def activities(self):
        return [m["args"]["activity"] for op, m in self.received if m.get("cmd") == "SET_ACTIVITY"]


@pytest.fixture
def discord(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(presence, "GAP_SECONDS", 0)
    uploads = []
    monkeypatch.setattr(presence, "upload", lambda png: uploads.append(png) or "https://litter.example/cover.png")
    fake = FakeDiscord(tmp_path)
    fake.uploads = uploads
    yield fake
    fake.server.close()


def wait_for(condition):
    end = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < end, "timed out"
        app.processEvents()
        time.sleep(0.01)


def test_activity_fields():
    chapter = ("Chapter 2", 4, 6)
    assert discord_activity(["title", "current_page", "pages", "chapter", "time"], "Dune", 5, 8, chapter, 1000) == {
        "details": "Dune", "state": "Page 6 / 8 · Chapter 2", "timestamps": {"start": 1000},
    }
    assert discord_activity(["pages_left"], "A", 5, 8, None, None) == {"state": "2 pages left"}
    assert discord_activity(["title"], "A", 0, 1, None, 5) == {"details": "A\u2800"}  # Discord needs 2 characters


def test_window_shows_the_document_on_discord(window, files, discord):
    window.open_file(str(files / "outline.pdf"))
    window.view.go_to(4)
    window.set_setting("discord", True)
    wait_for(lambda: discord.activities() and "assets" in discord.activities()[-1])
    handshake = discord.received[0]
    assert handshake == (0, {"v": 1, "client_id": presence.CLIENT_ID})
    shown = discord.activities()[-1]
    assert shown["details"] == "outline" and shown["state"] == "Page 5 / 8 · Chapter 2"
    assert shown["assets"] == {"large_image": "https://litter.example/cover.png", "large_text": "outline"}
    cover = QImage.fromData(discord.uploads[0])
    assert cover.width() == cover.height() == 512
    wait_for(lambda: "cover" in window.state)
    assert DocumentState(str(files / "outline.pdf"), 8)["cover"][0] == "https://litter.example/cover.png"

    window.set_setting("discord", False)  # clears it
    wait_for(lambda: discord.activities()[-1] is None)
    window.set_setting("discord", True)  # the saved address: no second upload
    wait_for(lambda: discord.activities()[-1] is not None)
    assert len(discord.uploads) == 1


def test_no_discord_running(tmp_path, monkeypatch):
    monkeypatch.setattr(presence, "pipe_paths", lambda: [str(tmp_path / "discord-ipc-0")])
    with pytest.raises(OSError):
        presence.Connection(presence.CLIENT_ID)


def test_cover_is_the_top_of_a_landscape_page_too(files):
    document = Document(str(files / "mixed.pdf"))
    assert document.title == "mixed"
    assert QImage.fromData(document.cover_png(64)).size().toTuple() == (64, 64)


def test_upload_sends_a_form_litterbox_accepts(monkeypatch):
    import email
    from http.server import BaseHTTPRequestHandler, HTTPServer

    got = {}

    class Litterbox(BaseHTTPRequestHandler):
        def do_POST(self):
            got["type"] = self.headers["Content-Type"]
            got["body"] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"https://litter.catbox.moe/abc.png")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Litterbox)
    threading.Thread(target=server.handle_request, daemon=True).start()
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setattr(presence, "UPLOAD_URL", f"http://127.0.0.1:{server.server_port}/api.php")
    assert presence.upload(b"\x89PNG data") == "https://litter.catbox.moe/abc.png"
    form = email.message_from_bytes(f"Content-Type: {got['type']}\r\n\r\n".encode() + got["body"])
    fields = {part.get_param("name", header="content-disposition"): part for part in form.get_payload()}
    assert fields["reqtype"].get_payload() == "fileupload" and fields["time"].get_payload() == "72h"
    assert fields["fileToUpload"].get_filename() == "cover.png"
    assert fields["fileToUpload"].get_payload(decode=True) == b"\x89PNG data"
    server.server_close()
    monkeypatch.setattr(presence, "UPLOAD_URL", "http://127.0.0.1:9/nothing")  # nobody listening
    assert presence.upload(b"x") is None
