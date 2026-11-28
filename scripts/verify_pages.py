"""Compare every deployed build file; retain all bounded network retry attempts."""
import argparse
import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests

from gallery.contracts import write


def safe_url(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, '', ''))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='https://menggou1.github.io/chunmomo-gallery/')
    parser.add_argument('--build', default='dist')
    parser.add_argument('--report', required=True)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args()
    root = Path(args.build)
    paths = sorted(p for p in root.rglob('*') if p.is_file())
    if not paths:
        raise SystemExit('Build directory is empty')
    report = {'commit': args.commit, 'url': args.url, 'startedAt': datetime.now(timezone.utc).isoformat(),
              'expectedFiles': len(paths), 'maxAttemptsPerFile': 3, 'connectTimeoutSeconds': 15,
              'readTimeoutSeconds': 90, 'files': [], 'allVerified': False}
    lock, local = threading.Lock(), threading.local()

    def check(path):
        if not hasattr(local, 'session'):
            local.session = requests.Session()
        rel = path.relative_to(root).as_posix()
        expected = path.read_bytes()
        item = {'path': rel, 'expectedBytes': len(expected),
                'expectedSHA256': hashlib.sha256(expected).hexdigest(), 'attempts': [], 'verified': False}
        for attempt in range(1, 4):
            event = {'attempt': attempt, 'at': datetime.now(timezone.utc).isoformat()}
            started = time.monotonic()
            retryable = False
            delay = attempt
            try:
                with local.session.get(urljoin(args.url, rel), timeout=(15, 90)) as response:
                    event.update(status=response.status_code, url=safe_url(response.url),
                                 redirects=[{'status': r.status_code, 'url': safe_url(r.url)}
                                            for r in response.history])
                    if response.status_code == 200:
                        event['bytes'] = len(response.content)
                        event['sha256'] = hashlib.sha256(response.content).hexdigest()
                        item['verified'] = response.content == expected
                        if not item['verified']:
                            event['error'] = 'Deployed bytes differ from tested build'
                    else:
                        event['error'] = f'HTTP {response.status_code}'
                        retryable = response.status_code in (408, 429, 500, 502, 503, 504)
                        retry_after = response.headers.get('Retry-After')
                        if retry_after:
                            event['retryAfter'] = retry_after
                            try:
                                delay = max(delay, float(retry_after))
                            except ValueError:
                                delay = max(delay, (parsedate_to_datetime(retry_after)
                                                   - datetime.now(timezone.utc)).total_seconds())
                            if delay > 60:
                                event['retryDeferred'] = 'Server wait exceeds bounded retry window'
                                retryable = False
            except requests.RequestException as error:
                event['error'] = type(error).__name__
                retryable = True
            event['elapsedSeconds'] = round(time.monotonic() - started, 3)
            item['attempts'].append(event)
            if item['verified'] or not retryable:
                break
            if attempt < 3:
                time.sleep(delay)
        with lock:
            report['files'].append(item)
            write(args.report, report)
        return item

    # Recheck the previous blocker independently before continuing the full file set.
    previous_blocker = root / 'data/albums/063.json'
    if previous_blocker in paths:
        first = check(previous_blocker)
        print({'path': first['path'], 'verified': first['verified'], 'attempts': first['attempts']}, flush=True)
        paths.remove(previous_blocker)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(check, paths))
    report['files'].sort(key=lambda item: item['path'])
    report['allVerified'] = (len(report['files']) == report['expectedFiles']
                             and all(item['verified'] for item in report['files']))
    report['finishedAt'] = datetime.now(timezone.utc).isoformat()
    write(args.report, report)
    print({'allVerified': report['allVerified'], 'files': len(report['files']),
           'failedAttempts': sum('error' in a for f in report['files'] for a in f['attempts']),
           'failedFiles': [f['path'] for f in report['files'] if not f['verified']]})
    if not report['allVerified']:
        raise SystemExit('Live build comparison failed; all attempt records preserved')


if __name__ == '__main__':
    main()
