"""One schema shared by CLI, CI and browser; strict v1 with cross-file invariants."""
import json
import re
from pathlib import Path

from jsonschema import Draft7Validator

ROOT = Path(__file__).resolve().parent.parent


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def validate(kind, data):
    schema = read(ROOT / "schemas" / f"{kind}.schema.json")
    Draft7Validator(schema).validate(data)


def validate_tree(root):
    root = Path(root)
    manifest, catalog = read(root / "manifest.json"), read(root / "albums.json")
    validate("manifest", manifest)
    validate("albums", catalog)
    if manifest["repository"] != catalog["repository"]:
        raise ValueError("Repository mismatch")
    if manifest["updatedAt"] != catalog["updatedAt"]:
        raise ValueError("Generation mismatch")
    ids, hashes, count, size = set(), set(), 0, 0
    for summary in catalog["albums"]:
        ident = summary["id"]
        if ident in ids or summary["releaseTag"] != f"album-{ident}":
            raise ValueError("Duplicate album or mismatched tag")
        ids.add(ident)
        album = read(root / "albums" / f"{ident}.json")
        validate("album", album)
        for key in ("id", "name", "releaseTag", "cover", "imageCount", "totalBytes", "tags", "provenance"):
            if album[key] != summary[key]:
                raise ValueError(f"Album summary mismatch: {ident}/{key}")
        images = album["images"]
        names = [i["filename"] for i in images]
        orders = [i["order"] for i in images]
        numbers = [int(re.match(r"\d+", n)[0]) for n in names]
        if len(names) != len(set(names)) or len(numbers) != len(set(numbers)):
            raise ValueError("Duplicate image number")
        if orders != sorted(set(orders)) or album["cover"] not in names:
            raise ValueError("Invalid ordering or cover")
        if any(i["format"] != i["filename"].split('.')[1] or i["order"] != int(i["filename"].split('.')[0]) for i in images):
            raise ValueError("Format or sequence differs from filename")
        if len(images) != album["imageCount"] or sum(i["bytes"] for i in images) != album["totalBytes"]:
            raise ValueError("Album totals mismatch")
        for item in images:
            hashes.add(item["sha256"])
        count += len(images)
        size += album["totalBytes"]
    actual = {p.stem for p in (root / "albums").glob("*.json")}
    if actual != ids:
        raise ValueError("Missing or orphan album indexes")
    if (manifest["albumCount"], manifest["imageCount"], manifest["totalBytes"], manifest["uniqueImageCount"]) != (
        len(ids), count, size, len(hashes)
    ):
        raise ValueError("Global totals mismatch")
    return {"albums": len(ids), "images": count, "bytes": size, "uniqueImages": len(hashes)}
