"""Reconcile source positions, local metadata and every existing Release attachment."""
from pathlib import Path
import argparse
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from gallery.contracts import read, write, validate_tree
from gallery.github import GitHub
from gallery.scanner import scan
from scripts.import_upstream import download


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--require-complete', action='store_true')
    args = parser.parse_args()
    inventory = read('resources/upstream-inventory.json')
    authorization = read('resources/authorizations/upstream-2026-11-28.json')
    if not authorization.get('redistributable') or inventory['commit'] not in authorization.get('scope', ''):
        raise SystemExit('README authorization record does not cover this source snapshot')
    totals = validate_tree('public/data')
    indexed = {a['id'] for a in read('public/data/albums.json')['albums']}
    client = GitHub('menggou1/chunmomo-gallery')
    releases = {}
    page = 1
    while True:
        batch = client.checked(client.request('GET', client.base + '/releases', params={'per_page': 100, 'page': page}))
        releases.update({r['tag_name']: r for r in batch})
        if len(batch) < 100:
            break
        page += 1

    def check(source):
        ident = source['id']
        release = releases.get('album-' + ident)
        result = {'id': ident, 'expectedImages': source['imageCount'], 'expectedBytes': source['bytes'],
                  'indexed': ident in indexed, 'verifiedAttachments': 0, 'issues': [], 'stalledUploads': []}
        if not release:
            result['status'] = 'missing-release'
            return result
        if not release['prerelease'] or release['draft'] or release['name'] != ident + ' ' + source['name']:
            result['issues'].append('Release title/type mismatch')
        assets = client.assets(release)
        folder = Path('.gallery/import') / (ident + ' ' + source['name'])
        # download() reads cached bytes and verifies the pinned Git blob; no re-download if intact.
        for position, item in enumerate(source['images'], 1):
            path = folder / f'{position:03d}.webp'
            if not path.exists():
                result['issues'].append('Local source cache incomplete')
                result['status'] = 'partial'
                return result
            download(item, path)
        album, _ = scan(folder, 'resources/registry', persist=False, keep_duplicates=True)
        album['images'].sort(key=lambda i: int(Path(i['_path']).stem))
        for position, image in enumerate(album['images'], 1):
            image['order'] = position
        expected = {i['filename']: i for i in album['images']}
        result['missing'] = sorted(set(expected) - {n for n, a in assets.items() if a['state'] == 'uploaded'})
        result['extra'] = sorted(set(assets) - set(expected))
        for name in set(expected) & set(assets):
            actual, item = assets[name], expected[name]
            if actual['state'] == 'starter':
                result['stalledUploads'].append(name)
            elif actual['state'] != 'uploaded' or actual['size'] != item['bytes']:
                result['issues'].append('Attachment size/state mismatch: ' + name)
            elif actual.get('digest'):
                if actual['digest'] != 'sha256:' + item['sha256']:
                    result['issues'].append('Attachment SHA-256 mismatch: ' + name)
                else:
                    result['verifiedAttachments'] += 1
            else:
                client.verify(actual, item)
                result['verifiedAttachments'] += 1
        if ident in indexed:
            local = read(Path('public/data/albums') / (ident + '.json'))
            images = [{k: v for k, v in i.items() if not k.startswith('_')} for i in album['images']]
            if local['images'] != images or local['name'] != source['name'] or local['totalBytes'] != source['bytes']:
                result['issues'].append('Index differs from original source order/metadata')
            provenance = local['provenance']
            expected_source = f"https://github.com/{inventory['repository']}/tree/{inventory['commit']}/{quote(source['directory'])}"
            if provenance['source'] != expected_source or any(provenance[k] != authorization[k] for k in ('license', 'author', 'evidence')):
                result['issues'].append('Source or README authorization reference mismatch')
        result['status'] = 'complete' if not result['missing'] and not result['extra'] and not result['issues'] else 'partial'
        if not any(a['state'] == 'uploaded' for a in assets.values()):
            result['status'] = 'empty-release'
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, inventory['albums']))
    report = {'sourceCommit': inventory['commit'], 'sourceAlbums': inventory['albumCount'],
              'sourceImages': inventory['fileCount'], 'sourceBytes': sum(a['bytes'] for a in inventory['albums']),
              'originalNumberGaps': sorted(set(range(1, 236)) - {int(a['id']) for a in inventory['albums']}),
              'completeAlbums': sum(a['status'] == 'complete' for a in results),
              'verifiedAttachments': sum(a['verifiedAttachments'] for a in results), 'albums': results}
    expected_ids = {a['id'] for a in inventory['albums']}
    expected_tags = {'album-' + ident for ident in expected_ids}
    report['unexpectedResourceReleases'] = sorted(tag for tag in releases
        if tag.startswith('album-') and tag not in expected_tags
        and not (tag[6:].isdigit() and int(tag[6:]) >= 900000))
    report['indexTotals'] = totals
    report['authorizationEvidence'] = authorization['evidence']
    report['complete'] = (report['completeAlbums'] == inventory['albumCount']
                          and not report['unexpectedResourceReleases']
                          and indexed == expected_ids
                          and totals['images'] == inventory['fileCount']
                          and totals['bytes'] == report['sourceBytes'])
    write('docs/acceptance/import-reconciliation.json', report)
    print({k: v for k, v in report.items() if k != 'albums'})
    if args.require_complete and not report['complete']:
        raise SystemExit('Import remains incomplete; see reconciliation report')


if __name__ == '__main__':
    main()
