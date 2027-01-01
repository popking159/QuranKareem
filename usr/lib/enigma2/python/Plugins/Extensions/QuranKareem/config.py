import json
import os
import re

from Components.config import ConfigSelection, ConfigSubsection, ConfigText, config

SOCKET_TIMEOUT = 20
BOUQUETS_TV_FILE = "/etc/enigma2/bouquets.tv"
ENIGMA2_DIR = "/etc/enigma2"
CACHE_DIR = "/tmp/qurankareem_cache"
CACHE_TTL_DEFAULT = 12 * 60 * 60

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(PLUGIN_DIR, "img")
FONT_DIR = os.path.join(PLUGIN_DIR, "font")
USER_AGENTS_FILE = os.path.join(PLUGIN_DIR, "user_agents.json")

if not hasattr(config.plugins, "qurankareem"):
    config.plugins.qurankareem = ConfigSubsection()

config.plugins.qurankareem.player = ConfigSelection(
    default="5002", choices=[("5002", "5002 (FFmpeg / ServiceApp)")]
)
config.plugins.qurankareem.cache_ttl = ConfigSelection(
    default="43200",
    choices=[("3600", "1 hour"), ("21600", "6 hours"),
             ("43200", "12 hours"), ("86400", "24 hours")]
)
config.plugins.qurankareem.storage_path = ConfigText(
    default="/tmp/QuranKareem", fixed_size=False)
config.plugins.qurankareem.fetch_links = ConfigSelection(
    default="off", choices=[("on", "ON"), ("off", "OFF")])


def detect_external_storage():
    current = config.plugins.qurankareem.storage_path.value
    if not current or current.startswith("/tmp") or not os.path.isdir(os.path.dirname(current)):
        detected_path = "/tmp/QuranKareem"
        for dev in ["hdd", "usb", "mmc"]:
            mount_point = "/media/%s" % dev
            if os.path.isdir(mount_point) and os.access(mount_point, os.W_OK):
                detected_path = os.path.join(mount_point, "QuranKareem")
                break
        if config.plugins.qurankareem.storage_path.value != detected_path:
            config.plugins.qurankareem.storage_path.value = detected_path
            try:
                config.plugins.qurankareem.storage_path.save()
            except Exception:
                pass


def ensure_storage_dirs():
    detect_external_storage()
    root = config.plugins.qurankareem.storage_path.value
    paths = [root, os.path.join(root, "reciters"),
             os.path.join(root, "cover_art")]
    for p in paths:
        try:
            if not os.path.isdir(p):
                os.makedirs(p)
        except Exception:
            pass
    return root


def clean_text(text):
    return " ".join((text or "").replace("\xa0", " ").split()).strip()


def sanitize_filename(txt):
    txt = re.sub(r'[\\/*?:"<>|\s]+', '_', txt)
    return re.sub(r'_+', '_', txt).strip('_').lower()


def get_favorites_file():
    return os.path.join(ensure_storage_dirs(), "favorites.json")


def load_favorites():
    filepath = get_favorites_file()
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"reciters": [], "moshafs": [], "surahs": []}


def save_favorites(favs):
    filepath = get_favorites_file()
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(favs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def toggle_favorite(item_type, item):
    favs = load_favorites()
    lst = favs.get(item_type, [])
    if item_type == "reciters":
        uid = item.get("id")
    elif item_type == "moshafs":
        uid = item.get("moshaf_data", {}).get("id")
    else:
        uid = item.get("url")

    existing = None
    for x in lst:
        if item_type == "reciters" and x.get("id") == uid or item_type == "moshafs" and x.get("moshaf_data", {}).get("id") == uid or item_type == "surahs" and x.get("url") == uid:
            existing = x

    if existing:
        lst.remove(existing)
        added = False
    else:
        lst.append(item)
        added = True

    favs[item_type] = lst
    save_favorites(favs)
    return added


def is_favorite(item_type, item):
    favs = load_favorites()
    if item_type == "reciters":
        uid = item.get("id")
        return any(x.get("id") == uid for x in favs.get(item_type, []))
    elif item_type == "moshafs":
        uid = item.get("moshaf_data", {}).get("id")
        return any(x.get("moshaf_data", {}).get("id") == uid for x in favs.get(item_type, []))
    else:
        uid = item.get("url")
        return any(x.get("url") == uid for x in favs.get(item_type, []))
