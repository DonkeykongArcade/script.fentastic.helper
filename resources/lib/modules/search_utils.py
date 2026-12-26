# -*- coding: utf-8 -*-

import xbmc, xbmcgui, xbmcvfs
import sqlite3 as database
import time
from uuid import uuid4
from modules import xmls
from modules.list_filter import clear_filters
from urllib.parse import quote
from threading import Thread

# from modules.logger import logger

settings_path = xbmcvfs.translatePath(
    "special://profile/addon_data/script.fentastic.helper/"
)

spath_database_path = xbmcvfs.translatePath(
    "special://profile/addon_data/script.fentastic.helper/spath_cache.db"
)

search_history_xml = "script-fentastic-search_history"

default_xmls = {
    "search_history": (search_history_xml, xmls.default_history, "SearchHistory")
}

default_path = "addons://sources/video"

SEARCH_RESULT_CONTAINERS = (
    27011,
    27012,
    27020,
    27013,
    27014,
    27015,
    27016,
    27017,
    27018,
    27019,
)

SEARCH_CATEGORY_LISTS = (27017, 27018, 27019)


class SPaths:
    def __init__(self, spaths=None):
        self.connect_database()
        if spaths is None:
            self.spaths = []
        else:
            self.spaths = spaths
        self.refresh_spaths = False

    def connect_database(self):
        if not xbmcvfs.exists(settings_path):
            xbmcvfs.mkdir(settings_path)
        self.dbcon = database.connect(spath_database_path, timeout=20)
        self.dbcon.execute(
            "CREATE TABLE IF NOT EXISTS spath (spath_id INTEGER PRIMARY KEY AUTOINCREMENT, spath text)"
        )
        self.dbcur = self.dbcon.cursor()

    def add_spath_to_database(self, spath):
        self.refresh_spaths = True
        self.dbcur.execute(
            "INSERT INTO spath (spath) VALUES (?)",
            (spath,),
        )
        self.dbcon.commit()

    def remove_spath_from_database(self, spath_id):
        self.refresh_spaths = True
        self.dbcur.execute("DELETE FROM spath WHERE spath_id = ?", (spath_id,))
        self.dbcon.commit()

    def is_database_empty(self):
        self.dbcur.execute("SELECT COUNT(*) FROM spath")
        rows = self.dbcur.fetchone()[0]
        return rows == 0

    def remove_all_spaths(self):
        dialog = xbmcgui.Dialog()
        title = "FENtastic"
        prompt = "Are you sure you want to clear all search history? Once cleared, these items cannot be recovered. Proceed?"
        self.fetch_all_spaths()
        if dialog.yesno(title, prompt):
            self.refresh_spaths = True
            self.dbcur.execute("DELETE FROM spath")
            self.dbcur.execute("DELETE FROM sqlite_sequence WHERE name='spath'")
            self.dbcon.commit()
            xbmcgui.Window(10000).clearProperty("fentastic.has_search_history")
            self.make_default_xml()
            Thread(target=self.update_settings_and_refresh_search).start()

    def fetch_all_spaths(self):
        results = self.dbcur.execute(
            "SELECT * FROM spath ORDER BY spath_id DESC"
        ).fetchall()
        return results

    def refresh_search_history(self):
        xbmcgui.Window(10000).setProperty(
            "fentastic.search_history_ts", str(time.time())
        )

    def begin_search_request(self):
        request_id = uuid4().hex
        xbmcgui.Window(10000).setProperty(
            "fentastic.search_request_id", request_id
        )
        return request_id

    def focus_first_history_item(self, request_id):
        if (
            xbmcgui.getCurrentWindowId() != 11121
            or xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
            != request_id
        ):
            return False
        xbmc.executebuiltin("SetFocus(9000)")
        for _ in range(10):
            if xbmcgui.Window(10000).getProperty("fentastic.search_request_id") != request_id:
                return False
            if xbmc.getCondVisibility("Control.HasFocus(9000)"):
                break
            xbmc.sleep(50)
        if xbmcgui.Window(10000).getProperty("fentastic.search_request_id") != request_id:
            return False
        xbmc.executebuiltin("SetFocus(9000,0,absolute)")
        for _ in range(10):
            if xbmcgui.Window(10000).getProperty("fentastic.search_request_id") != request_id:
                return False
            if xbmc.getCondVisibility("Container(9000).Position(0)"):
                break
            xbmc.sleep(50)
        return (
            xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
            == request_id
        )

    def wait_for_search_results(self, search_term=None, request_id=None):
        all_containers = SEARCH_RESULT_CONTAINERS + (9000,)
        for _ in range(30):
            if (
                xbmcgui.getCurrentWindowId() != 11121
                or xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
                != request_id
            ):
                break
            if any(
                xbmc.getCondVisibility(f"Container({cid}).IsUpdating")
                for cid in SEARCH_RESULT_CONTAINERS
            ):
                break
            xbmc.sleep(50)
        for _ in range(300):
            if (
                xbmcgui.getCurrentWindowId() != 11121
                or xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
                != request_id
            ):
                break
            if not any(
                xbmc.getCondVisibility(f"Container({cid}).IsUpdating")
                for cid in all_containers
            ):
                break
            xbmc.sleep(50)
        history_is_current = False
        if search_term is not None:
            for _ in range(300):
                if (
                    xbmcgui.getCurrentWindowId() != 11121
                    or xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
                    != request_id
                ):
                    break
                if (
                    not xbmc.getCondVisibility("Container(9000).IsUpdating")
                    and xbmc.getInfoLabel("Container(9000).ListItemAbsolute(0).Label")
                    == search_term
                ):
                    history_is_current = True
                    break
                xbmc.sleep(50)
        if (
            xbmcgui.getCurrentWindowId() == 11121
            and search_term is not None
            and xbmcgui.Window(10000).getProperty("fentastic.search_request_id")
            == request_id
            and xbmc.getInfoLabel("Skin.String(SearchInput)") == search_term
        ):
            if history_is_current:
                self.focus_first_history_item(request_id)
            if xbmcgui.Window(10000).getProperty("fentastic.search_request_id") == request_id:
                xbmc.executebuiltin("SetFocus(2000)")
        if xbmcgui.Window(10000).getProperty("fentastic.search_request_id") == request_id:
            xbmcgui.Window(10000).clearProperty("fentastic.search_loading")

    def refresh_search_results(self, search_term=None, request_id=None):
        if xbmcgui.getCurrentWindowId() != 11121:
            xbmc.executebuiltin("ActivateWindow(1121)")
        for _ in range(20):
            if xbmcgui.getCurrentWindowId() == 11121:
                break
            xbmc.sleep(50)
        if xbmcgui.getCurrentWindowId() == 11121:
            window = xbmcgui.Window(11121)
            for prop_id in (27017, 27018, 27019):
                window.clearProperty(f"fentastic.{prop_id}.path")
                window.clearProperty(f"fentastic.{prop_id}.label")
            for container_id in SEARCH_RESULT_CONTAINERS:
                xbmc.executebuiltin(f"Container({container_id}).Refresh")
        Thread(
            target=self.wait_for_search_results,
            args=(search_term, request_id),
        ).start()

    def update_settings_and_refresh_search(self):
        xbmc.executebuiltin("Skin.Reset(DatabaseStatus)")
        xbmc.executebuiltin("Skin.SetString(SearchInput,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputEncoded,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputTraktEncoded, 'none')")
        self.refresh_search_history()
        if xbmcgui.getCurrentWindowId() == 11121:
            xbmc.sleep(200)
            xbmc.executebuiltin("SetFocus(803)")

    def make_search_history_xml(self, active_spaths, event=None):
        try:
            if not self.refresh_spaths:
                return
            if not active_spaths:
                self.make_default_xml()
            xml_file = "special://skin/xml/%s.xml" % (search_history_xml)
            final_format = xmls.media_xml_start.format(main_include="SearchHistory")
            for _, spath in active_spaths:
                body = xmls.history_xml_body
                body = body.format(spath=spath)
                final_format += body
            final_format += xmls.media_xml_end
            self.write_xml(xml_file, final_format)
            self.refresh_search_history()
        finally:
            if event is not None:
                event.set()

    def write_xml(self, xml_file, final_format):
        with xbmcvfs.File(xml_file, "w") as f:
            f.write(final_format)

    def make_default_xml(self):
        item = default_xmls["search_history"]
        final_format = item[1].format(includes_type=item[2])
        xml_file = "special://skin/xml/%s.xml" % item[0]
        with xbmcvfs.File(xml_file, "w") as f:
            f.write(final_format)

    def check_spath_exists(self, spath):
        result = self.dbcur.execute(
            "SELECT spath_id FROM spath WHERE spath = ?", (spath,)
        ).fetchone()
        return result[0] if result else None

    def open_search_window(self):
        clear_filters(11121, SEARCH_CATEGORY_LISTS)
        self.begin_search_request()
        xbmcgui.Window(10000).clearProperty("fentastic.search_loading")
        if self.is_database_empty():
            xbmcgui.Window(10000).clearProperty("fentastic.has_search_history")
        else:
            xbmcgui.Window(10000).setProperty("fentastic.has_search_history", "true")
        xbmc.executebuiltin("Skin.Reset(DatabaseStatus)")
        xbmc.executebuiltin("Skin.SetString(SearchInput,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputEncoded,)")
        xbmc.executebuiltin("Skin.SetString(SearchInputTraktEncoded, 'none')")
        if xbmcgui.getCurrentWindowId() == 10000:
            xbmc.executebuiltin("ActivateWindow(1121)")
        else:
            self.refresh_search_history()
        xbmc.sleep(200)
        xbmc.executebuiltin("SetFocus(803)")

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
        existing_spath = self.check_spath_exists(search_term)
        if existing_spath:
            self.remove_spath_from_database(existing_spath)
        self.add_spath_to_database(search_term)
        xbmcgui.Window(10000).setProperty("fentastic.has_search_history", "true")
        self.refresh_search_history()
        xbmc.executebuiltin(f"Skin.SetString(SearchInputEncoded,{encoded_search_term})")
        xbmc.executebuiltin(
            f"Skin.SetString(SearchInputTraktEncoded,{encoded_search_term})"
        )
        xbmc.executebuiltin(f"Skin.SetString(SearchInput,{search_term})")
        self.refresh_search_results(search_term, request_id)
        xbmc.executebuiltin("SetFocus(2000)")

    def re_search(self):
        search_term = xbmc.getInfoLabel("ListItem.Label")
        self.search_input(search_term)

    def remake_search_history(self):
        self.refresh_spaths = True
        active_spaths = self.fetch_all_spaths()
        if active_spaths:
            self.make_search_history_xml(active_spaths)
        else:
            self.make_default_xml()


# def remake_all_spaths(silent=False):
#     for item in "search_history":
#         SPaths(item).remake_search_history()
#     if not silent:
#         xbmcgui.Dialog().ok("FENtastic", "Search history remade")
