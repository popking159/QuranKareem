import os
import re

from .config import FONT_DIR, IMG_DIR

try:
    from enigma import getDesktop  # type: ignore
    screenWidth = getDesktop(0).size().width() if getDesktop is not None else 1280
except Exception:
    screenWidth = 1280

try:
    from enigma import addFont  # type: ignore
except Exception:
    addFont = None

try:
    from enigma import getFontFaces  # type: ignore
except Exception:
    getFontFaces = None

PLUGIN_FONTS = (
    ("Almarai", "almarai.ttf"),
)


def register_fonts():
    """Register all bundled QuranKareem fonts into Enigma2 without replacing system fonts."""
    if addFont is None:
        return

    try:
        loaded = set(getFontFaces()) if getFontFaces is not None else set()
    except Exception:
        loaded = set()

    fonts_to_register = list(PLUGIN_FONTS)
    known_files = {filename.lower() for _, filename in PLUGIN_FONTS}
    if os.path.isdir(FONT_DIR):
        try:
            for fname in sorted(os.listdir(FONT_DIR)):
                if fname.lower().endswith((".ttf", ".otf")) and fname.lower() not in known_files:
                    alias = os.path.splitext(fname)[0]
                    fonts_to_register.append((alias, fname))
        except Exception:
            pass

    for font_name, filename in fonts_to_register:
        if font_name in loaded:
            continue
        font_path = os.path.join(FONT_DIR, filename)
        if not os.path.isfile(font_path):
            continue
        try:
            addFont(font_path, font_name, 100, 0)
        except TypeError:
            try:
                addFont(font_path, font_name, 100, False, 0)
            except Exception:
                pass
        except Exception:
            pass


def get_selected_font():
    """Ensure bundled fonts are registered and return a valid registered font name."""
    register_fonts()
    selected_font = "Almarai"

    if getFontFaces is not None:
        try:
            loaded = set(getFontFaces())
            if loaded:
                if selected_font in loaded:
                    return selected_font
                if "Regular" in loaded:
                    return "Regular"
        except Exception:
            pass
    return selected_font


register_fonts()

if screenWidth >= 2560:
    SKIN_SCALE = 2.0
    RES_SUFFIX = "_wqhd"
else:
    SKIN_SCALE = 1.5
    RES_SUFFIX = "_fhd"

PLUGIN_LOGO = os.path.join(IMG_DIR, "qurankareem%s_logo.png" % RES_SUFFIX)
CARD_BG_PATH = "/usr/lib/enigma2/python/Plugins/Extensions/QuranKareem/img/card_bg%s.png" % RES_SUFFIX


def scale_int(val):
    return int(round(float(val) * SKIN_SCALE))


def scale_skin(skin_xml):
    if not skin_xml:
        return skin_xml

    res = skin_xml.replace("{LOGO_PATH}", PLUGIN_LOGO)
    res = res.replace("{CARD_BG_PATH}", CARD_BG_PATH)

    selected_font = get_selected_font()
    res = res.replace("Almarai", selected_font)

    if SKIN_SCALE == 1.0:
        return res

    def scale_coords(match):
        attr = match.group(1)
        coords = match.group(2).split(',')
        scaled = [
            str(int(round(float(x.strip()) * SKIN_SCALE)))
            if (x.strip().isdigit() or x.strip().lstrip('-').isdigit())
            else x.strip()
            for x in coords
        ]
        return '%s="%s"' % (attr, ",".join(scaled))

    def scale_font(match):
        return '%s="%s;%d"' % (match.group(1), match.group(2), int(round(float(match.group(3)) * SKIN_SCALE)))

    res = re.sub(r'(size|position)="([^"]+)"', scale_coords, res)
    res = re.sub(r'(font|valueFont)="([^;]+);([0-9]+)"', scale_font, res)
    res = re.sub(r'(itemHeight)="([0-9]+)"', lambda m: '%s="%d"' %
                 (m.group(1), scale_int(m.group(2))), res)
    res = re.sub(r'(cornerRadius)="([0-9]+)"', lambda m: '%s="%d"' %
                 (m.group(1), scale_int(m.group(2))), res)
    return res


SKIN_PLAYER = """
<screen name="QuranPlayerScreen" position="0,0" size="1280,720" flags="wfNoBorder" backgroundColor="#00050b14">
    <widget name="static_art" position="120,120" size="300,300" zPosition="5" alphatest="blend" />

    <widget name="title_label" position="480,140" size="720,60" font="Almarai;45" halign="left" valign="center" transparent="1" foregroundColor="#ffffff" zPosition="5" />
    <widget name="artist_label" position="480,210" size="720,40" font="Almarai;30" halign="left" valign="center" transparent="1" foregroundColor="#aaaaaa" zPosition="5" />

    <widget name="status" position="480,270" size="500,30" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#00ffcc" zPosition="5" />
    <widget name="repeat_label" position="1000,270" size="200,30" font="Almarai;24" halign="right" valign="center" transparent="1" foregroundColor="#f9a825" zPosition="5" />
    <widget name="hint_label" position="480,310" size="720,24" font="Almarai;20" halign="left" valign="center" transparent="1" foregroundColor="#888888" zPosition="5" />

    <widget name="progress" position="120,450" size="1080,14" zPosition="6" backgroundColor="#00000000" foregroundColor="#001c90ff" />
    <eLabel name="" position="120,449" size="1080,16" backgroundColor="#00a5a5a5" zPosition="5" />

    <widget name="position_label" position="120,480" size="200,30" font="Almarai;26" halign="left" valign="center" transparent="1" zPosition="5" />
    <widget name="duration_label" position="560,480" size="200,30" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <widget name="bitrate_label" position="1000,480" size="200,30" font="Almarai;26" halign="right" valign="center" transparent="1" zPosition="5" />

    <widget name="key_red" position="100,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="100,645" size="220,6" backgroundColor="#b71c1c" zPosition="5" />

    <widget name="key_green" position="370,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="370,645" size="220,6" backgroundColor="#1b5e20" zPosition="5" />

    <widget name="key_yellow" position="640,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="640,645" size="220,6" backgroundColor="#f9a825" zPosition="5" />

    <widget name="key_blue" position="910,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="910,645" size="220,6" backgroundColor="#0d47a1" zPosition="5" />
</screen>
"""

SKIN_BROWSER = """
<screen name="QuranBrowserBase" position="center,center" size="1100,630" title="QuranKareem Browser" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,15" size="500,40" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,60" size="500,32" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="title" position="540,15" size="540,40" font="Almarai;32" halign="right" valign="center" transparent="1" foregroundColor="#ffffff" />
    <widget name="status" position="540,60" size="540,32" font="Almarai;24" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="list" position="20,100" size="1060,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;30" valign="center" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <widget name="key_red" position="20,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="220,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="250,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="250,596" size="220,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="480,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="480,596" size="220,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="710,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="710,596" size="220,6" backgroundColor="#0d47a1" />
    <widget name="key_menu" position="940,560" size="140,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
</screen>
"""

SKIN_SONG_SELECTION = """
<screen name="SongSelectionScreen" position="center,center" size="1100,630" title="Select files to download" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,15" size="500,40" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,60" size="500,32" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="title" position="540,15" size="540,40" font="Almarai;32" halign="right" valign="center" transparent="1" foregroundColor="#ffffff" />
    <widget name="status" position="540,60" size="540,32" font="Almarai;24" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="songlist" position="20,100" size="1060,420" scrollbarMode="showNever" itemHeight="60" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <widget name="key_red" position="20,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="220,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="250,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="250,596" size="220,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="480,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="480,596" size="220,6" backgroundColor="#f9a825" />
</screen>
"""

SKIN_DOWNLOAD_MANAGER = """
<screen name="DownloadManagerScreen" position="center,center" size="800,330" title="Downloading...">
    <widget name="label" position="20,20" size="760,40" font="Almarai;26" halign="center" valign="center" />
    <widget name="current_song" position="20,70" size="760,30" font="Almarai;22" halign="center" valign="center" />
    <widget name="song_count" position="20,105" size="760,26" font="Almarai;22" halign="center" valign="center" />
    <widget name="bitrate_label" position="20,136" size="760,24" font="Almarai;22" halign="center" valign="center" />
    <widget name="progress" position="20,170" size="760,26" backgroundColor="#00000000" foregroundColor="#0000ff00" />
    <widget name="progress_text" position="20,203" size="760,26" font="Almarai;22" halign="center" valign="center" />
    <widget name="key_red" position="300,260" size="200,32" font="Almarai;24" halign="center" valign="center" />
</screen>
"""

SKIN_SETTINGS = """
<screen name="QuranSettingsScreen" position="center,center" size="1100,630" title="QuranKareem Settings" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,15" size="500,40" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,60" size="500,32" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="title" position="540,15" size="540,40" font="Almarai;32" halign="right" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="config" position="20,100" size="1060,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;26" valueFont="Almarai;24" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <widget name="key_red" position="20,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="220,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="250,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="250,596" size="220,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="480,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <widget name="key_yellow_bg" position="480,596" size="220,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="710,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="710,596" size="220,6" backgroundColor="#0d47a1" />
</screen>
"""

SKIN_UPDATER = """
<screen name="QuranUpdateScreen" position="center,center" size="1100,630" title="Update QuranKareem" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="title" position="20,15" size="1060,40" font="Almarai;32" halign="right" valign="center" transparent="1" foregroundColor="#ffffff" />
    <widget name="log" position="20,80" size="1060,440" font="Almarai;24" halign="left" valign="top" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="key_red" position="20,560" size="220,32" font="Almarai;24" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="220,6" backgroundColor="#b71c1c" />
</screen>
"""
