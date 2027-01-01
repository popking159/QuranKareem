import os
import re
import zlib
from urllib.parse import quote

from enigma import eServiceReference  # type: ignore

from .config import BOUQUETS_TV_FILE, ENIGMA2_DIR, clean_text
from .plugin import PLUGIN_NAME

try:
    from enigma import eDVBDB  # type: ignore
except Exception:
    eDVBDB = None


def safe_bouquet_key(text):
    text = clean_text(text).lower()
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^0-9A-Za-z_\-\u0600-\u06FF]+", "_", text)
    return re.sub(r"_+", "_", text).strip("._") or "qurankareem"


def build_stream_reference(title, stream_url):
    ref = eServiceReference(5002, 0, stream_url)
    ref.setName(title or PLUGIN_NAME)
    return ref


def add_service_to_singer_bouquet(singer_name, title, stream_url):
    if not stream_url:
        return False, "No stream URL found."

    bouquet_file = "userbouquet.%s.tv" % safe_bouquet_key(singer_name)
    bouquet_name = clean_text(singer_name or PLUGIN_NAME)
    bouquet_path = os.path.join(ENIGMA2_DIR, bouquet_file)

    try:
        if not os.path.exists(bouquet_path):
            with open(bouquet_path, "w", encoding="utf-8") as h:
                h.write("#NAME %s\n" % bouquet_name)

        ref_line = '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % bouquet_file
        if not os.path.exists(BOUQUETS_TV_FILE):
            with open(BOUQUETS_TV_FILE, "w", encoding="utf-8") as h:
                h.write("#NAME User - bouquets (TV)\n" + ref_line + "\n")
        else:
            with open(BOUQUETS_TV_FILE, "r", encoding="utf-8") as h:
                content = h.read()
            if ref_line not in content:
                content = content.rstrip("\n") + "\n" + ref_line + "\n"
                with open(BOUQUETS_TV_FILE, "w", encoding="utf-8") as h:
                    h.write(content)

        title_str = clean_text(title or PLUGIN_NAME)
        encoded_url = quote(stream_url, safe="")
        crc = zlib.crc32(
            (title_str + "|" + stream_url).encode("utf-8")) & 0xFFFFFFFF
        sid = (crc & 0xFFFF) or 1
        tsid = ((crc >> 16) & 0xFFFF) or 1
        onid = ((crc >> 8) & 0xFFFF) or 1
        service_line = "#SERVICE 5002:0:1:%X:%X:%X:%X:0:0:0:%s:%s" % (
            sid, tsid, onid, 0, encoded_url, title_str)
        desc_line = "#DESCRIPTION %s" % title_str

        existing = ""
        if os.path.exists(bouquet_path):
            with open(bouquet_path, "r", encoding="utf-8") as h:
                existing = h.read()

        if stream_url in existing or desc_line in existing:
            return True, "Already exists in bouquet %s." % bouquet_name

        with open(bouquet_path, "a", encoding="utf-8") as h:
            if existing and not existing.endswith("\n"):
                h.write("\n")
            h.write(service_line + "\n" + desc_line + "\n")

        if eDVBDB is not None:
            try:
                eDVBDB.getInstance().reloadBouquets()
            except Exception:
                pass

        return True, "Added to bouquet %s." % bouquet_name
    except Exception as err:
        return False, "Failed to update bouquet: %s" % err
