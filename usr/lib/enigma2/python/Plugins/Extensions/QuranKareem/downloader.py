import hashlib
import json
import os
import random
import ssl
import subprocess
import time
from urllib.request import Request, urlopen

from .config import (
    CACHE_DIR,
    CACHE_TTL_DEFAULT,
    SOCKET_TIMEOUT,
    USER_AGENTS_FILE,
    config,
)

_PAGE_CACHE = {}
_PARSE_CACHE = {"image_file": {}}


class UserAgentManager:
    _cached_uas = []
    _last_mtime = 0

    @classmethod
    def get_user_agent(cls):
        try:
            if os.path.exists(USER_AGENTS_FILE):
                mtime = os.path.getmtime(USER_AGENTS_FILE)
                if mtime != cls._last_mtime or not cls._cached_uas:
                    with open(USER_AGENTS_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list) and data:
                            cls._cached_uas = [str(x).strip()
                                               for x in data if str(x).strip()]
                            cls._last_mtime = mtime
        except Exception:
            pass

        if cls._cached_uas:
            return random.choice(cls._cached_uas)
        return "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


def ensure_cache_dir():
    if not os.path.isdir(CACHE_DIR):
        try:
            os.makedirs(CACHE_DIR)
        except Exception:
            pass


def fetch_url(url, force=False):
    now = int(time.time())
    try:
        ttl = int(config.plugins.qurankareem.cache_ttl.value)
    except Exception:
        ttl = CACHE_TTL_DEFAULT

    if not force:
        cached = _PAGE_CACHE.get(url)
        if cached and (now - cached[0] < ttl):
            return cached[1]

    ensure_cache_dir()
    cache_key = hashlib.md5(url.encode("utf-8")).hexdigest() + ".cache"
    cache_path = os.path.join(CACHE_DIR, cache_key)

    if not force and os.path.exists(cache_path):
        try:
            mtime = int(os.path.getmtime(cache_path))
            if now - mtime < ttl:
                with open(cache_path, "r", encoding="utf-8") as handle:
                    data = handle.read()
                _PAGE_CACHE[url] = (now, data)
                return data
        except Exception:
            pass

    req = Request(
        url, headers={"User-Agent": UserAgentManager.get_user_agent()})
    context = ssl.create_default_context()
    with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
        data = response.read()

    try:
        html = data.decode("utf-8", "ignore")
    except Exception:
        html = data.decode("latin-1", "ignore")

    _PAGE_CACHE[url] = (now, html)
    try:
        with open(cache_path, "w", encoding="utf-8") as handle:
            handle.write(html)
    except Exception:
        pass
    return html


def download_stream_to_file(stream_url, filepath, callback_progress=None, is_cancelled=lambda: False):
    req = Request(stream_url, headers={
                  "User-Agent": UserAgentManager.get_user_agent()})
    context = ssl.create_default_context()
    with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
        try:
            total_bytes = int(response.headers.get(
                "Content-Length", "0") or "0")
        except Exception:
            total_bytes = 0

        downloaded = 0
        with open(filepath, "wb") as f:
            while not is_cancelled():
                chunk = response.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if callback_progress:
                    callback_progress(downloaded, total_bytes)

    if is_cancelled() and os.path.exists(filepath):
        try:
            os.remove(filepath)
        except Exception:
            pass
        return False
    return True


def getAudioBitrate(url):
    for param in ['stream=bit_rate', 'format=bit_rate']:
        try:
            cmd = [
                'ffprobe', '-v', 'error', '-select_streams', 'a:0',
                '-show_entries', param, '-of', 'default=noprint_wrappers=1:nokey=1', url
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=5)
            if res.returncode == 0:
                val = res.stdout.decode('utf-8').strip()
                if val and val != 'N/A':
                    return int(val) // 1000
        except Exception:
            pass
    return None


def clear_cache():
    _PAGE_CACHE.clear()
    for bucket in _PARSE_CACHE.values():
        bucket.clear()
    if os.path.isdir(CACHE_DIR):
        for name in os.listdir(CACHE_DIR):
            try:
                os.remove(os.path.join(CACHE_DIR, name))
            except Exception:
                pass
