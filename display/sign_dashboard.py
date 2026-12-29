"""Sign a dashboard for the car app using a 1Password Document or a local PEM."""
import argparse
import os
import subprocess
from getpass import getpass
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bundle import APP, KEY, header, pack

DOCUMENT = "EX30 Dashboard Signing"
ASSET = APP.parent / "ex30-companion-aaos/app/src/main/assets/dashboard.ex30"


def read_file(path):
    with path.open("rb") as source:
        if os.name == "posix" and os.fstat(source.fileno()).st_mode & 0o077:
            raise ValueError("Restrict the private key to its owner with chmod 600")
        return source.read()


def read_document(args):
    command = ["op", "document", "get", args.document or DOCUMENT]
    if args.account:
        command.extend(["--account", args.account])
    if args.vault:
        command.extend(["--vault", args.vault])
    try:
        return subprocess.run(command, check=True, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError):
        raise ValueError("Couldn’t read the signing document. Check 1Password CLI access, account, vault and title.") from None


def signing_key(pem, set_publisher=False):
    password = None
    if pem.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"):
        password = getpass("Dashboard key passphrase: ").encode()
    key = serialization.load_pem_private_key(pem, password=password)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Expected an Ed25519 private key")
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if set_publisher:
        KEY.write_bytes(public)
    elif public != KEY.read_bytes():
        raise ValueError("The signing key does not match display/update.pub")
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("build", nargs="?", type=int, help="Increasing Pi dashboard build number")
    action.add_argument("--check", action="store_true", help="Check the signing key without writing files")
    action.add_argument("--set-publisher", action="store_true", help="Replace display/update.pub with the selected public key")
    parser.add_argument("--account", help="1Password account")
    parser.add_argument("--vault", help="1Password vault")
    parser.add_argument("--document", help=f"1Password Document title or ID (default: {DOCUMENT})")
    parser.add_argument("--key", type=Path, help="Read an owner-only PKCS#8 PEM file instead of 1Password")
    args = parser.parse_args()
    if args.key and (args.document or args.account or args.vault):
        parser.error("Choose one key source")
    try:
        if args.build is not None:
            if not 0 < args.build <= 0x7fffffff:
                parser.error("Build must be between 1 and 2147483647")
            if ASSET.exists() and args.build <= header(ASSET.read_bytes())[0]:
                parser.error("Use a higher dashboard build number")
        pem = read_file(args.key) if args.key else read_document(args)
        key = signing_key(pem, args.set_publisher)
        if args.set_publisher or args.check:
            print("Wrote display/update.pub" if args.set_publisher else "Signing key matches display/update.pub")
            return
        data = pack(key, args.build)
    except (OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    ASSET.parent.mkdir(parents=True, exist_ok=True)
    temp = ASSET.with_suffix(".tmp")
    temp.write_bytes(data)
    temp.replace(ASSET)
    print(f"Dashboard {args.build} signed ({len(data)} bytes)")


if __name__ == "__main__":
    main()
