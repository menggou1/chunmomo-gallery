"""Reject image binaries in every reachable Git commit (including extension disguises)."""
import subprocess

paths = subprocess.check_output(["git", "rev-list", "--objects", "--all"], text=True)
objects = [line.split(" ", 1)[0] for line in paths.splitlines()]
result = subprocess.run(["git", "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                        input="\n".join(objects), text=True, capture_output=True, check=True)
count = 0
for line in result.stdout.splitlines():
    oid, kind = line.split()
    if kind != "blob":
        continue
    data = subprocess.check_output(["git", "cat-file", "blob", oid])
    if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n", b"GIF87a", b"GIF89a")) or (
        data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    ) or (data[4:8] == b"ftyp" and b"avif" in data[8:32]):
        raise SystemExit(f"Image binary found in Git object {oid}")
    count += 1
print(f"PASS: {count} Git blobs inspected; no image binaries")
