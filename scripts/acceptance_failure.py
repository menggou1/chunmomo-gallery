"""Real Releases + injected HTTP 503 for one new upload: prove catalog stays unchanged."""
import hashlib
from pathlib import Path
from unittest.mock import patch

import requests

from gallery.cli import parser, run
from gallery.contracts import write
from gallery.github import GitHub

args = parser().parse_args(["rebuild", ".test-data/albums", "--retries", "0"])
client = GitHub(args.repository, retries=0)
release = client.release("album-002")
if "015.jpg" in client.assets(release):
    raise SystemExit("Fixture already completed. This one-time acceptance requires the original 14-image fixture.")
blocked = release["upload_url"].split("{")[0]
real_post = client.session.post
before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(args.output).rglob("*.json")}
failures = []


def post(url, **kwargs):
    if url == blocked and kwargs.get("params", {}).get("name") == "015.jpg":
        failures.append("album-002/015.jpg: injected HTTP 503")
        response = requests.Response()
        response.status_code = 503
        return response
    return real_post(url, **kwargs)


try:
    with patch.object(client.session, "post", side_effect=post):
        run(args, client)
except RuntimeError as error:
    after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(args.output).rglob("*.json")}
    assert failures and before == after
    write(".gallery/failure-evidence.json", {"injectedFailures": failures, "error": str(error),
          "indexUnchanged": before == after, "indexHashes": after})
    print("PASS: injected upload outage; all published index bytes unchanged")
else:
    raise SystemExit("Failure injection did not run; fixture must contain a NEW 015.jpg")
