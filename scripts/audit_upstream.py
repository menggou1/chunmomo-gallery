"""Read-only audit: preserve actual directory names and Markdown image traversal order."""
import posixpath
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from gallery.contracts import read, write
from gallery.github import GitHub

SHA = "a0b06351b2d871ec0e50cfcac251af224487b8f1"
BASE = f"https://raw.githubusercontent.com/yanxiangrong/chunmomo/{SHA}/"


def session():
    client = requests.Session()
    client.mount("https://", HTTPAdapter(max_retries=Retry(total=4, backoff_factor=1,
                                                         status_forcelist=[429, 500, 502, 503, 504])))
    return client


def main():
    cache_path = Path('.gallery/upstream-tree.json')
    if cache_path.exists():
        response = read(cache_path)
    else:
        client = GitHub('menggou1/chunmomo-gallery')
        response = client.checked(client.request('GET',
            f'https://api.github.com/repos/yanxiangrong/chunmomo/git/trees/{SHA}', params={'recursive': '1'}))
        write(cache_path, response)
    if response.get('truncated'):
        raise ValueError('Incomplete upstream tree; refusing to infer missing resources')
    tree = response['tree']
    blobs = {e["path"]: e for e in tree if e["type"] == "blob"}
    cache = Path(".gallery/upstream-markdown")
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(item):
        path, entry = item
        target = cache / (entry["sha"] + ".txt")
        if not target.exists():
            response = session().get(BASE + quote(path), timeout=(8, 40))
            response.raise_for_status()
            target.write_bytes(response.content)
        return path, target.read_text(encoding="utf-8-sig")

    with ThreadPoolExecutor(max_workers=8) as pool:
        markdown = dict(pool.map(fetch, [(p, e) for p, e in blobs.items() if p.endswith('.md')]))

    def walk(path, chain=()):
        if path in chain:
            raise ValueError("Cyclic Markdown link")
        result = []
        for target in re.findall(r'\]\(<([^>]+)>\)', markdown[path]):
            full = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(target)))
            if full.lower().endswith('.webp'):
                if full not in blobs:
                    raise ValueError(f"Missing linked image: {full}")
                result.append(full)
            elif full in markdown:
                result.extend(walk(full, (*chain, path)))
            elif full + '.md' in markdown:
                result.extend(walk(full + '.md', (*chain, path)))
        return result

    albums = []
    for directory in [e["path"] for e in tree if e["type"] == "tree" and e["path"].count('/') == 1]:
        name = directory.rsplit('/', 1)[-1]
        ident = re.search(r'NO\.(\d+)', name)[1]
        order = walk(directory + '.md')
        actual = {p for p in blobs if p.startswith(directory + '/') and p.lower().endswith('.webp')}
        missing = sorted(actual - set(order))
        albums.append({"id": ident, "name": name, "directory": directory,
                       "sourceIndex": directory + '.md', "imageCount": len(order),
                       "bytes": sum(blobs[p]["size"] for p in order),
                       "images": [{"sourcePath": p, "gitBlobSha": blobs[p]["sha"], "bytes": blobs[p]["size"]}
                                  for p in order], "unreferencedFiles": missing})
    report = {"repository": "yanxiangrong/chunmomo", "commit": SHA, "upstreamLicense": None,
              "authorizationFilesFound": [], "albumCount": len(albums),
              "fileCount": sum(a["imageCount"] for a in albums), "albums": albums}
    write("resources/upstream-inventory.json", report)
    print({"albums": len(albums), "orderedImages": report["fileCount"],
           "unreferencedImages": sum(len(a["unreferencedFiles"]) for a in albums)})


if __name__ == "__main__":
    main()
