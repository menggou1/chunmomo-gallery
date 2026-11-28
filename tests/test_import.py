import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PIL import Image

from gallery.contracts import read, write
from gallery.indexer import publish
from gallery.scanner import scan
from scripts.import_upstream import BatchGitHub


class ImportTests(unittest.TestCase):
    def client(self, **kwargs):
        with patch('gallery.github.credentials', return_value='test-only'):
            return BatchGitHub(**kwargs)

    def test_source_duplicates_keep_positions_without_renaming_existing_assets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / '043 original name'
            directory.mkdir()
            Image.new('RGB', (40, 60), 'blue').save(directory / '001.webp')
            (directory / '002.webp').write_bytes((directory / '001.webp').read_bytes())
            Image.new('RGB', (50, 30), 'red').save(directory / '003.webp')
            write(directory / 'album.json', {'redistributable': True, 'source': 'upstream',
                  'license': 'README', 'author': 'not credited', 'evidence': 'README'})
            old, _ = scan(directory, root / 'registry')
            before = {Path(i['_path']).name: i['filename'] for i in old['images']}
            album, duplicates = scan(directory, root / 'registry', keep_duplicates=True)
            album['images'].sort(key=lambda i: Path(i['_path']).name)
            for position, image in enumerate(album['images'], 1):
                image['order'] = position
            for image in album['images']:
                if Path(image['_path']).name in before:
                    self.assertEqual(image['filename'], before[Path(image['_path']).name])
            self.assertEqual(len(duplicates), 1)
            self.assertEqual([i['filename'] for i in album['images']], ['001.webp', '003.webp', '002.webp'])
            publish(root / 'data', 'test/repo', [album])
            self.assertEqual(read(root / 'data/albums/043.json')['imageCount'], 3)

    def test_server_digest_rejects_different_bytes(self):
        client = self.client()
        image = {'bytes': 100, 'sha256': 'a' * 64}
        asset = {'size': 100, 'state': 'uploaded', 'digest': 'sha256:' + 'a' * 64}
        client.verify(asset, image)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            client.verify({**asset, 'digest': 'sha256:' + 'b' * 64}, image)

    def test_rate_limit_records_server_reset_before_retry(self):
        client = self.client()
        response = requests.Response()
        response.status_code = 403
        response.headers.update({'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset': '200'})
        with patch('scripts.import_upstream.time.time', return_value=100):
            self.assertTrue(client.rate_limited(response))
            self.assertEqual(client.next_request_at, 202)

    def test_starter_cleanup_requires_explicit_flag(self):
        client = self.client()
        with patch.object(client, 'assets', return_value={'001.webp': {'id': 1, 'state': 'starter'}}), \
             patch.object(client, 'request') as request:
            with self.assertRaisesRegex(ValueError, 'remove-stalled'):
                client.upload({'id': 1}, {'filename': '001.webp'})
            request.assert_not_called()

    def test_retry_after_is_respected_before_another_request(self):
        client = self.client()
        limited, good = requests.Response(), requests.Response()
        limited.status_code, good.status_code = 429, 200
        limited.headers['Retry-After'] = '60'
        clock = [100.0]
        request_times = []

        def wait():
            clock[0] = max(clock[0], client.next_request_at)

        def request(*args, **kwargs):
            request_times.append(clock[0])
            return limited if len(request_times) == 1 else good

        with patch('scripts.import_upstream.time.time', side_effect=lambda: clock[0]), \
             patch.object(client, 'wait_budget', side_effect=wait), \
             patch.object(client.session, 'request', side_effect=request):
            self.assertIs(client.request('GET', 'https://api.github.com/test'), good)
        self.assertEqual(request_times, [100.0, 160.0])


if __name__ == '__main__':
    unittest.main()
