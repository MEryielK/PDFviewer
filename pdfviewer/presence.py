"""Discord Rich Presence: shows what is being read on the user's Discord profile.

Talks to the Discord app on this computer over its local IPC pipe, and uploads
the cover picture to Litterbox, which keeps files for 3 days (Discord only
shows pictures from a public web address). Both happen on a background thread,
so a slow network or a closed Discord never stalls the app.
"""

import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.request
import uuid

from PySide6.QtCore import QObject, Signal

CLIENT_ID = "1583959835379105942"  # the "PDFviewer" app in Discord's developer portal
UPLOAD_URL = "https://litterbox.catbox.moe/resources/internals/api.php"
COVER_HOURS = 72  # how long Litterbox keeps an upload
RETRY_SECONDS = 20  # between tries to reach Discord when it is not running
GAP_SECONDS = 4  # Discord allows 5 updates in 20 seconds

HANDSHAKE, FRAME = 0, 1


def upload(png):
    """Public https address of `png` on Litterbox, or None if the upload fails."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in (("reqtype", b"fileupload"), ("time", f"{COVER_HOURS}h".encode())):
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + value + b"\r\n"
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="fileToUpload"; filename="cover.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode() + png + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        UPLOAD_URL, body, {"Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": "PDFviewer"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            url = response.read(2048).decode().strip()
    except Exception:  # http.client errors are not all OSErrors, and one must not end the worker
        return None
    return url if url.startswith("https://") else None


def pipe_paths():
    """Where a running Discord listens, in the order Discord's own libraries look."""
    if sys.platform == "win32":
        return [rf"\\.\pipe\discord-ipc-{i}" for i in range(10)]
    base = next((os.environ[name] for name in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP") if os.environ.get(name)), "/tmp")
    folders = [base, os.path.join(base, "app/com.discordapp.Discord"), os.path.join(base, "snap.discord")]
    return [os.path.join(folder, f"discord-ipc-{i}") for i in range(10) for folder in folders]


class Connection:
    """One open IPC connection to Discord, after the handshake."""

    def __init__(self, client_id):
        for path in pipe_paths():
            try:
                if sys.platform == "win32":
                    self.stream = open(path, "r+b", buffering=0)
                else:
                    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    sock.settimeout(10)
                    try:
                        sock.connect(path)
                    except OSError:
                        sock.close()
                        raise
                    self.stream = sock.makefile("rwb", buffering=0)
                break
            except OSError:
                continue
        else:
            raise OSError("Discord is not running")
        try:
            self.send(HANDSHAKE, {"v": 1, "client_id": client_id})
        except Exception:
            self.close()
            raise

    def send(self, opcode, payload):
        data = json.dumps(payload).encode()
        self.stream.write(struct.pack("<II", opcode, len(data)) + data)
        opcode, length = struct.unpack("<II", self._read(8))
        reply = json.loads(self._read(length))
        if opcode != FRAME or reply.get("evt") == "ERROR":
            raise OSError(f"Discord refused: {reply}")
        return reply

    def _read(self, size):
        data = b""
        while len(data) < size:
            chunk = self.stream.read(size - len(data))
            if not chunk:
                raise OSError("Discord closed the connection")
            data += chunk
        return data

    def set_activity(self, activity):
        self.send(FRAME, {"cmd": "SET_ACTIVITY", "args": {"pid": os.getpid(), "activity": activity}, "nonce": uuid.uuid4().hex})

    def close(self):
        try:
            self.stream.close()
        except OSError:
            pass


class Presence(QObject):
    """Keeps Discord showing the latest activity given to show()."""

    uploaded = Signal(object, str)  # the cover's owner, as given to show(), and its address

    def __init__(self, client_id=CLIENT_ID):
        super().__init__()
        self.client_id = client_id
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._wanted = (None, None)  # (activity or None to clear, (owner, picture) or None)
        self._shown = None  # what the app last asked for, to skip repeats
        threading.Thread(target=self._run, daemon=True).start()  # daemon: quitting closes the pipe, which clears it

    def show(self, activity, cover=None):
        """Show `activity` (a Discord activity dict, or None to clear). `cover`:
        (owner, picture) for its picture, where picture is an https address or
        PNG bytes to upload, once per owner."""
        shown = (activity, cover and (id(cover[0]), isinstance(cover[1], str) and cover[1]))
        if shown == self._shown:
            return
        self._shown = shown
        with self._lock:
            self._wanted = (activity, cover)
        self._wake.set()

    def _run(self):
        connection, sent, cover_url = None, None, None  # cover_url: (owner, address or None)
        while True:
            self._wake.wait(timeout=RETRY_SECONDS)
            self._wake.clear()
            with self._lock:
                activity, cover = self._wanted
            if cover and isinstance(cover[1], str):
                cover_url = cover
            elif cover and (cover_url is None or cover_url[0] is not cover[0]):
                cover_url = (cover[0], upload(cover[1]))  # a failed upload is not retried
                if cover_url[1]:
                    self.uploaded.emit(*cover_url)
            if activity and cover and cover_url[0] is cover[0] and cover_url[1]:
                assets = {"large_image": cover_url[1]}
                if "details" in activity:
                    assets["large_text"] = activity["details"]  # the title, shown when hovering the picture
                activity = {**activity, "assets": assets}
            if activity == sent:
                continue
            try:
                if connection is None:
                    if activity is None:
                        sent = None
                        continue
                    connection = Connection(self.client_id)
                connection.set_activity(activity)
            except (OSError, ValueError):
                if connection:
                    connection.close()
                connection = None
                continue  # try again later
            sent = activity
            if activity is None:
                connection.close()
                connection = None
            time.sleep(GAP_SECONDS)
