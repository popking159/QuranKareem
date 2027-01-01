import json
import math
import os
import ssl
import threading
from urllib.request import Request, urlopen

from Components.ActionMap import ActionMap
from Components.config import getConfigListEntry
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from Screens.Console import Console
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from .bouquets import add_service_to_singer_bouquet, build_stream_reference
from .config import (
    clean_text,
    config,
    detect_external_storage,
    ensure_storage_dirs,
    is_favorite,
    load_favorites,
    sanitize_filename,
    toggle_favorite,
)
from .downloader import clear_cache, download_stream_to_file, getAudioBitrate
from .plugin import PLUGIN_NAME, PLUGIN_VERSION
from .provider import SITE_PROVIDERS
from .skins import (
    RES_SUFFIX,
    SKIN_BROWSER,
    SKIN_DOWNLOAD_MANAGER,
    SKIN_PLAYER,
    SKIN_SETTINGS,
    SKIN_SONG_SELECTION,
    get_selected_font,
    scale_int,
    scale_skin,
)

# --- Pre-define optional imports to satisfy Linters ---
VirtualKeyBoard = None
try:
    from Screens.VirtualKeyBoard import VirtualKeyBoard
except Exception:
    pass

ChoiceBox = None
try:
    from Screens.ChoiceBox import ChoiceBox
except Exception:
    pass

MultiContentEntryText = None
MultiContentEntryPixmapAlphaTest = None
try:
    from Components.MultiContent import (
        MultiContentEntryPixmapAlphaTest,
        MultiContentEntryText,
    )
except Exception:
    pass

Pixmap = None
try:
    from Components.Pixmap import Pixmap
except Exception:
    pass

ProgressBar = None
try:
    from Components.ProgressBar import ProgressBar
except Exception:
    pass

iPlayableService = None
eTimer = None
gFont = None
loadJPG = None
loadPNG = None
eListboxPythonMultiContent = None
RT_HALIGN_LEFT = 0
RT_HALIGN_RIGHT = 2
RT_VALIGN_CENTER = 0
RT_WRAP = 0
RT_HALIGN_CENTER = 1
try:
    from enigma import (  # type: ignore
        RT_HALIGN_CENTER,
        RT_HALIGN_LEFT,
        RT_HALIGN_RIGHT,
        RT_VALIGN_CENTER,
        RT_WRAP,
        eListboxPythonMultiContent,
        eTimer,
        gFont,
        iPlayableService,
        loadJPG,
        loadPNG,
    )
except Exception:
    pass

ServiceEventTracker = None
try:
    from Components.ServiceEventTracker import ServiceEventTracker
except Exception:
    pass


def set_pixmap_from_file(pixmap_widget, path):
    if pixmap_widget is None or not path or not os.path.exists(path):
        return False
    try:
        pixmap_widget.instance.setScale(1)
        ptr = loadPNG(path) if path.lower().endswith(".png") else loadJPG(path)
        if ptr is not None:
            pixmap_widget.instance.setPixmap(ptr)
            pixmap_widget.show()
            return True
    except Exception:
        pass
    return False


def clear_pixmap(pixmap_widget):
    try:
        if pixmap_widget is not None:
            pixmap_widget.hide()
    except Exception:
        pass


class QuranUpdater:
    def __init__(self, session):
        self.session = session
        self.update_data = None
        self.check_finished = False

        threading.Thread(target=self._check_remote, daemon=True).start()

        self.timer = eTimer()
        try:
            self.timer.timeout.connect(self._poll_result)
        except AttributeError:
            self.timer.callback.append(self._poll_result)
        self.timer.start(1000, False)

    def _check_remote(self):
        try:
            url = "https://raw.githubusercontent.com/popking159/QuranKareem/main/update.json"
            req = Request(url, headers={"User-Agent": "Enigma2"})
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urlopen(req, timeout=5, context=ctx) as r:
                self.update_data = json.loads(r.read().decode('utf-8'))
        except Exception:
            pass
        self.check_finished = True

    def _poll_result(self):
        if not self.check_finished:
            return
        self.timer.stop()

        if self.update_data:
            remote_v = self.update_data.get("version", "0.0.0")
            if self._is_newer(PLUGIN_VERSION, remote_v):
                msg = "إصدار جديد متاح للقرآن الكريم (v%s)\n\nالتحديثات:\n%s\n\nهل تريد التحديث الآن؟" % (
                    remote_v, self.update_data.get(
                        "changelog", "تحديثات وإصلاحات جديدة.")
                )
                self.session.openWithCallback(
                    self._on_user_choice, MessageBox, msg, MessageBox.TYPE_YESNO)

    def _is_newer(self, local, remote):
        try:
            l_parts = [int(x) for x in local.split(".") if x.isdigit()]
            r_parts = [int(x) for x in remote.split(".") if x.isdigit()]
            return r_parts > l_parts
        except Exception:
            return False

    def _on_user_choice(self, answer):
        if answer and self.update_data.get("script_url"):
            cmd = "wget -qO - %s | /bin/sh" % self.update_data["script_url"]
            self.session.open(Console, title="Updating QuranKareem...", cmdlist=[
                              cmd], closeOnSuccess=False)


class QuranPlayerScreen(Screen):
    def __init__(self, session, provider, reciter, moshaf, queue, start_index=0):
        self.skin = scale_skin(SKIN_PLAYER)
        Screen.__init__(self, session)
        self.provider = provider
        self.reciter = reciter
        self.moshaf = moshaf
        self.queue = queue or []
        self.current_index = max(
            0, min(start_index, len(self.queue) - 1)) if self.queue else 0
        self.old_service = None
        self.user_stopped = False
        self.is_closed = False

        self.timer = None
        self.next_timer = None
        self.active_caching = None
        self._bitrate_value = None

        self.is_playing = False
        self.is_paused = False
        self.repeat_mode = 0

        self["title_label"] = Label("")
        self["artist_label"] = Label("")
        self["status"] = Label("Starting playback...")
        self["position_label"] = Label("Position: 00:00")
        self["duration_label"] = Label("Duration: --:--")
        self["bitrate_label"] = Label("Bitrate: -- kb/s")

        self["key_red"] = Label("ايقاف")
        self["key_green"] = Label("تشغيل|ايقاف")
        self["key_yellow"] = Label("التالى")
        self["key_blue"] = Label("اعادة")
        self["repeat_label"] = Label("Repeat: Off")
        self["hint_label"] = Label(
            "Keys: Left/Right=Prev/Next, OK=Pause, Menu=Queue")

        self["static_art"] = Pixmap() if Pixmap is not None else Label("")

        if ProgressBar is not None:
            self["progress"] = ProgressBar()
            self["progress"].setRange((0, 1000))
            self["progress"].setValue(0)
        else:
            self["progress"] = Label("")

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MediaPlayerActions",
                "DirectionActions", "SetupActions"],
            {
                "cancel": self.keyStop, "red": self.keyStop, "stop": self.keyStop,
                "green": self.keyPauseResume, "yellow": self.keyNext, "blue": self.keyRepeat,
                "right": self.keyNext, "left": self.keyPrev,
                "ok": self.keyPauseResume, "play": self.keyPlay, "pause": self.keyPause,
                "menu": self.keyQueue,
            }, -1
        )

        self.onFirstExecBegin.append(self.startPlayback)
        self.onClose.append(self._onClose)

        if ServiceEventTracker is not None and iPlayableService is not None:
            self.__event_tracker = ServiceEventTracker(
                screen=self,
                eventmap={
                    iPlayableService.evStart: self.evStart,
                    iPlayableService.evEOF: self.evEOF,
                    iPlayableService.evStopped: self.evStopped,
                },
            )

        if eTimer is not None:
            self.timer = eTimer()
            try:
                self.timer.timeout.connect(self.updateProgress)
            except Exception:
                self.timer.callback.append(self.updateProgress)

    def startPlayback(self):
        art_path = "/usr/lib/enigma2/python/Plugins/Extensions/QuranKareem/img/art%s.png" % RES_SUFFIX
        set_pixmap_from_file(self["static_art"], art_path)
        if not self.queue:
            self.session.open(MessageBox, "Queue is empty.",
                              MessageBox.TYPE_ERROR)
            self.close()
            return
        try:
            self.old_service = self.session.nav.getCurrentlyPlayingServiceReference()
        except Exception:
            self.old_service = None
        self.playCurrentSong()

    def _current_song(self):
        if 0 <= self.current_index < len(self.queue):
            return self.queue[self.current_index]
        return None

    def _fmt_time(self, ms_val):
        if ms_val is None or ms_val < 0:
            return "--:--"
        secs = int(ms_val / 90000) if ms_val > 10000 else int(ms_val)
        return "%02d:%02d" % (secs // 60, secs % 60)

    def playCurrentSong(self):
        song = self._current_song()
        if not song:
            self.session.open(MessageBox, "No selection.",
                              MessageBox.TYPE_ERROR)
            self.close()
            return
        try:
            self.is_playing = False
            self.is_paused = False

            stream_url = song.get("stream_url", song.get("url", ""))
            if not stream_url:
                return

            rec = song.get("reciter", self.reciter)
            mosh = song.get("moshaf_data", self.moshaf)

            self["title_label"].setText(song.get("name", "Surah"))
            self["artist_label"].setText(
                "%s / %s" % (rec.get("name", ""), mosh.get("name", "Moshaf")))
            self["status"].setText("Loading %d/%d" %
                                   (self.current_index + 1, len(self.queue)))
            self["position_label"].setText("Position: 00:00")
            self["duration_label"].setText("Duration: --:--")

            storage_root = ensure_storage_dirs()
            r_name = sanitize_filename(clean_text(rec.get("name", "unknown")))
            m_name = sanitize_filename(clean_text(mosh.get("name", "unknown")))
            s_name = sanitize_filename(clean_text(song.get("name", "unknown")))
            filename = "%s_%s_%s.mp3" % (r_name, m_name, s_name)
            if len(filename) > 200:
                base, ext = os.path.splitext(filename)
                filename = base[:196] + ext

            cache_filepath = os.path.join(storage_root, filename)
            play_url = stream_url

            if os.path.exists(cache_filepath) and os.path.getsize(cache_filepath) > 0:
                play_url = cache_filepath
                self["bitrate_label"].setText("Bitrate: Local")
                self._bitrate_value = None
            else:
                self["bitrate_label"].setText("Bitrate: probing...")
                self._bitrate_value = None
                threading.Thread(target=self._probeBitrateWorker, args=(
                    stream_url,), daemon=True).start()
                threading.Thread(target=self._cache_song_worker, args=(
                    stream_url, cache_filepath), daemon=True).start()

            if ProgressBar is not None:
                self["progress"].setValue(0)
            ref = build_stream_reference(song.get("name", "Surah"), play_url)
            self.session.nav.playService(ref)

            if self.timer is not None:
                try:
                    self.timer.start(1000)
                except Exception:
                    self.timer.start(1000, False)
        except Exception as err:
            self.session.open(MessageBox, "Playback failed:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def _cache_song_worker(self, stream_url, filepath):
        try:
            self.active_caching = stream_url
            part_path = filepath + ".part"
            success = download_stream_to_file(
                stream_url, part_path,
                is_cancelled=lambda: self.is_closed or self.active_caching != stream_url
            )
            if success and os.path.exists(part_path):
                os.rename(part_path, filepath)
        except Exception:
            pass

    def _probeBitrateWorker(self, stream_url):
        self._bitrate_value = getAudioBitrate(stream_url)

    def updateProgress(self):
        if self.is_closed:
            return
        service = self.session.nav.getCurrentService()
        if not service:
            return
        pos_text, len_text = "--:--", "--:--"
        pct = 0
        try:
            seek = service.seek()
            if seek:
                pos = seek.getPlayPosition()
                length = seek.getLength()
                pos_val = pos[1] if (pos and len(
                    pos) > 1 and pos[0] == 0) else -1
                len_val = length[1] if (length and len(
                    length) > 1 and length[0] == 0) else -1
                pos_text = self._fmt_time(pos_val)
                len_text = self._fmt_time(len_val)
                if pos_val >= 0 and len_val > 0:
                    pct = int((float(pos_val) / float(len_val)) * 1000.0)
        except Exception:
            pass
        if self._bitrate_value is not None:
            self["bitrate_label"].setText(
                "%d kb/s" % int(self._bitrate_value) if self._bitrate_value > 0 else "-- kb/s")
        self["position_label"].setText("Position: %s" % pos_text)
        self["duration_label"].setText("Duration: %s" % len_text)
        if ProgressBar is not None:
            try:
                self["progress"].setValue(max(0, min(1000, pct)))
            except Exception:
                pass

    def evStart(self):
        self.is_playing = True
        self.is_paused = False
        self["status"].setText("Playing %d/%d" %
                               (self.current_index + 1, len(self.queue)))

    def evEOF(self):
        self.is_playing = False
        self.is_paused = False
        try:
            self.session.nav.stopService()
        except Exception:
            pass

        if eTimer is not None:
            self.next_timer = eTimer()
            try:
                self.next_timer.timeout.connect(self._onNextTimer)
            except Exception:
                self.next_timer.callback.append(self._onNextTimer)
            self.next_timer.start(500, True)
        else:
            self._onNextTimer()

    def _onNextTimer(self):
        if self.is_closed:
            return
        if self.repeat_mode == 1:
            self.playCurrentSong()
        elif self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = 0
            self.playCurrentSong()
        else:
            self["status"].setText("انتهاء")

    def evStopped(self):
        self.is_playing = False
        self["status"].setText("Stopped")

    def keyRepeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        modes = ["Repeat: Off", "Repeat: Track", "Repeat: All"]
        self["repeat_label"].setText(modes[self.repeat_mode])

    def keyPauseResume(self):
        if not self.queue or self.is_closed:
            return
        if self["status"].getText() == "Finished":
            self.current_index = 0
            self.playCurrentSong()
            return
        service = self.session.nav.getCurrentService()
        if not service:
            return
        pauseable = service.pause()
        if not pauseable:
            return

        if self.is_paused:
            pauseable.unpause()
            self.is_paused = False
            self.is_playing = True
            self["status"].setText("Playing %d/%d" %
                                   (self.current_index + 1, len(self.queue)))
        else:
            pauseable.pause()
            self.is_paused = True
            self.is_playing = False
            self["status"].setText("Paused")

    def keyPlay(self):
        if self.is_paused:
            self.keyPauseResume()

    def keyPause(self):
        if not self.is_paused:
            self.keyPauseResume()

    def keyQueue(self):
        song = self._current_song()
        cur_name = song.get("name", "Surah") if song else "-"
        self["status"].setText("Queue %d/%d: %s" %
                               (self.current_index + 1, len(self.queue), cur_name))

    def keyNext(self):
        if self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = 0
            self.playCurrentSong()
        else:
            self["status"].setText("End of queue")

    def keyPrev(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = len(self.queue) - 1
            self.playCurrentSong()
        else:
            self["status"].setText("Start of queue")

    def _restoreOldService(self):
        if self.old_service is not None:
            try:
                self.session.nav.playService(self.old_service)
            except Exception:
                pass

    def keyStop(self):
        self.user_stopped = True
        self.is_playing = False
        self.is_closed = True
        self.active_caching = None
        for t in [self.timer, self.next_timer]:
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass
        try:
            self.session.nav.stopService()
        except Exception:
            pass
        self._restoreOldService()
        self.close()

    def _onClose(self):
        self.is_playing = False
        self.is_closed = True
        self.active_caching = None
        for t in [self.timer, self.next_timer]:
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass
        if not self.user_stopped:
            self._restoreOldService()


class QuranBrowserBase(Screen):
    def __init__(self, session, title, items=None, status=""):
        self.skin = scale_skin(SKIN_BROWSER)
        Screen.__init__(self, session)

        base_img_dir = "/usr/lib/enigma2/python/Plugins/Extensions/QuranKareem/img/"
        self.star_icon = loadPNG("%sstar%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.dots_icon = loadPNG("%sdots%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.play_icon = loadPNG("%splay_btn%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.letter_bg = loadPNG("%sletter_bg%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.folder_icon = loadPNG("%sfolder%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None

        if not hasattr(self, "item_type"):
            self.item_type = None

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label(title)
        self["status"] = Label(status)

        self["key_red"] = Label("للخلف")
        self["key_green"] = Label("فتح")
        self["key_yellow"] = Label("بحث")
        self["key_blue"] = Label("")
        self["key_menu"] = Label("")

        if eListboxPythonMultiContent is not None:
            self["list"] = MenuList(
                [], enableWrapAround=True, content=eListboxPythonMultiContent)
        else:
            self["list"] = MenuList([])

        try:
            if gFont is not None:
                self["list"].l.setFont(0, gFont(get_selected_font(), scale_int(30)))
                self["list"].l.setItemHeight(scale_int(60))
        except Exception:
            pass

        if hasattr(self["list"], "onSelectionChanged"):
            self["list"].onSelectionChanged.append(self.updatePageInfo)

        self.all_items = items or []
        self.filtered_items = list(self.all_items)
        self.search_term = ""

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MenuActions"],
            {
                "ok": self.keyOK, "green": self.keyGreen,
                "cancel": self.close, "red": self.keyRed,
                "yellow": self.keySearch, "blue": self.keyBlue,
                "menu": self.keyMenu,
            }, -1
        )
        self.updateList()

    def keyGreen(self): self.keyOK()
    def keyRed(self): self.close()

    def updatePageInfo(self):
        total_items = len(self.filtered_items)
        if total_items == 0:
            self["page_info"].setText("الصفحة 0 من 0")
            return

        items_per_page = 7
        total_pages = int(math.ceil(total_items / float(items_per_page)))
        idx = self["list"].getSelectionIndex()
        current_page = (idx // items_per_page) + 1
        self["page_info"].setText("الصفحة %d من %d" %
                                  (current_page, total_pages))

    def enableMenu(self, enabled, label="Menu"):
        self["key_menu"].setText(label if enabled else "")

    def setItems(self, items):
        self.all_items = items or []
        self.applyFilter(self.search_term)

    def _build_row(self, item):
        if eListboxPythonMultiContent is None:
            return item.get("name", "Unknown")

        item_h = scale_int(60)
        is_fav = False
        if getattr(self, "item_type", None):
            is_fav = is_favorite(self.item_type, item)

        res = [item]
        display_name = item.get("display_name", item.get("name", "Unknown"))

        # Render Star/Dots only for Surahs, Moshafs, and Reciters
        if self.item_type in ("surahs", "moshafs", "reciters"):
            left_icon = self.star_icon if (
                is_fav and self.star_icon) else getattr(self, 'dots_icon', None)
            if left_icon:
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(20), scale_int(15)),
                    size=(scale_int(30), scale_int(30)), png=left_icon
                ))

        if self.item_type == "surahs" and "id" in item:
            surah_id = str(item.get("id", "")).zfill(3)
            res.append(MultiContentEntryText(
                pos=(scale_int(890), 0), size=(scale_int(80), item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=surah_id, color=0x4fc3f7, color_sel=0x4fc3f7
            ))

            if self.play_icon:
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(990), scale_int(10)),
                    size=(scale_int(40), scale_int(40)), png=self.play_icon
                ))

            res.append(MultiContentEntryText(
                pos=(scale_int(100), 0), size=(scale_int(780), item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        elif self.item_type == "letters":
            letter = item.get("letter", "")
            count = len(item.get("reciters", []))

            # The background image must be appended FIRST to sit under the text
            if self.letter_bg:
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(1000), scale_int(10)),
                    size=(scale_int(40), scale_int(40)), png=self.letter_bg
                ))

            res.append(MultiContentEntryText(
                pos=(scale_int(1000), scale_int(10)), size=(scale_int(40), scale_int(40)),
                font=0, flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER,
                text=letter, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

            res.append(MultiContentEntryText(
                pos=(scale_int(20), 0), size=(scale_int(960), item_h),
                font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text="%d قراء" % count, color=0x4fc3f7, color_sel=0x4fc3f7
            ))

        elif self.item_type == "folder":
            if self.folder_icon and item["name"] != "<Parent Directory>":
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(1000), scale_int(15)),
                    size=(scale_int(30), scale_int(30)), png=self.folder_icon
                ))
            res.append(MultiContentEntryText(
                pos=(scale_int(20), 0), size=(scale_int(960), item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        else:
            text_w = scale_int(940) if self.item_type in (
                "surahs", "moshafs", "reciters") else scale_int(1020)
            text_x = scale_int(100) if self.item_type in (
                "surahs", "moshafs", "reciters") else scale_int(20)
            res.append(MultiContentEntryText(
                pos=(text_x, 0), size=(text_w, item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        return res

    def updateList(self):
        if eListboxPythonMultiContent is not None:
            self["list"].setList([self._build_row(item)
                                 for item in self.filtered_items])
        else:
            self["list"].setList([item.get("name", "Unknown")
                                 for item in self.filtered_items])
        self["status"].setText("%d item(s)" % len(self.filtered_items))
        self.updatePageInfo()

    def applyFilter(self, term):
        self.search_term = clean_text(term).lower()
        if self.search_term:
            self.filtered_items = [
                item for item in self.all_items if self.search_term in item.get("name", "").lower()
            ]
        else:
            self.filtered_items = list(self.all_items)
        self.updateList()

    def getCurrentItem(self):
        idx = self["list"].getSelectionIndex()
        if 0 <= idx < len(self.filtered_items):
            return self.filtered_items[idx]
        return None

    def keySearch(self):
        if VirtualKeyBoard is None:
            self.session.open(
                MessageBox, "Virtual keyboard is not available.", MessageBox.TYPE_ERROR)
            return
        self.session.openWithCallback(
            self.searchCallback, VirtualKeyBoard, title="Search", text=self.search_term)

    def searchCallback(self, text=None):
        if text is not None:
            self.applyFilter(text)

    def keyBlue(self):
        if not getattr(self, "item_type", None):
            return
        item = self.getCurrentItem()
        if item:
            toggle_favorite(self.item_type, item)
            if self.__class__.__name__ in ["FavRecitersScreen", "FavMoshafsScreen", "FavSurahsScreen"]:
                if hasattr(self, "loadData"):
                    self.loadData()
            else:
                self.updateList()

    def keyMenu(self): pass

    def keyOK(self):
        item = self.getCurrentItem()
        if item:
            self.openItem(item)

    def openItem(self, item): pass


class QuranMainScreen(QuranBrowserBase):
    def __init__(self, session):
        provider = SITE_PROVIDERS[0]
        items = [
            {"name": "القراء بالحروف", "provider": provider},
            {"name": "القراء المفضلين", "type": "fav_reciters", "provider": provider},
            {"name": "المصاحف المفضلة", "type": "fav_moshafs", "provider": provider},
            {"name": "السور المفضلة", "type": "fav_surahs", "provider": provider},
        ]
        QuranBrowserBase.__init__(
            self, session, "القائمة الرئيسية", items, "اختر من القائمة")
        self["key_blue"].setText("اعدادات")

        self.onFirstExecBegin.append(self._check_updates)

    def _check_updates(self):
        self.updater = QuranUpdater(self.session)

    def keyBlue(self):
        self.session.open(QuranSettingsScreen)

    def openItem(self, item):
        itype = item.get("type")
        provider = item.get("provider")

        if itype == "fav_reciters":
            self.session.open(FavRecitersScreen, provider)
        elif itype == "fav_moshafs":
            self.session.open(FavMoshafsScreen, provider)
        elif itype == "fav_surahs":
            self.session.open(FavSurahsScreen, provider)
        elif provider:
            self.session.open(QuranLettersScreen, provider)


# --- FAVORITES SCREENS ---
class FavRecitersScreen(QuranBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "reciters"
        QuranBrowserBase.__init__(
            self, session, "القراء المفضلين", [], "Loading...")
        self["key_blue"].setText("اضافة مفضلات")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        self.setItems(load_favorites().get("reciters", []))

    def openItem(self, item):
        self.session.open(QuranMoshafScreen, self.provider, item)


class FavMoshafsScreen(QuranBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "moshafs"
        QuranBrowserBase.__init__(
            self, session, "المصاحف المفضلة", [], "Loading...")
        self["key_blue"].setText("اضافة مفضلات")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        favs = load_favorites().get("moshafs", [])
        for f in favs:
            mosh_name = f.get("moshaf_data", {}).get("name", "")
            rec_name = f.get("reciter", {}).get("name", "")
            f["display_name"] = "%s - %s" % (rec_name, mosh_name)
        self.setItems(favs)

    def openItem(self, item):
        self.session.open(QuranSurahScreen, self.provider,
                          item.get("reciter"), item.get("moshaf_data"))


class FavSurahsScreen(QuranBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "surahs"
        QuranBrowserBase.__init__(
            self, session, "السور المفضلة", [], "Loading...")
        self["key_blue"].setText("اضافة مفضلات")
        self["key_green"].setText("تشغيل")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        favs = load_favorites().get("surahs", [])
        for f in favs:
            surah_name = f.get("name", "")
            mosh_name = f.get("moshaf_data", {}).get("name", "")
            rec_name = f.get("reciter", {}).get("name", "")
            f["display_name"] = "%s - %s - %s" % (
                surah_name, rec_name, mosh_name)
        self.setItems(favs)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            self.session.open(QuranPlayerScreen, self.provider, current.get(
                "reciter", {}), current.get("moshaf_data", {}), self.filtered_items, index)
        except Exception:
            pass


class QuranLettersScreen(QuranBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "letters"
        QuranBrowserBase.__init__(
            self, session, "القراء بالحروف", [], "Loading...")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            self.setItems(self.provider.get_letters())
        except Exception as err:
            self.session.open(MessageBox, "Failed to load:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        self.session.open(QuranRecitersScreen, self.provider, item)


class QuranRecitersScreen(QuranBrowserBase):
    def __init__(self, session, provider, letter_item):
        self.provider = provider
        self.letter_item = letter_item
        self.item_type = "reciters"
        QuranBrowserBase.__init__(self, session, "حرف %s" %
                                  letter_item.get('letter', ''), [], "Loading...")
        self["key_blue"].setText("اضافة مفضلات")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        items = self.letter_item['reciters']
        self.setItems(items)

    def openItem(self, item):
        self.session.open(QuranMoshafScreen, self.provider, item)


class QuranMoshafScreen(QuranBrowserBase):
    def __init__(self, session, provider, reciter):
        self.provider = provider
        self.reciter = reciter
        self.item_type = "moshafs"
        QuranBrowserBase.__init__(
            self, session, "المصاحف: %s" % reciter.get('name', ''), [], "Loading...")
        self["key_blue"].setText("اضافة مفضلات")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        self.setItems(self.provider.get_moshafs(self.reciter))

    def openItem(self, item):
        self.session.open(QuranSurahScreen, self.provider,
                          self.reciter, item['moshaf_data'])


class QuranSurahScreen(QuranBrowserBase):
    def __init__(self, session, provider, reciter, moshaf_data):
        self.provider = provider
        self.reciter = reciter
        self.moshaf_data = moshaf_data
        self.item_type = "surahs"

        reciter_name = reciter.get('name', '')
        dynamic_title = "القرآن الكريم بصوت %s" % reciter_name

        QuranBrowserBase.__init__(
            self, session, dynamic_title, [], "Loading...")
        self["key_green"].setText("تشغيل")
        self["key_blue"].setText("اضافة مفضلات")
        self.enableMenu(True, "Menu")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            self.setItems(self.provider.get_surahs(
                self.moshaf_data, self.reciter))
        except Exception as err:
            self.session.open(
                MessageBox, "Failed to load surahs:\n%s" % err, MessageBox.TYPE_ERROR)

    def keyMenu(self):
        if not self.getCurrentItem() or ChoiceBox is None:
            return
        menu_items = [
            ("إضافة السورة للمفضلة (Bouquet)", "fav_song"),
            ("تحميل السورة المحددة", "download"),
            ("تحديد وتحميل عدة سور", "download_album")
        ]
        self.session.openWithCallback(
            self.menuCallback, ChoiceBox, title="خيارات", list=menu_items)

    def menuCallback(self, answer):
        if not answer:
            return
        choice = answer[1] if isinstance(
            answer, (list, tuple)) and len(answer) > 1 else answer
        action = choice[1] if isinstance(choice, (list, tuple)) else choice
        if action == "fav_song":
            self.sendSongToBouquet()
        elif action == "download":
            self.downloadCurrentSong()
        elif action == "download_album":
            self.downloadAlbumSongs()

    def sendSongToBouquet(self):
        item = self.getCurrentItem()
        if not item:
            return
        try:
            stream_url = item["url"]
            ok, msg = add_service_to_singer_bouquet(
                self.reciter.get("name", PLUGIN_NAME),
                "%s - %s" % (self.reciter.get("name", ""),
                             item.get("name", "Surah")),
                stream_url
            )
            self.session.open(
                MessageBox, msg, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR)
        except Exception as err:
            self.session.open(MessageBox, "Failed to send:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def downloadCurrentSong(self):
        item = self.getCurrentItem()
        if not item:
            return
        self.session.openWithCallback(
            self.downloadSelectedSongs, SongSelectionScreen, self.provider, self.reciter, self.moshaf_data, [
                item]
        )

    def downloadAlbumSongs(self):
        try:
            songs = self.provider.get_surahs(self.moshaf_data, self.reciter)
            if not songs:
                return
            self.session.openWithCallback(
                self.downloadSelectedSongs, SongSelectionScreen, self.provider, self.reciter, self.moshaf_data, songs
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to load:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def downloadSelectedSongs(self, selected_songs):
        if selected_songs:
            self.session.open(DownloadManagerScreen, self.provider,
                              self.reciter, self.moshaf_data, selected_songs)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            self.session.open(QuranPlayerScreen, self.provider,
                              self.reciter, self.moshaf_data, self.filtered_items, index)
        except Exception as err:
            self.session.open(MessageBox, "Failed to play:\n%s" %
                              err, MessageBox.TYPE_ERROR)


class SongSelectionScreen(Screen):
    def __init__(self, session, provider, reciter, moshaf, songs):
        self.skin = scale_skin(SKIN_SONG_SELECTION)
        Screen.__init__(self, session)
        self.provider = provider
        self.reciter = reciter
        self.moshaf = moshaf
        self.songs = songs
        self.selected_indices = set()

        base_img_dir = "/usr/lib/enigma2/python/Plugins/Extensions/QuranKareem/img/"
        self.on_icon = loadPNG("%slock_on%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.off_icon = loadPNG("%slock_off%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None

        self.use_multicontent = all([
            eListboxPythonMultiContent is not None, MultiContentEntryText is not None,
            MultiContentEntryPixmapAlphaTest is not None, self.on_icon is not None, self.off_icon is not None,
        ])

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label("تحديد السور")
        self["status"] = Label(
            "حدد السور (OK = تحديد, Green = تحميل, Yellow = تحديد الكل)")

        self["key_red"] = Label("الغاء")
        self["key_green"] = Label("تحميل")
        self["key_yellow"] = Label("تبديل الكل")

        if self.use_multicontent:
            self["songlist"] = MenuList(
                [], enableWrapAround=True, content=eListboxPythonMultiContent)
        else:
            self["songlist"] = MenuList([])

        try:
            if gFont is not None:
                self["songlist"].l.setFont(0, gFont(get_selected_font(), scale_int(26)))
                self["songlist"].l.setItemHeight(scale_int(60))
        except Exception:
            pass

        if hasattr(self["songlist"], "onSelectionChanged"):
            self["songlist"].onSelectionChanged.append(self.updatePageInfo)

        self.updateSongList()
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "cancel": self.cancel, "red": self.cancel,
                "green": self.downloadSelected, "yellow": self.toggleAll,
                "ok": self.toggleCurrent,
                "up": self.goUp, "down": self.goDown,
            }, -1
        )

    def goUp(self):
        self["songlist"].up()
        self.updatePageInfo()

    def goDown(self):
        self["songlist"].down()
        self.updatePageInfo()

    def updatePageInfo(self):
        total_items = len(self.songs)
        if total_items == 0:
            self["page_info"].setText("الصفحة 0 من 0")
            return

        items_per_page = 7
        total_pages = int(math.ceil(total_items / float(items_per_page)))
        idx = self["songlist"].getSelectionIndex()
        current_page = (idx // items_per_page) + 1
        self["page_info"].setText("الصفحة %d من %d" %
                                  (current_page, total_pages))

    def _build_row(self, idx, song):
        checked = idx in self.selected_indices
        if not self.use_multicontent:
            return "%s %s" % (song.get("name", "Unknown"), "[x]" if checked else "[ ]")

        item_h = scale_int(60)
        res = [song]

        res.append(MultiContentEntryPixmapAlphaTest(
            pos=(scale_int(1000), scale_int(12)), size=(scale_int(36), scale_int(36)), png=(self.on_icon if checked else self.off_icon)
        ))

        res.append(MultiContentEntryText(
            pos=(scale_int(20), 0), size=(scale_int(960), item_h),
            font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER | RT_WRAP,
            text=song.get("name", "Unknown"), color=16777215, color_sel=16777215,
        ))
        return res

    def updateSongList(self):
        self["songlist"].setList([self._build_row(idx, song)
                                 for idx, song in enumerate(self.songs)])
        self["status"].setText("Selected: %d / %d" %
                               (len(self.selected_indices), len(self.songs)))
        self.updatePageInfo()

    def toggleCurrent(self):
        idx = self["songlist"].getSelectionIndex()
        if 0 <= idx < len(self.songs):
            if idx in self.selected_indices:
                self.selected_indices.remove(idx)
            else:
                self.selected_indices.add(idx)
            self.updateSongList()

    def toggleAll(self):
        if len(self.selected_indices) == len(self.songs):
            self.selected_indices.clear()
        else:
            self.selected_indices = set(range(len(self.songs)))
        self.updateSongList()

    def downloadSelected(self):
        if not self.selected_indices:
            self.session.open(
                MessageBox, "No surahs selected.", MessageBox.TYPE_ERROR)
            return
        self.close([self.songs[i] for i in sorted(self.selected_indices)])

    def cancel(self): self.close(None)


class DownloadManagerScreen(Screen):
    def __init__(self, session, provider, reciter, moshaf, songs_to_download):
        self.skin = scale_skin(SKIN_DOWNLOAD_MANAGER)
        Screen.__init__(self, session)
        self.provider = provider
        self.reciter = reciter
        self.moshaf = moshaf
        self.songs = songs_to_download
        self.current_idx = 0
        self.cancelled = False
        self.total = len(songs_to_download)

        self._timer = None
        self._download_done = False
        self._download_error = ""
        self._current_total_bytes = 0
        self._current_downloaded_bytes = 0
        self._current_bitrate = None

        self["label"] = Label("Preparing downloads...")
        self["current_song"] = Label("")
        self["song_count"] = Label("")
        self["bitrate_label"] = Label("Bitrate: -- kb/s")
        self["progress_text"] = Label("0%")
        self["key_red"] = Label("الغاء")

        if ProgressBar is not None:
            self["progress"] = ProgressBar()
            self["progress"].setRange((0, 1000))
            self["progress"].setValue(0)
        else:
            self["progress"] = Label("")

        self["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {
                                    "cancel": self.cancel, "red": self.cancel}, -1)
        if eTimer is not None:
            self._timer = eTimer()
            try:
                self._timer.timeout.connect(self._pollDownload)
            except Exception:
                self._timer.callback.append(self._pollDownload)

        self.onFirstExecBegin.append(self.startDownloads)
        self.onClose.append(self._onClose)

    def _fmt_size(self, val):
        val = float(val or 0)
        for unit in ["B", "KB", "MB", "GB"]:
            if val < 1024.0 or unit == "GB":
                return ("%d %s" if unit == "B" else "%.1f %s") % (val, unit)
            val /= 1024.0
        return "0 B"

    def _updateWidgets(self):
        cur_num = min(self.current_idx + 1, self.total) if self.total else 0
        self["label"].setText("تحميل السور المختارة")
        self["song_count"].setText("%d / %d" % (cur_num, self.total))
        song_name = self.songs[self.current_idx].get(
            "name", "") if self.current_idx < self.total else ""
        self["current_song"].setText("Surah: %s" % song_name)

        if self._current_bitrate and self._current_bitrate > 0:
            self["bitrate_label"].setText(
                "Bitrate: %d kb/s" % int(self._current_bitrate))
        else:
            self["bitrate_label"].setText("Bitrate: probing...")

        pct = 0
        if self._current_total_bytes > 0:
            pct = int((float(self._current_downloaded_bytes) /
                      float(self._current_total_bytes)) * 1000.0)
        pct = max(0, min(1000, pct))

        if ProgressBar is not None:
            try:
                self["progress"].setValue(pct)
            except Exception:
                pass

        pct_txt = "%.1f%%" % (pct / 10.0)
        if self._current_total_bytes > 0:
            size_txt = "%s / %s" % (self._fmt_size(self._current_downloaded_bytes),
                                    self._fmt_size(self._current_total_bytes))
        else:
            size_txt = self._fmt_size(self._current_downloaded_bytes)
        self["progress_text"].setText("%s   %s" % (pct_txt, size_txt))

    def startDownloads(self):
        if not self.songs:
            self.session.open(
                MessageBox, "No surahs selected.", MessageBox.TYPE_ERROR)
            self.close()
            return
        self._startCurrentDownload()

    def _startCurrentDownload(self):
        if self.cancelled or self.current_idx >= self.total:
            self.finish()
            return
        song = self.songs[self.current_idx]
        self._current_total_bytes = 0
        self._current_downloaded_bytes = 0
        self._download_done = False
        self._download_error = ""
        self._current_bitrate = None
        self._updateWidgets()
        threading.Thread(target=self._download_worker,
                         args=(song,), daemon=True).start()
        if self._timer is not None:
            try:
                self._timer.start(300)
            except Exception:
                self._timer.start(300, False)

    def _download_worker(self, song):
        try:
            stream_url = song.get("url")
            if not stream_url:
                raise Exception("Stream URL not found")
            self._current_bitrate = getAudioBitrate(stream_url)
            storage_root = ensure_storage_dirs()
            r_name = sanitize_filename(clean_text(
                self.reciter.get("name", "unknown")))
            m_name = sanitize_filename(clean_text(
                self.moshaf.get("name", "unknown")))
            s_name = sanitize_filename(clean_text(song.get("name", "unknown")))
            filename = "%s_%s_%s.mp3" % (r_name, m_name, s_name)
            if len(filename) > 200:
                base, ext = os.path.splitext(filename)
                filename = base[:196] + ext
            filepath = os.path.join(storage_root, filename)

            def on_progress(dl, total):
                self._current_downloaded_bytes = dl
                self._current_total_bytes = total

            download_stream_to_file(
                stream_url, filepath, callback_progress=on_progress,
                is_cancelled=lambda: self.cancelled
            )
            self._download_done = True
        except Exception as e:
            self._download_error = str(e)
            self._download_done = True

    def _pollDownload(self):
        self._updateWidgets()
        if not self._download_done:
            return
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
        if self.cancelled:
            self.finish()
            return

        song = self.songs[self.current_idx]
        self.current_idx += 1
        if self._download_error:
            self.session.openWithCallback(
                self._afterMessage, MessageBox,
                "Failed to download %s:\n%s" % (
                    song.get("name", ""), self._download_error), MessageBox.TYPE_ERROR
            )
        else:
            self.session.openWithCallback(
                self._afterMessage, MessageBox,
                "Downloaded: %s" % song.get("name", ""), MessageBox.TYPE_INFO, timeout=1
            )

    def _afterMessage(self, _=None):
        if self.cancelled or self.current_idx >= self.total:
            self.finish()
        else:
            self._startCurrentDownload()

    def cancel(self):
        self.cancelled = True
        self["label"].setText("الغاء...")
        if self._download_done:
            self.close()

    def finish(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
        if not self.cancelled:
            self.session.open(
                MessageBox, "All downloads completed successfully.", MessageBox.TYPE_INFO)
        self.close()

    def _onClose(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass


class FolderSelect(QuranBrowserBase):
    def __init__(self, session, current_dir):
        self.current_dir = current_dir if current_dir and os.path.exists(
            current_dir) else "/"
        self.item_type = "folder"

        QuranBrowserBase.__init__(
            self, session, "تحديد المجلد", [], "اختر مجلد")

        self["key_green"].setText("اختر")
        self["key_red"].setText("الغاء")
        self["key_yellow"].setText("")
        self["key_blue"].setText("")
        self["key_menu"].setText("")

        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        res = [{"name": "<Parent Directory>", "path": os.path.dirname(
            self.current_dir) if self.current_dir != "/" else "/"}]
        try:
            dirs = [d for d in os.listdir(self.current_dir) if os.path.isdir(
                os.path.join(self.current_dir, d))]
            for d in sorted(dirs, key=lambda s: s.lower()):
                res.append(
                    {"name": d, "path": os.path.join(self.current_dir, d)})
        except Exception:
            pass

        self.setItems(res)
        self["status"].setText("المسار: %s" % self.current_dir)

    def openItem(self, item):
        self.current_dir = item["path"]
        self.loadData()

    def keyGreen(self):
        self.close(self.current_dir)


class QuranSettingsScreen(Screen, ConfigListScreen):
    def __init__(self, session):
        self.skin = scale_skin(SKIN_SETTINGS)
        Screen.__init__(self, session)

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label("إعدادات البرنامج")

        self["key_red"] = Label("الغاء")
        self["key_green"] = Label("حفظ")
        self["key_yellow"] = Label("")
        self["key_yellow_bg"] = Label("")
        self["key_blue"] = Label("حذف الكاش")

        detect_external_storage()

        self.path_entry = getConfigListEntry(
            "Storage path", config.plugins.qurankareem.storage_path)

        entries = [
            getConfigListEntry(
                "Player type", config.plugins.qurankareem.player),
            getConfigListEntry(
                "Cache TTL", config.plugins.qurankareem.cache_ttl),
            self.path_entry,
        ]
        ConfigListScreen.__init__(self, entries, session=session)

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions", "DirectionActions"],
            {
                "cancel": self.keyCancel, "red": self.keyCancel,
                "save": self.keySave, "green": self.keySave,
                "ok": self.keyOK, "yellow": self.keyBrowse,
                "blue": self.keyClearCache,
                "up": self.goUp, "down": self.goDown
            }, -1
        )

        if hasattr(self["config"], "onSelectionChanged"):
            self["config"].onSelectionChanged.append(self.updateButtons)
            self["config"].onSelectionChanged.append(self.updatePageInfo)

        self.onLayoutFinish.append(self.updateButtons)
        self.onLayoutFinish.append(self.updatePageInfo)

    def goUp(self):
        self["config"].instance.moveSelection(self["config"].instance.moveUp)
        self.updateButtons()
        self.updatePageInfo()

    def goDown(self):
        self["config"].instance.moveSelection(self["config"].instance.moveDown)
        self.updateButtons()
        self.updatePageInfo()

    def updatePageInfo(self):
        try:
            total_items = len(self["config"].list)
            if total_items == 0:
                self["page_info"].setText("الصفحة 0 من 0")
                return
            items_per_page = 7
            total_pages = int(math.ceil(total_items / float(items_per_page)))
            idx = self["config"].getCurrentIndex()
            current_page = (idx // items_per_page) + 1
            self["page_info"].setText("الصفحة %d من %d" %
                                      (current_page, total_pages))
        except Exception:
            pass

    def updateButtons(self):
        current = self.currentConfig()
        if current == self.path_entry:
            self["key_yellow"].setText("استعراض")
            self["key_yellow_bg"].show()
        else:
            self["key_yellow"].setText("")
            self["key_yellow_bg"].hide()

    def currentConfig(self):
        try:
            return self["config"].getCurrent()
        except Exception:
            return None

    def keyOK(self):
        if self.currentConfig() == self.path_entry:
            self.keyBrowse()
        else:
            ConfigListScreen.keyRight(self)

    def keyBrowse(self):
        if self.currentConfig() == self.path_entry:
            start_dir = config.plugins.qurankareem.storage_path.value or "/tmp/QuranKareem"
            self.session.openWithCallback(
                self.pathSelected, FolderSelect, start_dir)

    def pathSelected(self, path=None):
        if not path:
            return
        config.plugins.qurankareem.storage_path.value = path
        ensure_storage_dirs()
        try:
            self["config"].invalidate(self.path_entry)
        except Exception:
            pass

    def keySave(self):
        for item in self["config"].list:
            item[1].save()
        self.close(True)

    def keyCancel(self):
        for item in self["config"].list:
            item[1].cancel()
        self.close(False)

    def keyClearCache(self):
        clear_cache()
        self.session.open(MessageBox, "Cache cleared.", MessageBox.TYPE_INFO)
