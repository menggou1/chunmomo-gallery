"""GitHub REST transport. No overwrites, deletes, token logging, or implicit upstream writes."""
import hashlib
import os
import re
import shutil
import subprocess
import time

import requests


def credentials():
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token
    if shutil.which("gh"):
        result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout.strip()
    result = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                            capture_output=True, text=True, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if values.get("password"):
        return values["password"]
    raise ValueError("Set GH_TOKEN/GITHUB_TOKEN or authenticate GitHub CLI / Git credential manager")


class GitHub:
    def __init__(self, repository, retries=3):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Invalid owner/repository")
        self.repository, self.retries = repository, retries
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {credentials()}",
                                     "Accept": "application/vnd.github+json",
                                     "X-GitHub-Api-Version": "2022-11-28"})
        self.base = f"https://api.github.com/repos/{repository}"

    def request(self, method, url, **kwargs):
        for attempt in range(self.retries + 1):
            try:
                response = self.session.request(method, url, timeout=(15, 120), **kwargs)
                if response.status_code not in (429, 500, 502, 503, 504):
                    return response
            except requests.RequestException:
                if attempt == self.retries:
                    raise RuntimeError("GitHub network request failed; retry to resume") from None
            if attempt == self.retries:
                raise RuntimeError("GitHub retries exhausted; retry to resume")
            time.sleep(min(2 ** attempt, 8))

    @staticmethod
    def checked(response):
        if not response.ok:
            raise RuntimeError(f"GitHub operation failed (HTTP {response.status_code}); no index published")
        return response.json()

    def release(self, tag, title=None, target=None, notes=""):
        response = self.request("GET", f"{self.base}/releases/tags/{tag}")
        if response.status_code == 404 and title:
            response = self.request("POST", f"{self.base}/releases", json={
                "tag_name": tag, "name": title, "target_commitish": target, "prerelease": True,
                "make_latest": "false", "body": notes})
            # A timeout may have completed the creation; resolve before retrying.
            if response.status_code == 422:
                response = self.request("GET", f"{self.base}/releases/tags/{tag}")
        release = self.checked(response)
        if not release["prerelease"] or release.get("draft"):
            raise ValueError(f"{tag} must be a published prerelease")
        if title and release["name"] != title:
            raise ValueError(f"{tag} already belongs to a different album title; refusing to repurpose it")
        return release

    def assets(self, release):
        result, page = {}, 1
        while True:
            batch = self.checked(self.request("GET", f"{self.base}/releases/{release['id']}/assets",
                                             params={"per_page": 100, "page": page}))
            for item in batch:
                if item["name"] in result:
                    raise ValueError("Duplicate remote asset names")
                result[item["name"]] = item
            if len(batch) < 100:
                return result
            page += 1

    def verify(self, asset, image):
        if asset["size"] != image["bytes"] or asset.get("state") != "uploaded":
            raise ValueError(f"Remote size/state mismatch: {image['filename']}")
        # Download independently even when GitHub supplies a digest.
        digest = hashlib.sha256()
        response = self.request("GET", f"{self.base}/releases/assets/{asset['id']}",
                                headers={"Accept": "application/octet-stream"}, stream=True)
        if not response.ok:
            raise RuntimeError(f"Asset download failed (HTTP {response.status_code})")
        with response:
            for chunk in response.iter_content(1024 * 1024):
                digest.update(chunk)
        if digest.hexdigest() != image["sha256"]:
            raise ValueError(f"Remote SHA-256 mismatch: {image['filename']}; refusing overwrite")

    def upload(self, release, image):
        url = release["upload_url"].split("{")[0]
        # Reconcile after every uncertain POST. Never retry an upload blindly.
        for attempt in range(self.retries + 1):
            assets = self.assets(release)
            if image["filename"] in assets:
                self.verify(assets[image["filename"]], image)
                return "existing"
            try:
                with open(image["_path"], "rb") as handle:
                    response = self.session.post(url, params={"name": image["filename"]}, data=handle,
                                                 headers={"Content-Type": "application/octet-stream"},
                                                 timeout=(15, 120))
                if response.ok:
                    self.verify(response.json(), image)
                    return "uploaded"
                if response.status_code not in (422, 429, 500, 502, 503, 504):
                    self.checked(response)
            except requests.RequestException:
                pass
            if attempt < self.retries:
                time.sleep(min(2 ** attempt, 8))
        raise RuntimeError(f"Upload failed: {image['filename']}; rerun to resume")
