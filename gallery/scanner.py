"""Scan real file formats; SHA identities keep numbers stable across renames/removals."""
import hashlib
import re
from pathlib import Path

from PIL import Image

from .contracts import read, write

FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif", "AVIF": "avif"}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan(directory, state_dir, persist=True, keep_duplicates=False):
    directory, state_dir = Path(directory), Path(state_dir)
    match = re.fullmatch(r"(\d{1,})[\s._-]+(.+)", directory.name)
    if not match:
        raise ValueError(f"Album directory must be '<number> <original name>': {directory.name}")
    ident = match[1].zfill(3)
    path = state_dir / f"{ident}.json"
    state = read(path) if path.exists() else {"id": ident, "next": 1, "numbers": {}}
    if state["id"] != ident or state["next"] <= max((int(v.split('.')[0]) for v in state["numbers"].values()), default=0):
        raise ValueError("Invalid numbering registry; restore the registry backup")
    provenance = read(directory / "album.json") if (directory / "album.json").exists() else {}
    seen, images, duplicates = {}, [], []
    for file in sorted(directory.iterdir(), key=lambda p: p.name.casefold()):
        if not file.is_file() or file.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}:
            continue
        with Image.open(file) as image:
            fmt, width, height = image.format, image.width, image.height
            image.verify()
        if fmt not in FORMATS:
            raise ValueError(f"Unsupported actual image format: {file.name}")
        digest = sha256(file)
        identity = digest
        if digest in seen:
            duplicates.append({"path": file.name, "duplicateOf": seen[digest]})
            if not keep_duplicates:
                continue
            identity = f"{digest}@{file.name}"
        else:
            seen[digest] = file.name
        if identity not in state["numbers"]:
            state["numbers"][identity] = f"{state['next']:03d}.{FORMATS[fmt]}"
            state["next"] += 1
        filename = state["numbers"][identity]
        images.append({"filename": filename, "order": int(filename.split('.')[0]), "width": width,
                       "height": height, "bytes": file.stat().st_size, "sha256": digest,
                       "format": FORMATS[fmt], "_path": str(file.resolve())})
    if not images:
        raise ValueError(f"No images in {directory}")
    images.sort(key=lambda item: item["order"])
    album = {"schemaVersion": 1, "id": ident, "name": match[2], "releaseTag": f"album-{ident}",
             "cover": images[0]["filename"], "imageCount": len(images),
             "totalBytes": sum(i["bytes"] for i in images), "tags": provenance.pop("tags", []),
             "provenance": provenance, "images": images}
    if persist:
        write(path, state)
    return album, duplicates
