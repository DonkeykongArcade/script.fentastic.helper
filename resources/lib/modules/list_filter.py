# -*- coding: utf-8 -*-
import json, re
import xbmc, xbmcgui, xbmcplugin
from urllib.parse import quote, unquote

PREFIX = "plugin://script.fentastic.helper/?mode=filtered&list_id={}&query={}&path="


def _reset_stack(window, list_id):
    # Hide the posters belonging to a category that may no longer be listed.
    # Kodi keeps the old items when a path is emptied, so the row ("<id>1") is
    # hidden until widget_monitor gives it a new path.
    window.setProperty("fentastic.%s1.hidden" % list_id, "true")
    window.clearProperty("fentastic.%s.path" % list_id)
    window.clearProperty("fentastic.%s1.path" % list_id)
    window.clearProperty("fentastic.%s.label" % list_id)


def clear_filter(list_id, focus=False, window_id=None):
    window = xbmcgui.Window(window_id or xbmcgui.getCurrentWindowId())
    window.clearProperty("fentastic.%s.filter" % list_id)
    window.clearProperty("fentastic.%s.filter_prefix" % list_id)
    _reset_stack(window, list_id)
    if focus:
        # The Clear button disappears, so hold focus on the filter button
        # until the full list is back, then move to its first entry
        xbmc.executebuiltin("SetFocus(%s681)" % list_id)
        _wait_and_focus_first(list_id)


def _wait_and_focus_first(list_id):
    monitor = xbmc.Monitor()
    monitor.waitForAbort(0.2)
    for _ in range(300):
        if xbmc.getCondVisibility(
            "!Container(%s).IsUpdating + Integer.IsGreater(Container(%s).NumItems,0)"
            % (list_id, list_id)
        ):
            break
        if monitor.waitForAbort(0.1):
            return
    # Leave focus alone if the user has already moved elsewhere
    if xbmc.getInfoLabel("System.CurrentControlID") == "%s681" % list_id:
        _focus_first(list_id)


def clear_filters(window_id, list_ids):
    window = xbmcgui.Window(window_id)
    for list_id in list_ids:
        if window.getProperty("fentastic.%s.filter" % list_id):
            clear_filter(list_id, window_id=window_id)
        window.clearProperty("fentastic.%s1.hidden" % list_id)


def ask_filter(list_id):
    window_id = xbmcgui.getCurrentWindowId()
    window = xbmcgui.Window(window_id)
    current = window.getProperty("fentastic.%s.filter" % list_id)
    keyboard = xbmc.Keyboard(current, "Filter categories", False)
    keyboard.doModal()
    if not keyboard.isConfirmed():
        return
    term = keyboard.getText().strip()
    if not term:
        return clear_filter(list_id, focus=True)
    if term == current:
        return _focus_first(list_id)
    window.clearProperty("fentastic.%s.filter_count" % list_id)
    _reset_stack(window, list_id)
    window.setProperty("fentastic.%s.filter" % list_id, term)
    window.setProperty(
        "fentastic.%s.filter_prefix" % list_id,
        PREFIX.format(list_id, quote(term, safe="")),
    )
    # Wait for the list to reload before moving focus into it
    monitor = xbmc.Monitor()
    for _ in range(300):
        if window.getProperty("fentastic.%s.filter_count" % list_id):
            break
        if monitor.waitForAbort(0.1):
            return
    if window.getProperty("fentastic.%s.filter_count" % list_id) in ("", "0"):
        return
    monitor.waitForAbort(0.1)
    while xbmc.getCondVisibility("Container(%s).IsUpdating" % list_id):
        if monitor.waitForAbort(0.1):
            return
    # Leave focus alone if the user has already moved elsewhere
    if xbmc.getInfoLabel("System.CurrentControlID") == "%s681" % list_id:
        _focus_first(list_id)


def _focus_first(list_id):
    if xbmc.getCondVisibility("Integer.IsGreater(Container(%s).NumItems,0)" % list_id):
        xbmc.executebuiltin("SetFocus(%s,0,absolute)" % list_id)


def scroll_to_start(list_id):
    # Click on a category that can't be opened: bring it to the list's fixed
    # position. Selecting an item keeps its on-screen slot, so jump to the
    # first item (slot 0) and from there to the clicked one.
    item = int(xbmc.getInfoLabel("Container(%s).CurrentItem" % list_id) or 0) - 1
    if item < 0:
        return
    xbmc.executebuiltin("SetFocus(%s,0,absolute)" % list_id)
    xbmc.executebuiltin("SetFocus(%s,%s,absolute)" % (list_id, item))


def matches(label, term):
    plain = re.sub(r"\[/?(?:B|I|COLOR|UPPERCASE|LOWERCASE|CAPITALIZE|LIGHT)[^\]]*\]", "", label)
    return term.casefold() in plain.casefold()


def list_filtered(handle, query_string):
    # "path" is always last and left unencoded, so take everything after it
    head, _, source = query_string.lstrip("?").partition("&path=")
    head, _, query = head.partition("&query=")
    term = unquote(query)
    list_id = head.partition("&list_id=")[2]
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "Files.GetDirectory",
        "params": {"directory": source, "media": "files", "properties": ["art", "thumbnail"]},
    }
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if "result" not in response:
        xbmc.log("###FENtastic: list filter failed: %s" % response.get("error"), xbmc.LOGERROR)
        return xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)
    found = [i for i in response["result"].get("files") or [] if matches(i["label"], term)]
    for item in found:
        listitem = xbmcgui.ListItem(item["label"], offscreen=True)
        art = {k: unquote(v[8:].rstrip("/")) if v.startswith("image://") else v
               for k, v in (item.get("art") or {}).items()}
        art.setdefault("icon", item.get("thumbnail") or "DefaultFolder.png")
        listitem.setArt(art)
        is_folder = item.get("filetype") == "directory"
        xbmcplugin.addDirectoryItem(handle, item["file"], listitem, is_folder)
    xbmcplugin.endOfDirectory(handle, cacheToDisc=False)
    window = xbmcgui.Window(xbmcgui.getCurrentWindowId())
    window.setProperty("fentastic.%s.filter_count" % list_id, str(len(found)))
