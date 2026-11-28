"""Compare every indexed attachment against live Release metadata and server SHA-256."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gallery.contracts import read, validate_tree, write
from gallery.github import GitHub


def main():
    totals = validate_tree('public/data')
    catalog = read('public/data/albums.json')
    client = GitHub(catalog['repository'])

    def check(summary):
        album = read(Path('public/data/albums') / f"{summary['id']}.json")
        release = client.release(album['releaseTag'])
        if release['name'] != f"{album['id']} {album['name']}":
            raise ValueError('Release title mismatch')
        assets = client.assets(release)
        if set(assets) != {i['filename'] for i in album['images']}:
            raise ValueError(f"Release/index attachment set mismatch: {album['id']}")
        for image in album['images']:
            asset = assets[image['filename']]
            if asset['state'] != 'uploaded' or asset['size'] != image['bytes']:
                raise ValueError('Attachment state/size mismatch')
            if asset.get('digest'):
                if asset['digest'] != 'sha256:' + image['sha256']:
                    raise ValueError('Remote digest mismatch')
            else:
                client.verify(asset, image)
        return {'id': album['id'], 'releaseId': release['id'], 'images': len(assets), 'verified': True}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, catalog['albums']))
    report = {'repository': catalog['repository'], 'totals': totals, 'albums': results,
              'method': 'Exact attachment names, count, uploaded state, bytes and server SHA-256; '
                        'uploads verified against server SHA-256 before index publication; '
                        'downloads hashed when digest absent or explicitly requested.'}
    write('docs/acceptance/real-resource-verification.json', report)
    print(totals)


if __name__ == '__main__':
    main()
