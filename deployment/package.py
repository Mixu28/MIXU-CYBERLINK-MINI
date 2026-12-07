"""Verify MINI release inventories and detached, local Ed25519 updates."""

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import tempfile

PRODUCT = "org.mixu.cyberlinkmini"
ENTRY = PRODUCT + ".installed"
WIDGET = PRODUCT + ".launcher"
MANIFEST = "PACKAGE-MANIFEST.json"
LIMIT = 48 * 1024 * 1024
MAX_FILES = 180
OPENSSL = "/usr/bin/openssl"


class Failure(Exception):
    def __init__(self, key, detail=""):
        super().__init__(key, detail)
        self.key, self.detail = key, str(detail)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", value):
        raise Failure("version", value)
    return tuple(map(int, value.split(".")))


def decode(data):
    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("Duplicate JSON member")
        return result
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise Failure("manifest") from exc


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def bounded(path, limit=LIMIT):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise Failure("missing", path)
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise Failure("size", path)
    return data


def checked_name(name):
    pure = PurePosixPath(name)
    if (str(pure) != name or pure.is_absolute() or not pure.parts
            or any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part) for part in pure.parts)
            or len(name) > 220):
        raise Failure("manifest", name)
    return name


def validate(raw, files):
    metadata = decode(raw)
    if not isinstance(metadata, dict) or set(metadata) != {"schema", "product", "version", "files"}:
        raise Failure("manifest")
    if metadata["product"] != PRODUCT or type(metadata["schema"]) is not int or metadata["schema"] != 1:
        raise Failure("manifest")
    version(metadata["version"])
    listed = metadata["files"]
    required = {"VERSION", "install.sh", "uninstall.sh", "deployment/manager.py", "deployment/package.py",
                "deployment/messages.json", "deployment/launch.py", "deployment/registry.py", "mini_desktop/__main__.py",
                "deployment/widget/metadata.json", "deployment/widget/main.qml",
                "resources/CYBER-INTRO-GOLD/reference/assets/icons/mixu-cyberlink-512.png",
                "mini_host/engine.py", "mini_web/server.py", "mini_web/static/index.html"}
    if (not isinstance(listed, dict) or not required <= listed.keys() or set(files) != set(listed)
            or len(files) > MAX_FILES or sum(map(len, files.values())) > LIMIT):
        raise Failure("manifest")
    for name, info in listed.items():
        checked_name(name)
        if (not isinstance(info, dict) or set(info) != {"sha256", "mode"}
                or info["mode"] not in (0o644, 0o755) or not is_hash(info["sha256"])
                or digest(files[name]) != info["sha256"]):
            raise Failure("checksum", name)
    if files["VERSION"] != (metadata["version"] + "\n").encode():
        raise Failure("version", "VERSION")
    return metadata, files | {MANIFEST: raw}


def from_tree(root):
    raw = bounded(root / MANIFEST, 128 * 1024)
    info = decode(raw)
    files = info.get("files") if isinstance(info, dict) else None
    if not isinstance(files, dict) or len(files) > MAX_FILES:
        raise Failure("manifest")
    result, total = {}, 0
    for name in files:
        path = root / checked_name(name)
        if path.resolve() != path:
            raise Failure("unsafe", path)
        data = bounded(path, LIMIT - total)
        result[name] = data
        total += len(data)
    return validate(raw, result)


def from_archive(blob):
    files, total = {}, 0
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r|gz") as archive:
            for entry in archive:
                name = checked_name(entry.name)
                total += entry.size
                if (entry.type != tarfile.REGTYPE or name in files or entry.size < 0
                        or total > LIMIT or len(files) >= MAX_FILES + 1):
                    raise Failure("manifest", name)
                with archive.extractfile(entry) as file:
                    files[name] = file.read()
    except (tarfile.TarError, OSError, EOFError) as exc:
        raise Failure("manifest") from exc
    raw = files.pop(MANIFEST, None)
    if raw is None or len(raw) > 128 * 1024:
        raise Failure("manifest")
    return validate(raw, files)


def signed_update(manifest, signature, archive, trust):
    if not trust.is_file() or trust.is_symlink():
        raise Failure("trust", trust)
    raw = bounded(manifest, 16_384)
    sig = bounded(signature, 64)
    key = bounded(trust, 8192)
    if len(sig) != 64:
        raise Failure("signature")
    with tempfile.TemporaryDirectory(prefix="mini-update-verify-") as directory:
        folder = Path(directory)
        for name, data in (("manifest", raw), ("signature", sig), ("key", key)):
            (folder / name).write_bytes(data)
        def openssl(*args):
            try:
                return subprocess.run([OPENSSL, *args], cwd=folder, capture_output=True, timeout=8, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise Failure("signature") from exc
        public = openssl("pkey", "-pubin", "-in", "key", "-outform", "DER")
        if (public.returncode or len(public.stdout) != 44
                or not public.stdout.startswith(bytes.fromhex("302a300506032b6570032100"))):
            raise Failure("signature")
        proof = openssl("pkeyutl", "-verify", "-pubin", "-inkey", "key", "-rawin", "-in", "manifest",
                        "-sigfile", "signature")
        if proof.returncode:
            raise Failure("signature")
    doc = decode(raw)
    if (not isinstance(doc, dict) or set(doc) != {"schema", "product", "version", "archive_sha256"}
            or doc["product"] != PRODUCT or type(doc["schema"]) is not int
            or doc["schema"] != 1 or not is_hash(doc["archive_sha256"])):
        raise Failure("manifest")
    expected = version(doc["version"])
    blob = bounded(archive)
    if digest(blob) != doc["archive_sha256"]:
        raise Failure("checksum", archive)
    pack = from_archive(blob)
    if version(pack[0]["version"]) != expected:
        raise Failure("version", doc["version"])
    return pack
