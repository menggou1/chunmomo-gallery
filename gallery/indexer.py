"""Stage the entire catalog, validate it, then swap. No partial upload enters the catalog."""
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import ValidationError

from .contracts import read, validate, validate_tree, write


def publish(root, repository, albums, full=False):
    root = Path(root)
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".index-", dir=root.parent))
    backup = root.with_name(root.name + ".previous")
    try:
        merged = {}
        if root.exists() and not full:
            validate_tree(root)
            if read(root / "albums.json")["repository"] != repository:
                raise ValueError("Cannot change repository of existing index")
            merged = {p.stem: read(p) for p in (root / "albums").glob("*.json")}
        for album in albums:
            clean = {**album, "images": [{k: v for k, v in i.items() if not k.startswith('_')}
                                         for i in album["images"]]}
            validate("album", clean)
            merged[album["id"]] = clean
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ordered = sorted(merged.values(), key=lambda a: int(a["id"]))
        # Remote verification on a no-op sync must not churn catalog timestamps or bytes.
        try:
            existing_totals = validate_tree(root)
        except (ValueError, ValidationError, OSError):
            existing_totals = None
        if existing_totals is not None:
            previous = read(root / "albums.json")
            summaries = [{k: v for k, v in a.items() if k not in ("images", "schemaVersion")} for a in ordered]
            if previous["repository"] == repository and previous["albums"] == summaries and all(
                (root / "albums" / f"{a['id']}.json").exists()
                and read(root / "albums" / f"{a['id']}.json") == a for a in ordered
            ):
                return existing_totals
        (staging / "albums").mkdir()
        for album in ordered:
            write(staging / "albums" / f"{album['id']}.json", album)
        write(staging / "albums.json", {"schemaVersion": 1, "repository": repository,
              "updatedAt": timestamp, "albums": [{k: v for k, v in a.items() if k not in ("images", "schemaVersion")}
                                                for a in ordered]})
        write(staging / "manifest.json", {"schemaVersion": 1, "repository": repository,
              "updatedAt": timestamp, "albumCount": len(ordered),
              "imageCount": sum(a["imageCount"] for a in ordered),
              "totalBytes": sum(a["totalBytes"] for a in ordered),
              "uniqueImageCount": len({i["sha256"] for a in ordered for i in a["images"]})})
        result = validate_tree(staging)
        if backup.exists():
            raise ValueError(f"Recovery directory exists: {backup}; inspect it before continuing")
        if root.exists():
            os.replace(root, backup)
        try:
            os.replace(staging, root)
        except OSError:
            if backup.exists():
                os.replace(backup, root)
            raise
        if backup.exists():
            shutil.rmtree(backup)
        return result
    finally:
        if staging.exists():
            shutil.rmtree(staging)
