import xbmc, xbmcgui
from threading import Thread
from modules.MDbList import MDbListAPI
import json
import time

logger = xbmc.log
empty_ratings = {
    "metascore": "",
    "tomatoMeter": "",
    "tomatoUserMeter": "",
    "tomatoImage": "",
    "imdbRating": "",
    "popularRating": "",
    "tmdbRating": "",
    "imdbImage": "",
    "popularImage": "",
    "metascoreImage": "",
    "tomatoUserImage": "",
    "tmdbImage": "",
    "trailer": "",
}
RETRY_AFTER = 300  # seconds before a failed lookup is tried again


class RatingsService(xbmc.Monitor):
    def __init__(self):
        xbmc.Monitor.__init__(self)
        self.mdblist_api = MDbListAPI
        self.last_set_imdb_id = None
        self.shown = None  # (window id, imdb id or None) currently published
        self.pending = set()
        self.failed = {}
        self.window = xbmcgui.Window
        self.get_window_id = xbmcgui.getCurrentWindowId
        self.get_infolabel = xbmc.getInfoLabel
        self.get_visibility = xbmc.getCondVisibility

    def onNotification(self, sender, method, data):
        if sender == "xbmc":
            if method in ("GUI.OnScreensaverActivated", "System.OnSleep"):
                self.window(self.get_window_id()).setProperty("pause_services", "true")
                logger("###FENtastic: Device is Asleep, PAUSING Ratings Service", 1)
            elif method in ("GUI.OnScreensaverDeactivated", "System.OnWake"):
                self.window(self.get_window_id()).clearProperty("pause_services")
                logger("###FENtastic: Device is Awake, RESUMING Ratings Service", 1)

    def listitem_monitor(self):
        while not self.abortRequested():
            if (
                self.window(self.get_window_id()).getProperty("pause_services")
                == "true"
            ):
                self.waitForAbort(2)
                continue
            if xbmc.getSkinDir() != "skin.fentastic":
                self.waitForAbort(15)
                continue
            api_key = self.get_infolabel("Skin.String(mdblist_api_key)")
            if not api_key:
                self.waitForAbort(10)
                continue
            if not self.get_visibility(
                "Window.IsVisible(videos) | Window.IsVisible(home) | Window.IsVisible(11121)"
            ):
                self.waitForAbort(2)
                continue
            if self.get_visibility("Container.Scrolling"):
                self.waitForAbort(0.2)
                continue
            if self.get_visibility("Skin.HasSetting(TrailerPlaying)"):
                self.waitForAbort(3)
                while xbmc.Player().isPlaying():
                    if self.waitForAbort(0.5):
                        break
                xbmc.executebuiltin("Skin.ToggleSetting(TrailerPlaying)")
                self.waitForAbort(0.2)
                continue
            self.update_ratings(api_key)
            self.waitForAbort(0.2)

    def update_ratings(self, api_key):
        imdb_id = self.get_infolabel("ListItem.IMDBNumber")
        if not imdb_id.startswith("tt"):
            imdb_id = None
        window_id = self.get_window_id()
        if self.shown == (window_id, imdb_id) and (
            imdb_id is None or self.last_set_imdb_id == imdb_id
        ):
            return
        # Cached on Home, so a title looked up in one window is known in all
        cached = imdb_id and self.window(10000).getProperty(
            "fentastic.cachedRatings.%s" % imdb_id
        )
        if cached:
            self.publish(window_id, imdb_id, json.loads(cached))
            self.last_set_imdb_id = imdb_id
            return
        if self.shown != (window_id, imdb_id):
            # Don't leave the previous title's ratings on screen
            self.publish(window_id, imdb_id, {})
            self.last_set_imdb_id = None
        if (
            imdb_id
            and imdb_id not in self.pending
            and time.monotonic() >= self.failed.get(imdb_id, 0)
        ):
            self.pending.add(imdb_id)
            Thread(target=self.fetch_ratings, args=(api_key, imdb_id)).start()

    def publish(self, window_id, imdb_id, ratings):
        set_property = self.window(window_id).setProperty
        for k, v in dict(empty_ratings, **ratings).items():
            set_property("fentastic.%s" % k, v)
        self.shown = (window_id, imdb_id)

    def fetch_ratings(self, api_key, imdb_id):
        # Only fills the cache; the monitor loop publishes it if still focused
        try:
            result = self.mdblist_api().fetch_info({"imdb_id": imdb_id}, api_key)
            if result:
                self.window(10000).setProperty(
                    "fentastic.cachedRatings.%s" % imdb_id, json.dumps(result)
                )
            else:
                self.failed[imdb_id] = time.monotonic() + RETRY_AFTER
        finally:
            self.pending.discard(imdb_id)


try:
    from modules.search_utils import SPaths

    SPaths().refresh_search_history()
except Exception as error:
    logger("###FENtastic: Unable to load search history: %s" % error, 3)

try:
    from modules.seasonal import halloween_critters

    Thread(target=halloween_critters).start()
except Exception as error:
    logger("###FENtastic: Unable to start seasonal effects: %s" % error, 3)

logger("###FENtastic: Ratings Service Started", 1)
RatingsService().listitem_monitor()
logger("###FENtastic: RatingsService Finished", 1)
