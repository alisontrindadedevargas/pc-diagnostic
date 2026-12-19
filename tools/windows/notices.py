"""Retrieve license texts for the review package. No executable downloads."""

import hashlib
import html
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

LICENSES = {
    "GPL-3.0-only": "8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903",
    "LGPL-3.0-only": "da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768",
}
EXTRA = {
    "OpenSSL-3.txt": (
        "https://raw.githubusercontent.com/openssl/openssl/openssl-3.0/LICENSE.txt",
        "7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a",
    ),
    "Mesa.txt": (
        "https://docs.mesa3d.org/license.html",
        "81bfe0ff8ea8e2c926747d1c4d5d0a54e3445e21e933425e3902e3603303efb1",
    ),
}


def verify(folder):
    # Fail closed if the upstream rolling documentation or local cache changes.
    texts = sorted(p for p in folder.glob("*.txt") if p.name not in EXTRA)
    digest = hashlib.sha256()
    for path in texts:
        digest.update(path.name.encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    expected = "f3f05f36148c54dfbe3efd158552d5d867331105a6ff9beef9a6facab3736b5b"
    if digest.hexdigest() != expected:
        raise ValueError("Review Qt notices before packaging")
    for name, (_, expected) in EXTRA.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(name)
        texts.append(folder / name)
    return texts


def get(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=20) as response:
                return response.read().decode("utf-8")
        except OSError:
            if attempt == 2:
                raise


def notice(url):
    page = get(url)
    texts = re.findall(r"<pre\b[^>]*>(.*?)</pre>", page, re.S)
    if not texts:
        texts = re.findall(r"<!-- $$$.*?-->(.*?)<!-- @@@", page, re.S)
    if not texts:
        raise ValueError(url)
    body = html.unescape(re.sub(r"<[^>]+>", "", "\n".join(texts)))
    return url + "\n\n" + body.strip() + "\n"


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (url, _) in EXTRA.items():
        target = folder / name
        if not target.exists():
            data = get(url)
            if name == "Mesa.txt":
                section = data[data.index("<section") : data.rindex("</section>")]
                data = html.unescape(re.sub("<[^>]+>", "", section))
            target.write_bytes(data.encode())
    for name, digest in LICENSES.items():
        path = folder / (name + ".txt")
        if not path.exists():
            url = "https://raw.githubusercontent.com/qt/qtbase/v6.12.1/LICENSES/"
            path.write_bytes(get(url + path.name).encode())
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    urls = []
    for prefix, index, pattern in [
        (
            "https://doc.qt.io/qt-6/",
            "licenses-used-in-qt.html",
            r"qt(?:core|gui|widgets|network|svg|imageformats)-attribution-[a-z0-9-]+\.html",
        ),
        (
            "https://doc.qt.io/qtpdf/",
            "qtpdf-licensing.html",
            r"qtpdf-3rdparty-[a-z0-9-]+\.html",
        ),
    ]:
        links = set(re.findall('href="(' + pattern + ')"', get(prefix + index)))
        if not links:
            raise ValueError(index)
        urls.extend(prefix + link for link in sorted(links))

    def collect(url):
        target = folder / (url.rsplit("/", 1)[1][:-5] + ".txt")
        if not target.exists():
            target.write_bytes(notice(url).encode())

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(collect, urls))
    verify(folder)
    print("Qt attribution pages", len(urls))


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
