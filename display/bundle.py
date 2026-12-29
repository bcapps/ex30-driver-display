"""One signed dashboard. Never trust filenames, commands or keys from the car."""
import json
import struct
from pathlib import Path

APP = Path(__file__).resolve().parent
KEY = APP / "update.pub"
UPDATE = Path("ex30-display/dashboard.ex30")
MODULES = ("stream", "cluster", "dashboard")
LIMIT = 65536
HEADER = struct.Struct(">4sII")
MAGIC = b"EXD1"
SIGNATURE = 64


def header(data):
    if len(data) < HEADER.size:
        raise ValueError("Short header")
    magic, build, size = HEADER.unpack_from(data)
    if magic != MAGIC or not 0 < build <= 0x7fffffff or not HEADER.size + SIGNATURE < size <= LIMIT:
        raise ValueError("Invalid dashboard header")
    return build, size


def verify(data):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    build, size = header(data)
    if len(data) != size:
        raise ValueError("Wrong package size")
    key = Ed25519PublicKey.from_public_bytes(KEY.read_bytes())
    try:
        key.verify(data[-SIGNATURE:], data[:-SIGNATURE])
    except InvalidSignature as error:
        raise ValueError("Invalid dashboard signature") from error
    return build


def read_dashboard(path):
    try:
        with path.open("rb") as package:
            data = package.read(LIMIT + 1)
    except FileNotFoundError:
        return 0, b""
    try:
        return verify(data), data
    except ValueError as error:
        print("Ignoring invalid dashboard:", error, flush=True)
        return 0, b""


def pack(key, build):
    files = {name: (APP / f"{name}.py").read_text(encoding="utf-8") for name in MODULES}
    for name, source in files.items():
        compile(source, name, "exec")
    body = json.dumps(files, ensure_ascii=False, separators=(",", ":")).encode()
    data = HEADER.pack(MAGIC, build, HEADER.size + len(body) + SIGNATURE) + body
    header(data)
    return data + key.sign(data)
