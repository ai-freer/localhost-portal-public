"""Find a site's own favicon and cache the browser-rasterized PNG."""

import base64
from html.parser import HTMLParser
from http.client import HTTPException
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request


MAX_ICON = 192 * 1024
MAX_PAGE = 256 * 1024
IMAGE_TYPES = {
    '.png': 'image/png', '.jpg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp',
    '.avif': 'image/avif', '.ico': 'image/x-icon', '.svg': 'image/svg+xml',
}
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def website(url):
    site = urlsplit(url)
    if site.scheme not in ('http', 'https') or not site.hostname or site.username is not None:
        raise ValueError('favicon source must be an HTTP(S) page without credentials')
    return site.scheme, site.hostname, site.port or (443 if site.scheme == 'https' else 80)


class SameWebsiteRedirect(HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        source, target = website(req.full_url), website(newurl)
        upgraded = (source[0], source[2]) == ('http', 80) and (target[0], target[2]) == ('https', 443)
        same_host = source[1].removeprefix('www.') == target[1].removeprefix('www.')
        if source != target and not (same_host and (upgraded or source[0] == target[0] and source[2] == target[2])):
            raise ValueError('favicon redirect is outside this website')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class IconLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.icons = []
        self.touch_icons = []

    def handle_starttag(self, tag, attrs):
        if tag != 'link':
            return
        link = dict(attrs)
        rel = (link.get('rel') or '').lower().split()
        href = link.get('href')
        if href and 'icon' in rel:
            self.icons.append(href)
        elif href and 'apple-touch-icon' in rel:
            self.touch_icons.append(href)


def icon_type(data):
    if data.startswith(PNG_SIGNATURE):
        return IMAGE_TYPES['.png']
    if data.startswith(b'\x00\x00\x01\x00') and len(data) >= 22:
        return IMAGE_TYPES['.ico']
    if data.startswith((b'GIF87a', b'GIF89a')):
        return IMAGE_TYPES['.gif']
    if data.startswith(b'\xff\xd8\xff'):
        return IMAGE_TYPES['.jpg']
    if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
        return IMAGE_TYPES['.webp']
    if data[4:12] in (b'ftypavif', b'ftypavis'):
        return IMAGE_TYPES['.avif']
    if re.match(rb'\s*(?:<\?xml[^?]*\?>\s*)?(?:<!--.*?-->\s*)*<svg[\s>]', data[:4096], re.DOTALL | re.I):
        return IMAGE_TYPES['.svg']
    return None


def find_favicon(url):
    """Return an image data URL for the browser to decode, or fall back quietly."""
    opener = build_opener(ProxyHandler({}), SameWebsiteRedirect())
    deadline = time.monotonic() + 5
    headers = {'User-Agent': 'Personal Portal', 'Accept': 'text/html,image/*'}
    try:
        website(url)
    except ValueError:
        return None
    page_url = urldefrag(url)[0]
    icons = IconLinks()
    try:
        with opener.open(Request(page_url, headers=headers), timeout=1.5) as response:
            page_url = response.geturl()
            if response.headers.get_content_type() in ('text/html', 'application/xhtml+xml'):
                page = response.read(MAX_PAGE)
                icons.feed(page.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'))
    except (OSError, HTTPException, ValueError, LookupError):
        pass

    site = website(page_url)
    # Try a handful of site-declared icons, then the standard icon path.
    candidates = [*icons.icons[:4], '/favicon.ico', *icons.touch_icons[:2]]
    for href in dict.fromkeys(candidates):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            target = urldefrag(urljoin(page_url, href))[0]
            if website(target) != site:
                continue
            with opener.open(Request(target, headers=headers), timeout=min(remaining, 1.5)) as response:
                payload = response.read(MAX_ICON + 1)
            mime = icon_type(payload)
            if mime and len(payload) <= MAX_ICON:
                return f'data:{mime};base64,' + base64.b64encode(payload).decode('ascii')
        except (OSError, HTTPException, ValueError):
            continue
    return None


def cache_png(root, entry_id, encoded):
    data = base64.b64decode(encoded, validate=True)
    if (not data.startswith(PNG_SIGNATURE) or data[12:16] != b'IHDR'
            or not 1 <= int.from_bytes(data[16:20], 'big') <= 64
            or not 1 <= int.from_bytes(data[20:24], 'big') <= 64
            or not re.fullmatch(r'[a-f0-9]{32}', entry_id)):
        raise ValueError('invalid favicon PNG')
    folder = Path(root)
    for directory in ('assets', 'favicons'):
        folder = folder / directory
        if folder.is_symlink():
            raise ValueError('favicon storage cannot be a symlink')
        folder.mkdir(exist_ok=True)
    path = folder / (entry_id + '.png')
    temporary = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    try:
        with temporary:
            temporary.write(data)
        os.replace(temporary.name, path)
    finally:
        if os.path.exists(temporary.name):
            os.unlink(temporary.name)
    return path
