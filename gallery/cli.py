import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

from .contracts import read, validate, validate_tree, write
from .github import GitHub
from .indexer import publish
from .locking import operation_lock
from .scanner import scan


def run(args, client=None):
    if args.command == "validate":
        return validate_tree(args.path)
    if args.command == "verify":
        result = validate_tree(args.output)
        client = client or GitHub(args.repository)
        catalog = read(Path(args.output) / "albums.json")
        if catalog["repository"] != args.repository:
            raise ValueError("Repository mismatch")
        for summary in catalog["albums"]:
            album = read(Path(args.output) / "albums" / f"{summary['id']}.json")
            release = client.release(album["releaseTag"])
            assets = client.assets(release)
            for image in album["images"]:
                if image["filename"] not in assets:
                    raise ValueError(f"Missing remote attachment: {image['filename']}")
                client.verify(assets[image["filename"]], image)
        return {**result, "verified": True}
    roots = [Path(args.path)]
    if args.command == "rebuild":
        roots = sorted(p for p in Path(args.path).iterdir() if p.is_dir())
        if not roots:
            raise ValueError("No album directories")
    albums, duplicates = [], []
    # Inspect/authorize the full batch before any remote writes.
    for root in roots:
        album, dupes = scan(root, args.state, persist=False)
        if any(a["id"] == album["id"] for a in albums):
            raise ValueError("Duplicate original album number")
        albums.append(album)
        duplicates.extend({"album": album["id"], **d} for d in dupes)
    hashes = {}
    for album in albums:
        for image in album["images"]:
            hashes.setdefault(image["sha256"], []).append(f"{album['id']}/{image['filename']}")
    summary = {"albums": len(albums), "images": sum(a["imageCount"] for a in albums),
               "duplicates": duplicates, "sharedHashes": [v for v in hashes.values() if len(v) > 1]}
    if args.command == "scan":
        if not args.dry_run:
            for root in roots:
                scan(root, args.state)
        return {**summary, "details": albums, "dryRun": args.dry_run}
    for album in albums:
        validate("album", {**album, "images": [{k: v for k, v in i.items() if not k.startswith('_')}
                                               for i in album["images"]]})
    removed = []
    if args.command == "rebuild" and (Path(args.output) / "albums.json").exists():
        old = read(Path(args.output) / "albums.json")
        removed = sorted({a["id"] for a in old["albums"]} - {a["id"] for a in albums})
    summary["removedFromIndex"] = removed
    if args.dry_run:
        return {**summary, "dryRun": True, "plannedReleases": [a["releaseTag"] for a in albums]}
    if removed and not (getattr(args, "allow_prune", False) and getattr(args, "confirm", None) == args.repository):
        raise ValueError("Rebuild would remove albums from index; inspect --dry-run, then use "
                         "--allow-prune --confirm OWNER/REPOSITORY")
    # Reserve numbers before network I/O: failed uploads cannot cause reuse.
    for root in roots:
        scan(root, args.state)
    client = client or GitHub(args.repository, retries=args.retries)
    uploaded, existing = 0, 0
    for album in albums:
        release = client.release(album["releaseTag"], f"{album['id']} {album['name']}", args.target,
                                 "Image assets (prerelease).\n\n" + json.dumps(album["provenance"], ensure_ascii=False))
        for image in album["images"]:
            status = client.upload(release, image)
            uploaded += status == "uploaded"
            existing += status == "existing"
            print(f"{album['releaseTag']}/{image['filename']}: {status}, SHA-256 verified", file=sys.stderr)
    result = publish(args.output, args.repository, albums, full=args.command == "rebuild")
    return {**summary, "uploaded": uploaded, "existing": existing, "index": result}


def parser():
    result = argparse.ArgumentParser(description="Manage authorized album assets without overwrites or deletions")
    sub = result.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate")
    check.add_argument("path", nargs="?", default="public/data")
    for name in ("scan", "sync", "rebuild", "verify"):
        cmd = sub.add_parser(name)
        if name != "verify":
            cmd.add_argument("path")
        cmd.add_argument("--repository", default="menggou1/chunmomo-gallery")
        cmd.add_argument("--state", default="resources/registry")
        cmd.add_argument("--output", default="public/data")
        cmd.add_argument("--target", default="dev", help="Target commit or branch for new immutable tags")
        cmd.add_argument("--dry-run", action="store_true")
        cmd.add_argument("--retries", type=int, default=3)
        cmd.add_argument("--log", help="Write a JSON operation result (no credentials)")
        if name == "rebuild":
            cmd.add_argument("--allow-prune", action="store_true", help="Explicitly permit removing absent albums from index")
            cmd.add_argument("--confirm", help="Repeat OWNER/REPOSITORY to confirm index pruning")
    return result


def main():
    args = parser().parse_args()
    if getattr(args, "retries", 0) < 0:
        raise SystemExit("--retries must be nonnegative")
    try:
        mutating = args.command in ("scan", "sync", "rebuild") and not args.dry_run
        with operation_lock(args.state) if mutating else nullcontext():
            result = run(args)
        if getattr(args, "log", None) and not getattr(args, "dry_run", False):
            write(args.log, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as error:
        # Do not emit HTTP request objects or credentials.
        result = {"status": "failed", "error": str(error)}
        if getattr(args, "log", None) and not getattr(args, "dry_run", False):
            write(args.log, result)
        print(json.dumps(result, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1) from None
