# -*- coding: utf-8 -*-

import xbmc, xbmcgui, xbmcvfs
import sqlite3 as database
from uuid import uuid4
from modules.list_filter import clear_filters
from modules.search_history import publish
from urllib.parse import quote

settings_path = xbmcvfs.translatePath(
    "special://profile/addon_data/script.fentastic.helper/"
)

spath_database_path = xbmcvfs.translatePath(
    "special://profile/addon_data/script.fentastic.helper/spath_cache.db"
)

default_path = "addons://sources/video"

SEARCH_RESULT_CONTAINERS = (
    27011,
    27012,
    27020,
    27014,
    27015,
    27016,
    27017,
    27018,
    27019,
)

SEARCH_CATEGORY_LISTS = (27017, 27018, 27019)


def reload_search_window():
    """Rebuild the search page after the provider changes.

    Which result rows exist is decided when the page loads, so rows of the
    previous provider stay until it is closed and opened again.
    """
    if xbmcgui.getCurrentWindowId() != 11121:
        return
    window = xbmcgui.Window(11121)
    clear_filters(11121, SEARCH_CATEGORY_LISTS)
    for list_id in SEARCH_CATEGORY_LISTS:
        window.clearProperty("fentastic.%s.path" % list_id)
        window.clearProperty("fentastic.%s1.path" % list_id)
        window.clearProperty("fentastic.%s.label" % list_id)

    def wait_for_search_window(active):
        for _ in range(40):
            if (xbmcgui.getCurrentWindowId() == 11121) == active:
                return True
            xbmc.sleep(50)
        return False

    xbmc.executebuiltin("Action(previousmenu)")
    if not wait_for_search_window(False):
        return
    xbmc.executebuiltin("ActivateWindow(1121)")
    if wait_for_search_window(True):
        xbmc.sleep(200)  # after the page's own SetFocus on load
        xbmc.executebuiltin("SetFocus(802)")


# Values of Skin.String(current_search_provider), in the order they are listed
SEARCH_PROVIDERS = (
    ("0", "Gratis Red"),
    ("1", "Fen Light"),
    ("3", "POV"),
    ("2", "Umbrella"),
    ("4", "Red Light"),
    ("5", "TMDB Helper"),
)


def choose_search_provider():
    ids = [provider_id for provider_id, _ in SEARCH_PROVIDERS]
    current = xbmc.getInfoLabel("Skin.String(current_search_provider)")
    selected = xbmcgui.Dialog().select(
        xbmc.getInfoLabel("$LOCALIZE[31722]") or "Search provider",
        [name for _, name in SEARCH_PROVIDERS],
        preselect=ids.index(current) if current in ids else 0,
    )
    if selected < 0 or ids[selected] == current:
        return
    xbmc.executebuiltin(
        "Skin.SetString(current_search_provider,%s)" % ids[selected], True
    )
    # The old term belongs to the old provider's results. History is kept.
    for builtin in (
        "Skin.Reset(DatabaseStatus)",
        "Skin.SetString(SearchInput,)",
        "Skin.SetString(SearchInputEncoded,)",
        "Skin.SetString(SearchInputTraktEncoded, 'none')",
    ):
        xbmc.executebuiltin(builtin, True)
    home = xbmcgui.Window(10000)
    home.clearProperty("fentastic.search_loading")
    home.clearProperty("fentastic.search_request_id")
    reload_search_window()


# Values of Skin.String(search_widget_style); the skin treats unset as BigPoster
SEARCH_WIDGET_STYLES = (
    ("Poster", "Poster"),
    ("BigPoster", "Big Poster"),
    ("Landscape", "Landscape"),
    ("BigLandscape", "Big Landscape"),
    ("LandscapeInfo", "LandscapeInfo"),
    ("BigLandscapeInfo", "Big LandscapeInfo"),
)


def choose_search_widget_style():
    keys = [key for key, _ in SEARCH_WIDGET_STYLES]
    current = xbmc.getInfoLabel("Skin.String(search_widget_style)") or "BigPoster"
    selected = xbmcgui.Dialog().select(
        xbmc.getInfoLabel("$LOCALIZE[31751]"),
        [name for _, name in SEARCH_WIDGET_STYLES],
        preselect=keys.index(current) if current in keys else 1,
    )
    if selected >= 0:
        xbmc.executebuiltin(
            "Skin.SetString(search_widget_style,%s)" % keys[selected]
        )


def prefill_stacked_rows():
    """Load the row of each stacked list's first category, as Home does.

    Waits for the category lists to fill. A category the user has already
    focused (its path is set) is left alone.
    """
    if xbmcgui.getCurrentWindowId() != 11121:
        return
    term = xbmc.getInfoLabel("Skin.String(SearchInput)")
    if not term:
        return
    window = xbmcgui.Window(11121)
    monitor = xbmc.Monitor()
    pending = set(SEARCH_CATEGORY_LISTS)
    seen = {}

    def updating(list_id):
        return xbmc.getCondVisibility("Container(%s).IsUpdating" % list_id)

    for tick in range(300):
        if monitor.waitForAbort(0.1):
            return
        if (
            xbmcgui.getCurrentWindowId() != 11121
            or xbmc.getInfoLabel("Skin.String(SearchInput)") != term
        ):
            return
        for list_id in sorted(pending):
            if window.getProperty("fentastic.%s.path" % list_id):
                pending.discard(list_id)
                continue
            path = xbmc.getInfoLabel(
                "Container(%s).ListItemAbsolute(0).FolderPath" % list_id
            )
            if updating(list_id) or not path:
                seen.pop(list_id, None)
                continue
            # Same entry twice in a row, so the list has settled
            if seen.get(list_id) != path:
                seen[list_id] = path
                continue
            label = xbmc.getInfoLabel(
                "Container(%s).ListItemAbsolute(0).Label" % list_id
            )
            window.setProperty("fentastic.%s.label" % list_id, label)
            window.setProperty("fentastic.%s.path" % list_id, path)
            window.setProperty("fentastic.%s1.path" % list_id, path)
            window.clearProperty("fentastic.%s1.hidden" % list_id)
            try:
                # The title may still hold the previous search's category
                window.getControl(int("%s1666" % list_id)).setLabel(label)
            except RuntimeError:
                pass
            pending.discard(list_id)
        # Give up on lists that this provider lacks or that found nothing
        if not pending or (
            tick >= 50
            and not any(updating(list_id) for list_id in pending)
            and not xbmcgui.Window(10000).getProperty("fentastic.search_loading")
        ):
            return


class SPaths:
    def __init__(self):
        self.connect_database()

    def connect_database(self):
        if not xbmcvfs.exists(settings_path):
            xbmcvfs.mkdir(settings_path)
        self.dbcon = database.connect(spath_database_path, timeout=20)
        self.dbcon.execute(
            "CREATE TABLE IF NOT EXISTS spath (spath_id INTEGER PRIMARY KEY AUTOINCREMENT, spath text)"
        )
        self.dbcur = self.dbcon.cursor()

    def add_spath_to_database(self, spath):
        self.dbcur.execute(
            "INSERT INTO spath (spath) VALUES (?)",
            (spath,),
        )
        self.dbcon.commit()

    def remove_spath_from_database(self, spath_id):
        self.dbcur.execute("DELETE FROM spath WHERE spath_id = ?", (spath_id,))
        self.dbcon.commit()

    def remove_all_spaths(self):
        dialog = xbmcgui.Dialog()
        title = "FENtastic"
        prompt = "Are you sure you want to clear all search history? Once cleared, these items cannot be recovered. Proceed?"
        self.fetch_all_spaths()
        if dialog.yesno(title, prompt):
            self.dbcur.execute("DELETE FROM spath")
            self.dbcur.execute("DELETE FROM sqlite_sequence WHERE name='spath'")
            self.dbcon.commit()
            self.update_settings_and_refresh_search()

    def fetch_all_spaths(self):
        results = self.dbcur.execute(
            "SELECT * FROM spath ORDER BY spath_id DESC"
        ).fetchall()
        return results

    def refresh_search_history(self):
        publish(self.fetch_all_spaths())

    def begin_search_request(self):
        request_id = uuid4().hex
        xbmcgui.Window(10000).setProperty(
            "fentastic.search_request_id", request_id
        )
        return request_id

    def show_results_when_ready(self, search_term, request_id):
        home = xbmcgui.Window(10000)
        monitor = xbmc.Monitor()

        def stale():
            return (
                xbmcgui.getCurrentWindowId() != 11121
                or home.getProperty("fentastic.search_request_id") != request_id
            )

        def updating(cid):
            return xbmc.getCondVisibility("Container(%s).IsUpdating" % cid)

        # Wait for the lists to start loading
        for _ in range(30):
            if stale() or any(updating(cid) for cid in SEARCH_RESULT_CONTAINERS):
                break
            if monitor.waitForAbort(0.05):
                return
        # Show the page as soon as the topmost list with results is ready. Lists
        # further down carry on loading with their own spinners.
        top = None
        for _ in range(300):
            if stale():
                break
            for cid in SEARCH_RESULT_CONTAINERS:
                if updating(cid):
                    break
                if xbmc.getCondVisibility(
                    "Integer.IsGreater(Container(%s).NumItems,0)" % cid
                ):
                    top = cid
                    break
            else:
                break  # everything has loaded and there are no results
            if top or monitor.waitForAbort(0.05):
                break
        if home.getProperty("fentastic.search_request_id") != request_id:
            return
        home.clearProperty("fentastic.search_loading")
        # Leave focus alone if the user has already moved elsewhere
        if (
            top
            and not stale()
            and xbmc.getInfoLabel("Skin.String(SearchInput)") == search_term
            and xbmc.getCondVisibility("Control.HasFocus(9000) | Control.HasFocus(803)")
        ):
            xbmc.executebuiltin("SetFocus(%s,0,absolute)" % top)

    def refresh_search_results(self, search_term, request_id, same_term):
        in_search_window = xbmcgui.getCurrentWindowId() == 11121
        if not in_search_window:
            xbmc.executebuiltin("ActivateWindow(1121)")
        for _ in range(20):
            if xbmcgui.getCurrentWindowId() == 11121:
                break
            xbmc.sleep(50)
        if xbmcgui.getCurrentWindowId() != 11121:
            return
        window = xbmcgui.Window(11121)
        for prop_id in SEARCH_CATEGORY_LISTS:
            window.clearProperty(f"fentastic.{prop_id}.path")
            window.clearProperty(f"fentastic.{prop_id}1.path")
            # Don't show the previous search's list under the new results
            window.setProperty(f"fentastic.{prop_id}1.hidden", "true")
            window.clearProperty(f"fentastic.{prop_id}.label")
        # A new term changes each list's path, which reloads it. Only the same
        # term again needs to be told to reload.
        if same_term and in_search_window:
            for container_id in SEARCH_RESULT_CONTAINERS:
                xbmc.executebuiltin(f"Container({container_id}).Refresh")
        # Highlight the new term at the top of the history straight away
        xbmc.sleep(100)
        xbmc.executebuiltin("SetFocus(9000,0,absolute)")

    def update_settings_and_refresh_search(self):
        xbmc.executebuiltin("Skin.Reset(DatabaseStatus)")
        xbmc.executebuiltin("Skin.SetString(SearchInput,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputEncoded,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputTraktEncoded, 'none')")
        self.refresh_search_history()
        if xbmcgui.getCurrentWindowId() == 11121:
            xbmc.sleep(200)
            xbmc.executebuiltin("SetFocus(803)")

    def check_spath_exists(self, spath):
        result = self.dbcur.execute(
            "SELECT spath_id FROM spath WHERE spath = ?", (spath,)
        ).fetchone()
        return result[0] if result else None

    def search_input(self, search_term=None):
        request_id = self.begin_search_request()
        current_window_id = xbmcgui.getCurrentWindowId()
        if search_term is None or not search_term.strip():
            prompt = "Search" if current_window_id == 10000 else "New Search"
            keyboard = xbmc.Keyboard("", prompt, False)
            keyboard.doModal()
            if keyboard.isConfirmed():
                xbmc.executebuiltin("Skin.Reset(DatabaseStatus)")
                search_term = keyboard.getText()
                if not search_term or not search_term.strip():
                    return
            else:
                return
        xbmcgui.Window(10000).setProperty("fentastic.search_loading", "true")
        clear_filters(11121, SEARCH_CATEGORY_LISTS)
        encoded_search_term = quote(search_term)
        same_term = (
            xbmc.getInfoLabel("Skin.String(SearchInputEncoded)") == encoded_search_term
        )
        existing_spath = self.check_spath_exists(search_term)
        if existing_spath:
            self.remove_spath_from_database(existing_spath)
        self.add_spath_to_database(search_term)
        self.refresh_search_history()
        xbmc.executebuiltin(f"Skin.SetString(SearchInputEncoded,{encoded_search_term})")
        xbmc.executebuiltin(
            f"Skin.SetString(SearchInputTraktEncoded,{encoded_search_term})"
        )
        xbmc.executebuiltin(f"Skin.SetString(SearchInput,{search_term})")
        self.refresh_search_results(search_term, request_id, same_term)
        self.show_results_when_ready(search_term, request_id)
        prefill_stacked_rows()

    def re_search(self):
        # The row's text comes from this property; the item's own label can lag
        slot = xbmc.getInfoLabel("Container(9000).ListItem.Property(slot)")
        search_term = xbmcgui.Window(10000).getProperty("fentastic.history.%s" % slot.lstrip("h"))
        self.search_input(search_term)
