import argparse
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

from gallery.cli import run
from gallery.contracts import read, validate_tree, write
from gallery.github import GitHub
from gallery.indexer import publish
from gallery.scanner import scan
from scripts.make_demo import generate


class MemoryGitHub:
    def __init__(self, fail_at=None):
        self.releases = {}
        self.fail_at = fail_at
        self.calls = 0

    def release(self, tag, title=None, target=None, notes=""):
        return self.releases.setdefault(tag, {"tag": tag, "images": {}})

    def upload(self, release, image):
        self.calls += 1
        if self.calls == self.fail_at:
            raise RuntimeError("Injected upload failure")
        images = release["images"]
        if image["filename"] in images:
            if images[image["filename"]] != image["sha256"]:
                raise ValueError("Immutable attachment conflict")
            return "existing"
        images[image["filename"]] = image["sha256"]
        return "uploaded"


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        generate(self.root / "source", count=3)
        self.folder = next((self.root / "source").iterdir())
        self.state = self.root / "state"
        self.output = self.root / "data"

    def tearDown(self):
        self.tmp.cleanup()

    def args(self, **changes):
        values = dict(command="rebuild", path=str(self.root / "source"), state=str(self.state),
                      output=str(self.output), repository="example/gallery", target="dev", retries=0,
                      dry_run=False)
        return argparse.Namespace(**(values | changes))

    def test_metadata_actual_format_duplicate_and_rename(self):
        original = self.folder / "source-001.jpg"
        shutil.copy(original, self.folder / "duplicate.jpg")
        (self.folder / "source-003.png").rename(self.folder / "wrong-extension.jpg")
        album, duplicates = scan(self.folder, self.state)
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(len(album["images"]), 3)
        png = next(i for i in album["images"] if i["format"] == "png")
        self.assertTrue(png["filename"].endswith(".png"))
        self.assertEqual(len(png["sha256"]), 64)
        before = {i["sha256"]: i["filename"] for i in album["images"]}
        original.unlink()
        (self.folder / "duplicate.jpg").rename(self.folder / "renamed.jpg")
        after, _ = scan(self.folder, self.state)
        self.assertEqual(before, {i["sha256"]: i["filename"] for i in after["images"]})

    def test_removal_and_addition_never_reuses_number(self):
        album, _ = scan(self.folder, self.state)
        (self.folder / "source-002.jpg").unlink()
        from PIL import Image
        Image.new("RGB", (40, 30), "red").save(self.folder / "new.png")
        after, _ = scan(self.folder, self.state)
        self.assertIn("004.png", [i["filename"] for i in after["images"]])
        self.assertNotIn(album["images"][1]["filename"], [i["filename"] for i in after["images"]])

    def test_failure_resume_and_idempotency(self):
        client = MemoryGitHub(fail_at=3)
        with self.assertRaisesRegex(RuntimeError, "Injected"):
            run(self.args(), client)
        self.assertFalse(self.output.exists())
        self.assertTrue(self.state.exists())
        client.fail_at = None
        result = run(self.args(), client)
        self.assertEqual(result["uploaded"], 4)
        self.assertEqual(result["existing"], 2)
        before = {p.relative_to(self.output): p.read_bytes() for p in self.output.rglob('*.json')}
        result = run(self.args(), client)
        self.assertEqual((result["uploaded"], result["existing"]), (0, 6))
        self.assertEqual(before, {p.relative_to(self.output): p.read_bytes() for p in self.output.rglob('*.json')})
        self.assertEqual(validate_tree(self.output)["uniqueImages"], 6)

    def test_dry_run_no_state_index_or_network(self):
        result = run(self.args(dry_run=True))
        self.assertTrue(result["dryRun"])
        self.assertFalse(self.state.exists())
        self.assertFalse(self.output.exists())

    def test_unapproved_batch_has_no_remote_writes(self):
        data = read(self.folder / "album.json")
        data["redistributable"] = False
        write(self.folder / "album.json", data)
        client = MemoryGitHub()
        with self.assertRaises(Exception):
            run(self.args(), client)
        self.assertFalse(client.releases)
        self.assertFalse(self.state.exists())

    def test_inconsistent_index_and_unsupported_version(self):
        run(self.args(), MemoryGitHub())
        manifest = read(self.output / "manifest.json")
        manifest["imageCount"] += 1
        write(self.output / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "totals"):
            validate_tree(self.output)
        manifest["schemaVersion"] = 2
        write(self.output / "manifest.json", manifest)
        with self.assertRaises(Exception):
            validate_tree(self.output)

    def test_single_album_preserves_others_and_staging_rollback(self):
        run(self.args(), MemoryGitHub())
        before = read(self.output / "albums.json")
        album, _ = scan(self.folder, self.state)
        publish(self.output, "example/gallery", [album])
        self.assertEqual(len(read(self.output / "albums.json")["albums"]), 2)
        album["imageCount"] = 99
        with self.assertRaises(ValueError):
            publish(self.output, "example/gallery", [album])
        self.assertEqual(read(self.output / "albums.json")["albums"], before["albums"])

    def test_pruning_requires_flag_and_repository_confirmation(self):
        client = MemoryGitHub()
        run(self.args(), client)
        remaining = self.root / "remaining"
        remaining.mkdir()
        shutil.copytree(self.folder, remaining / self.folder.name)
        args = self.args(path=str(remaining))
        planned = run(self.args(path=str(remaining), dry_run=True))
        self.assertEqual(len(planned["removedFromIndex"]), 1)
        with self.assertRaisesRegex(ValueError, "allow-prune"):
            run(args, client)
        result = run(self.args(path=str(remaining), allow_prune=True, confirm="example/gallery"), client)
        self.assertEqual(result["index"]["albums"], 1)

    def test_lock_prevents_simultaneous_writers(self):
        from gallery.locking import operation_lock
        with operation_lock(self.state):
            with self.assertRaisesRegex(ValueError, "lock"):
                with operation_lock(self.state):
                    self.fail("Lock should have rejected a second writer")
        self.assertFalse((self.state / ".operation.lock").exists())

    def test_full_rebuild_repairs_corrupt_manifest(self):
        client = MemoryGitHub()
        run(self.args(), client)
        manifest = read(self.output / "manifest.json")
        manifest["imageCount"] = 999
        write(self.output / "manifest.json", manifest)
        result = run(self.args(), client)
        self.assertEqual(result["index"]["images"], 6)


class TransportTests(unittest.TestCase):
    def client(self):
        with patch("gallery.github.credentials", return_value="test-only"):
            return GitHub("example/gallery", retries=1)

    def test_transient_request_retries(self):
        client = self.client()
        bad, good = requests.Response(), requests.Response()
        bad.status_code, good.status_code = 503, 200
        with patch.object(client.session, "request", side_effect=[bad, good]) as request, patch("time.sleep"):
            self.assertIs(client.request("GET", "https://api.github.com/test"), good)
            self.assertEqual(request.call_count, 2)

    def test_ambiguous_upload_reconciles_without_second_post(self):
        client = self.client()
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "test.jpg"
            file.write_bytes(b"synthetic")
            image = {"filename": "001.jpg", "_path": str(file)}
            with patch.object(client, "assets", side_effect=[{}, {"001.jpg": {"id": 1}}]), \
                 patch.object(client, "verify") as verify, \
                 patch.object(client.session, "post", side_effect=requests.Timeout) as post, patch("time.sleep"):
                self.assertEqual(client.upload({"upload_url": "https://uploads.github.com/test"}, image), "existing")
                self.assertEqual(post.call_count, 1)
                verify.assert_called_once()

    def test_remote_conflict_does_not_upload(self):
        client = self.client()
        with patch.object(client, "assets", return_value={"001.jpg": {"id": 1}}), \
             patch.object(client, "verify", side_effect=ValueError("hash conflict")), \
             patch.object(client.session, "post") as post:
            with self.assertRaisesRegex(ValueError, "conflict"):
                client.upload({"upload_url": "https://uploads.github.com/test"}, {"filename": "001.jpg"})
            post.assert_not_called()

    def test_existing_release_cannot_be_repurposed_or_promoted(self):
        client = self.client()
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"prerelease": true, "draft": false, "name": "001 Original"}'
        with patch.object(client, "request", return_value=response):
            with self.assertRaisesRegex(ValueError, "different album"):
                client.release("album-001", title="001 Different")
        response._content = b'{"prerelease": false, "draft": false, "name": "001 Original"}'
        with patch.object(client, "request", return_value=response):
            with self.assertRaisesRegex(ValueError, "prerelease"):
                client.release("album-001")


if __name__ == "__main__":
    unittest.main()
