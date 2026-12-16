#!/usr/bin/env python3
import fcntl
import hashlib
import json
import logging
import mimetypes
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    from PIL import Image, ExifTags
    _EXIF_DATE_TAG = next(
        (k for k, v in ExifTags.TAGS.items() if v == "DateTimeOriginal"),
        None,
    )
except ImportError:
    Image = None
    _EXIF_DATE_TAG = None

HOME = Path(os.environ.get("HOME", "/home/m"))
INBOX_ROOT = HOME / "Pictures" / "PhoneInbox"
LOCK_PATH = HOME / ".cache" / "phone-archiver.lock"

MID_TRANSFER_GUARD_SECONDS = 60
RETENTION_DAYS = int(os.environ.get("PHONE_ARCHIVER_RETENTION_DAYS", "30"))
RETENTION_SECONDS = RETENTION_DAYS * 86400
SKIP_NAMES = {".stfolder", ".stversions", ".stignore"}
SKIP_SUFFIXES = (".tmp", ".partial", ".part")
SKIP_INFIX = ".sync-conflict-"

PHOTO_ROOT = HOME / "Pictures" / "Photos"
VIDEO_ROOT = HOME / "Videos" / "Phone"
AUDIO_ROOT = HOME / "Documents" / "PhoneAudio"
DOWNLOAD_ROOT = HOME / "Documents" / "PhoneDownloads"

INDEX_PATH = HOME / ".cache" / "phone-archiver-hashes.json"
DEST_ROOTS = [PHOTO_ROOT, VIDEO_ROOT, AUDIO_ROOT, DOWNLOAD_ROOT]
REBUILD = os.environ.get("PHONE_ARCHIVER_REBUILD_INDEX", "") == "1"


AUDIO_EXT = {".mp3", ".m4a", ".ogg", ".opus", ".aac", ".wav", ".flac", ".amr", ".mka"}


def mime_kind(path):
    mime, _ = mimetypes.guess_type(path.name)
    if mime is None:
        if path.suffix.lower() in AUDIO_EXT:
            return "audio"
        return None
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    return None


def camera_router(path):
    kind = mime_kind(path)
    if kind == "video":
        return VIDEO_ROOT
    return PHOTO_ROOT


def whatsapp_router(path):
    kind = mime_kind(path)
    if kind == "video":
        return VIDEO_ROOT
    if kind == "image":
        return PHOTO_ROOT
    if kind == "audio":
        return AUDIO_ROOT
    return DOWNLOAD_ROOT


def recordings_router(_path):
    return AUDIO_ROOT


def download_router(_path):
    return DOWNLOAD_ROOT


# Each label pairs with a DRAINED label in phone-media.py and a
# PhoneInbox/<label> tmpfiles dir; keep them in sync.
BUCKETS = [
    ("dcim", camera_router),
    ("pictures", camera_router),
    ("movies", camera_router),
    ("whatsapp", whatsapp_router),
    ("recordings", recordings_router),
    ("downloads", download_router),
]


def should_skip(path, now):
    name = path.name
    if name in SKIP_NAMES:
        return True
    if name.endswith(SKIP_SUFFIXES):
        return True
    if SKIP_INFIX in name:
        return True
    try:
        age = now - path.stat().st_mtime
    except FileNotFoundError:
        return True
    if age < MID_TRANSFER_GUARD_SECONDS:
        return True
    if age < RETENTION_SECONDS:
        return True
    return False


def exif_date(path):
    if Image is None or _EXIF_DATE_TAG is None:
        return None
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return None
            raw = exif.get(_EXIF_DATE_TAG)
            if not raw:
                return None
            return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
    except (OSError, ValueError, KeyError):
        return None


def file_date(path):
    return exif_date(path) or datetime.fromtimestamp(path.stat().st_mtime)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


NAME_MAX_BYTES = 200


def fitted(name, short_hash):
    if len(name.encode()) <= NAME_MAX_BYTES:
        return name
    path = Path(name)
    room = NAME_MAX_BYTES - len(path.suffix.encode()) - 9
    stem = path.stem.encode()[:room].decode("utf-8", "ignore")
    return f"{stem}-{short_hash[:8]}{path.suffix}"


def unique_dest(dest_dir, name, short_hash):
    name = fitted(name, short_hash)
    candidate = dest_dir / name
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    return dest_dir / f"{stem}-{short_hash[:8]}{suffix}"


def load_index():
    if not INDEX_PATH.exists():
        return {}
    try:
        with open(INDEX_PATH) as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def save_index(index):
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = INDEX_PATH.with_suffix(INDEX_PATH.suffix + ".tmp")
    with open(tmp, "w") as f:
        json.dump(index, f)
    os.replace(tmp, INDEX_PATH)


def build_index(roots, log):
    index = {}
    for root in roots:
        if not root.is_dir():
            continue
        n = 0
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.name.endswith(SKIP_SUFFIXES):
                continue
            try:
                index[sha256_of(path)] = str(path)
                n += 1
            except OSError:
                continue
        log.info("index: %s -> %d entries", root, n)
    log.info("index built: %d total entries", len(index))
    return index


def archive_one(src, dest_root, index, log):
    date = file_date(src)
    dest_dir = dest_root / f"{date.year:04d}" / f"{date.month:02d}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    src_hash = sha256_of(src)

    known = index.get(src_hash)
    if known:
        known_path = Path(known)
        if known_path != src and known_path.exists():
            src.unlink()
            log.info("dup-removed (content): %s -> %s", src, known_path)
            return
        if not known_path.exists():
            del index[src_hash]

    existing = dest_dir / fitted(src.name, src_hash)
    if existing.exists():
        if sha256_of(existing) == src_hash:
            src.unlink()
            log.info("dup-removed: %s (already at %s)", src, existing)
            return

    dest = unique_dest(dest_dir, src.name, src_hash)
    partial = dest.with_suffix(dest.suffix + ".partial")
    shutil.copy2(src, partial)

    if sha256_of(partial) != src_hash:
        log.error("hash mismatch on copy: %s -> %s; leaving source", src, partial)
        partial.unlink(missing_ok=True)
        return

    partial.rename(dest)
    src.unlink()
    index[src_hash] = str(dest)
    log.info("archived: %s -> %s", src, dest)


def walk_bucket(bucket_dir, router, index, log):
    now = time.time()
    for path in bucket_dir.rglob("*"):
        if not path.is_file():
            continue
        if should_skip(path, now):
            continue
        if any(part in SKIP_NAMES for part in path.relative_to(bucket_dir).parts):
            continue
        try:
            archive_one(path, router(path), index, log)
        except Exception as e:
            log.exception("failed: %s: %s", path, e)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )
    log = logging.getLogger("phone-archiver")

    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_PATH, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.info("another instance running; exiting")
            return 0

        if not INBOX_ROOT.exists():
            log.info("inbox root %s missing; nothing to do", INBOX_ROOT)
            return 0

        if REBUILD or not INDEX_PATH.exists():
            log.info("building content index")
            index = build_index(DEST_ROOTS, log)
            save_index(index)
        else:
            index = load_index()

        baseline = dict(index)

        for name, router in BUCKETS:
            bucket_dir = INBOX_ROOT / name
            if not bucket_dir.is_dir():
                continue
            walk_bucket(bucket_dir, router, index, log)

        if index != baseline:
            save_index(index)

    return 0


if __name__ == "__main__":
    sys.exit(main())
