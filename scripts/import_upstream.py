"""Resume an attested upstream import; publish only complete, SHA-verified albums."""
import argparse
import hashlib
import threading
import time
import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from gallery.contracts import read, write, validate_tree
from gallery.github import GitHub
from gallery.indexer import publish
from gallery.scanner import scan
from scripts.audit_upstream import BASE, session

local = threading.local()


def transport():
    if not hasattr(local, 'session'):
        local.session = session()
    return local.session


def download(item, path):
    path = Path(path)
    if path.exists():
        raw = path.read_bytes()
        blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        if blob == item['gitBlobSha']:
            return
    response = transport().get(BASE + quote(item['sourcePath']), timeout=(8, 50))
    response.raise_for_status()
    raw = response.content
    blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    if blob != item['gitBlobSha'] or len(raw) != item['bytes']:
        raise ValueError('Downloaded source differs from pinned Git blob')
    path.write_bytes(raw)


class BatchGitHub(GitHub):
    def __init__(self, remove_stalled=False, verify_downloads=False, checkpoint=None):
        super().__init__('menggou1/chunmomo-gallery')
        self.cached = {}
        self.remove_stalled = remove_stalled
        self.verify_downloads = verify_downloads
        self.next_request_at = 0
        self.budget_lock = threading.Lock()
        self.checkpoint = checkpoint

    def wait_budget(self):
        while self.next_request_at > time.time():
            time.sleep(max(0, min(30, self.next_request_at - time.time())))

    def rate_limited(self, response):
        if response.status_code not in (403, 429):
            return False
        if response.headers.get('X-RateLimit-Remaining') == '0':
            resume = max(time.time() + 5, float(response.headers.get('X-RateLimit-Reset', time.time() + 60)) + 2)
        elif response.status_code == 429 or 'rate limit' in response.text.lower():
            resume = time.time() + float(response.headers.get('Retry-After', 60))
        else:
            return False
        with self.budget_lock:
            if resume > self.next_request_at + 1:
                self.next_request_at = resume
                if self.checkpoint:
                    write(self.checkpoint, {'resumeEpoch': resume})
                print({'rateLimited': True, 'resumeEpoch': resume}, flush=True)
        return True

    def request(self, method, url, **kwargs):
        attempt = 0
        while True:
            self.wait_budget()
            try:
                response = self.session.request(method, url, timeout=(15, 120), **kwargs)
            except requests.RequestException:
                if attempt >= self.retries:
                    raise RuntimeError('GitHub network request failed; checkpoint preserved') from None
                time.sleep(min(2 ** attempt, 8))
                attempt += 1
                continue
            if self.rate_limited(response):
                continue
            if response.status_code not in (500, 502, 503, 504) or attempt >= self.retries:
                return response
            time.sleep(min(2 ** attempt, 8))
            attempt += 1

    def assets(self, release):
        if release['id'] not in self.cached:
            self.cached[release['id']] = super().assets(release)
        return self.cached[release['id']]

    def verify(self, asset, image):
        if asset['size'] != image['bytes'] or asset.get('state') != 'uploaded':
            raise ValueError('Attachment size or state mismatch')
        if asset.get('digest'):
            if asset['digest'] != 'sha256:' + image['sha256']:
                raise ValueError('Attachment server SHA-256 mismatch')
            if not self.verify_downloads:
                return
        # Public binary download avoids spending REST read quota on every image.
        response = transport().get(asset['browser_download_url'], timeout=(8, 50))
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != image['sha256']:
            raise ValueError('Attachment SHA-256 mismatch')

    def upload(self, release, image):
        for attempt in range(4):
            assets = self.assets(release)
            stalled = assets.get(image['filename'])
            if stalled and stalled.get('state') == 'starter':
                if not self.remove_stalled:
                    raise ValueError('Stalled prior upload; use --remove-stalled-uploads --confirm OWNER/REPO')
                # Only unservable starter records, never an uploaded attachment.
                response = self.request('DELETE', f"{self.base}/releases/assets/{stalled['id']}")
                if response.status_code != 204:
                    self.checked(response)
                print({'removedStalledUpload': stalled['id'], 'filename': stalled['name'],
                       'priorState': stalled['state']}, flush=True)
                self.cached.pop(release['id'], None)
                continue
            if image['filename'] in assets:
                self.verify(assets[image['filename']], image)
                return 'existing'
            try:
                self.wait_budget()
                with open(image['_path'], 'rb') as handle:
                    response = self.session.post(release['upload_url'].split('{')[0],
                                                 params={'name': image['filename']}, data=handle,
                                                 headers={'Content-Type': 'application/octet-stream'},
                                                 timeout=(8, 60))
                if response.ok:
                    asset = response.json()
                    self.verify(asset, image)
                    assets[image['filename']] = asset
                    return 'uploaded'
                if self.rate_limited(response):
                    self.wait_budget()
                    self.cached.pop(release['id'], None)
                    return self.upload(release, image)
                if response.status_code not in (422, 429, 500, 502, 503, 504):
                    self.checked(response)
            except requests.RequestException:
                pass
            self.cached.pop(release['id'], None)
            time.sleep(2 ** attempt)
        raise RuntimeError('Upload failed; rerun to resume without overwriting')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--authorization', required=True)
    parser.add_argument('--start', type=int, default=1)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--remove-stalled-uploads', action='store_true')
    parser.add_argument('--confirm')
    parser.add_argument('--verify-downloads', action='store_true', help='Also download when server digest matches')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    auth = read(args.authorization)
    if not auth.get('redistributable'):
        raise SystemExit('Explicit authorization record required')
    inventory = read('resources/upstream-inventory.json')
    if args.dry_run:
        print({'albums': inventory['albumCount'], 'sourceImages': inventory['fileCount'],
               'sourceBytes': sum(a['bytes'] for a in inventory['albums']), 'dryRun': True})
        return
    if args.remove_stalled_uploads and args.confirm != 'menggou1/chunmomo-gallery':
        raise SystemExit('Stalled-upload cleanup requires confirmation of the exact repository')
    rate_path = Path('.gallery/checkpoints/rate.json')
    client = BatchGitHub(args.remove_stalled_uploads, args.verify_downloads, rate_path)
    if rate_path.exists():
        client.next_request_at = float(read(rate_path)['resumeEpoch'])
    checkpoint_path = Path('resources/import-checkpoint.json')
    if checkpoint_path.exists():
        resume = read(checkpoint_path).get('resumeNotBeforeUTC')
        if resume:
            client.next_request_at = max(client.next_request_at,
                datetime.fromisoformat(resume.replace('Z', '+00:00')).timestamp())
    results = {}
    catalog_lock = threading.Lock()
    validate_tree('public/data')
    completed = {a['id']: a for a in read('public/data/albums.json')['albums']}

    def import_album(album):
        if int(album['id']) < args.start:
            return
        if album['id'] in completed and completed[album['id']]['imageCount'] == album['imageCount']:
            print({'id': album['id'], 'status': 'already indexed after full verification'}, flush=True)
            return
        if album['unreferencedFiles']:
            raise ValueError(f"Album {album['id']} contains files with unconfirmed source order")
        folder = Path('.gallery/import') / f"{album['id']} {album['name']}"
        folder.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda pair: download(pair[1], folder / f'{pair[0]:03d}.webp'),
                          enumerate(album['images'], 1)))
        provenance = {"redistributable": True,
                      "source": f"https://github.com/{inventory['repository']}/tree/{inventory['commit']}/{quote(album['directory'])}",
                      "license": auth['license'], "author": auth['author'], "evidence": auth['evidence']}
        write(folder / 'album.json', provenance)
        scanned, duplicates = scan(folder, 'resources/registry', keep_duplicates=True)
        scanned['images'].sort(key=lambda image: int(Path(image['_path']).stem))
        for order, image in enumerate(scanned['images'], 1):
            image['order'] = order
        release = client.release(scanned['releaseTag'], f"{scanned['id']} {scanned['name']}", 'dev',
                                 '来源上游仓库：' + provenance['source'] + '\n授权见 README：' + provenance['evidence'])
        client.assets(release)
        uploaded = 0
        # A worker only handles a unique immutable attachment. No shared file handles.
        with ThreadPoolExecutor(max_workers=3) as pool:
            for status in pool.map(lambda image: client.upload(release, image), scanned['images']):
                uploaded += status == 'uploaded'
        result = {'id': scanned['id'], 'images': scanned['imageCount'], 'bytes': scanned['totalBytes'],
                  'uploaded': uploaded, 'duplicates': duplicates, 'verified': True}
        with catalog_lock:
            publish('public/data', client.repository, [scanned])
            results[scanned['id']] = result
            write('.gallery/import-progress.json', results)
        print(result, flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(import_album, inventory['albums']))


if __name__ == '__main__':
    main()
