# -*- coding: utf-8 -*-
"""Export and import of the skin's configuration as a readable JSON file.

A section that is missing from the file is left as it is on import, so a
backup can be trimmed by hand to restore only part of it.
"""
import json
import re
from urllib.parse import unquote
import sqlite3 as database
import time
import traceback
import xml.etree.ElementTree as ET

import xbmc, xbmcaddon, xbmcgui, xbmcvfs

BACKUP_FORMAT = "fentastic-backup"
BACKUP_VERSION = 1
SKIN_ID = "skin.fentastic"
HEADING = "FENtastic Backup"
FOLDER_SETTING = "backup_path"
# Writing this makes Kodi save the skin settings to disk
SAVE_TRIGGER = "backup_stamp"
# State of the moment, or specific to this device: neither saved nor restored
IGNORED_SETTINGS = {
    name.lower()
    for name in (
        FOLDER_SETTING,
        SAVE_TRIGGER,
        "TrailerPlaying",
        "SearchInput",
        "SearchInputEncoded",
        "SearchInputTraktEncoded",
        "DatabaseStatus",
    )
}
APPEARANCE = (
    ("theme", "lookandfeel.skintheme"),
    ("colors", "lookandfeel.skincolors"),
    ("font", "lookandfeel.font"),
    ("zoom", "lookandfeel.skinzoom"),
)
WIDGET_KEYS = (
    "cpath_setting",
    "cpath_path",
    "cpath_header",
    "cpath_type",
    "cpath_label",
)
WIDGET_SETTING = re.compile(
    r"^(movie|tvshow|custom1|custom2|custom3)\.(widget\.([1-9]|10)|main_menu)$"
)
SETTING_NAME = re.compile(r"^[\w.\-]+$")
SEARCH_COLUMNS = (
    "sTitle",
    "sLastExecutedDateTime",
    "sSearchTerm",
    "bSearchInDescription",
    "iGenreType",
    "sStartDateTime",
    "sEndDateTime",
    "bIsCaseSensitive",
    "iMinimumDuration",
    "iMaximumDuration",
    "bIsRadio",
    "iClientId",
    "iChannelUid",
    "bIncludeUnknownGenres",
    "bRemoveDuplicates",
    "bIgnoreFinishedBroadcasts",
    "bIgnoreFutureBroadcasts",
    "bFreeToAirOnly",
    "bIgnorePresentTimers",
    "bIgnorePresentRecordings",
    "iChannelGroup",
)


def log(message):
    xbmc.log("###FENtastic: backup: %s" % message, xbmc.LOGERROR)


def jsonrpc(method, **params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if "error" in response:
        raise RuntimeError("%s: %s" % (method, response["error"].get("message")))
    return response["result"]


def skin_builtin(command, *params):
    """Run a Skin.* builtin with each parameter quoted for Kodi's parser."""
    quoted = ",".join(
        '"%s"' % param.replace("\\", "\\\\").replace('"', '\\"') for param in params
    )
    xbmc.executebuiltin("%s(%s)" % (command, quoted), True)


def join_path(folder, name):
    if folder.endswith(("/", "\\")):
        return folder + name
    return folder + ("\\" if "\\" in folder else "/") + name


# Skin settings


def read_skin_settings():
    """{name: (type, value)} of every skin setting, including unsaved changes."""
    skin_builtin("Skin.SetString", SAVE_TRIGGER, str(time.time()))
    xbmc.sleep(1500)  # Kodi writes the file half a second after a change
    path = "special://profile/addon_data/%s/settings.xml" % SKIN_ID
    with xbmcvfs.File(path) as settings_file:
        content = settings_file.read()
    settings = {}
    for node in ET.fromstring(content.encode("utf-8")).findall("setting"):
        name = node.get("id")
        if not name or name.lower() in IGNORED_SETTINGS:
            continue
        if node.get("type") == "bool":
            settings[name] = ("bool", node.text == "true")
        else:
            settings[name] = ("string", node.text or "")
    return settings


def export_skin_settings():
    settings = read_skin_settings()
    result = {"bools": {}, "strings": {}}
    for name in sorted(settings, key=str.lower):
        kind, value = settings[name]
        result["%ss" % kind][name] = value
    return result


def restore_skin_settings(data):
    current = {name.lower(): item for name, item in read_skin_settings().items()}
    wanted = {}
    for kind, value_type in (("bool", bool), ("string", str)):
        for name, value in data.get("%ss" % kind, {}).items():
            if (
                not SETTING_NAME.match(name)
                or name.lower() in IGNORED_SETTINGS
                or not isinstance(value, value_type)
            ):
                log("skipped skin setting %r" % name)
                continue
            wanted[name.lower()] = (name, kind, value)
    for name, kind, value in wanted.values():
        old = current.get(name.lower())
        if old == (kind, value):
            continue
        if kind == "string":
            skin_builtin("Skin.SetString", name, value)
        elif value:
            skin_builtin("Skin.SetBool", name)
        elif old:
            skin_builtin("Skin.Reset", name)
    # Anything set now but absent from the backup goes back to its default
    for name, (kind, value) in current.items():
        if value and name not in wanted:
            skin_builtin("Skin.Reset", name)
    return len(wanted)


# Font, colours, theme and zoom


def export_appearance():
    return {
        key: jsonrpc("Settings.GetSettingValue", setting=setting)["value"]
        for key, setting in APPEARANCE
    }


def restore_appearance(data, problems):
    for key, setting in APPEARANCE:
        if key not in data:
            continue
        try:
            if jsonrpc("Settings.GetSettingValue", setting=setting)["value"] == data[key]:
                continue
            jsonrpc("Settings.SetSettingValue", setting=setting, value=data[key])
            xbmc.sleep(1000)  # each change reloads the skin
        except RuntimeError as error:
            log(error)
            problems.append("Could not set the skin %s to '%s'." % (key, data[key]))


# Widgets, main menu paths and search history


def export_widgets():
    from modules.cpath_maker import CPaths

    paths = CPaths("movie.widget")
    rows = paths.dbcur.execute(
        "SELECT * FROM custom_paths ORDER BY cpath_setting"
    ).fetchall()
    return [dict(zip(WIDGET_KEYS, row)) for row in rows]


def valid_widget(row):
    if not isinstance(row, dict):
        return False
    values = [row.get(key) for key in WIDGET_KEYS]
    if not all(isinstance(value, str) for value in values):
        return False
    # These characters would break the XML the widgets are written to
    return bool(WIDGET_SETTING.match(values[0])) and not any(
        char in value for value in values[1:4] for char in '"<>'
    )


def restore_widgets(rows, problems):
    from modules.cpath_maker import CPaths, remake_all_cpaths, widget_base_ids

    good = [row for row in rows if valid_widget(row)]
    if len(good) != len(rows):
        problems.append(
            "%s invalid widget entries were skipped." % (len(rows) - len(good))
        )
    paths = CPaths("movie.widget")
    with paths.dbcon:  # one transaction: all rows or none
        paths.dbcur.execute("DELETE FROM custom_paths")
        paths.dbcur.executemany(
            "INSERT OR REPLACE INTO custom_paths VALUES (?, ?, ?, ?, ?)",
            [tuple(row[key] for key in WIDGET_KEYS) for row in good],
        )
    # Categories picked for the previous widgets must not carry over
    home = xbmcgui.Window(10000)
    for base_id in widget_base_ids.values():
        for slot in range(1, 11):
            for name in ("label", "path"):
                home.clearProperty("fentastic.%s.%s" % (base_id + slot, name))
    remake_all_cpaths(silent=True, reload=False)
    return len(good)


def export_search_history():
    from modules.search_utils import SPaths

    return [row[1] for row in SPaths().fetch_all_spaths()]  # newest first


def restore_search_history(terms):
    from modules.search_utils import SPaths

    paths = SPaths()
    terms = [term for term in terms if isinstance(term, str) and term.strip()]
    with paths.dbcon:
        paths.dbcur.execute("DELETE FROM spath")
        paths.dbcur.executemany(
            "INSERT INTO spath (spath) VALUES (?)", [(t,) for t in reversed(terms)]
        )
    paths.refresh_search_history()
    return len(terms)


# Live TV


def pvr_available():
    return xbmc.getCondVisibility("Pvr.HasTVChannels | Pvr.HasRadioChannels")


def get_channels():
    channels = []
    for radio, group in ((False, "alltv"), (True, "allradio")):
        try:
            result = jsonrpc(
                "PVR.GetChannels",
                channelgroupid=group,
                properties=["uniqueid", "clientid"],
            )
        except RuntimeError:
            continue
        for channel in result.get("channels", []):
            channels.append(dict(channel, radio=radio))
    return channels


def get_groups():
    groups = []
    for radio, channeltype in ((False, "tv"), (True, "radio")):
        try:
            result = jsonrpc("PVR.GetChannelGroups", channeltype=channeltype)
        except RuntimeError:
            continue
        for group in result.get("channelgroups", []):
            groups.append(dict(group, radio=radio))
    return groups


def epg_database():
    """Path of Kodi's newest local EPG database, which holds the saved searches."""
    folder = "special://database/"
    versions = [
        (int(match.group(1)), name)
        for name in xbmcvfs.listdir(folder)[1]
        for match in [re.match(r"^Epg(\d+)\.db$", name)]
        if match
    ]
    if not versions:
        return None
    return xbmcvfs.translatePath(folder + max(versions)[1])


def export_saved_searches(channels, groups):
    path = epg_database()
    if not path:
        return []
    connection = database.connect(path, timeout=20)
    try:
        rows = connection.execute(
            "SELECT %s FROM savedsearches ORDER BY idSearch" % ",".join(SEARCH_COLUMNS)
        ).fetchall()
    finally:
        connection.close()
    searches = []
    for row in rows:
        search = dict(zip(SEARCH_COLUMNS, row))
        # Names, because the ids differ from one installation to another
        search["channel_name"] = next(
            (
                c["label"]
                for c in channels
                if c.get("uniqueid") == search["iChannelUid"]
                and c.get("clientid") == search["iClientId"]
            ),
            "",
        )
        search["group_name"] = next(
            (
                g["label"]
                for g in groups
                if g["channelgroupid"] == search["iChannelGroup"]
            ),
            "",
        )
        searches.append(search)
    return searches


def restore_saved_searches(searches, channels, groups, problems):
    path = epg_database()
    if not path:
        problems.append("Saved searches: no local EPG database was found.")
        return 0
    count = 0
    connection = database.connect(path, timeout=20)
    try:
        with connection:
            for saved in searches:
                if not isinstance(saved, dict) or not saved.get("sTitle"):
                    continue
                search = dict(saved)
                radio = bool(search.get("bIsRadio"))
                channel_name = search.get("channel_name")
                if channel_name:
                    channel = find_channel(channels, channel_name, radio)
                    if channel:
                        search["iChannelUid"] = channel["uniqueid"]
                        search["iClientId"] = channel["clientid"]
                    else:
                        search["iChannelUid"] = search["iClientId"] = -1
                        problems.append(
                            "Saved search '%s': channel '%s' not found, it now searches all channels."
                            % (search["sTitle"], channel_name)
                        )
                group_name = search.get("group_name")
                if group_name:
                    search["iChannelGroup"] = next(
                        (
                            g["channelgroupid"]
                            for g in groups
                            if g["label"] == group_name and g["radio"] == radio
                        ),
                        -1,
                    )
                # For columns that were removed from the file by hand
                defaults = {"i": 0, "b": 0, "s": ""}
                for column in ("iClientId", "iChannelUid", "iChannelGroup", "iGenreType"):
                    search.setdefault(column, -1)
                values = [
                    search.get(column, defaults[column[0]]) for column in SEARCH_COLUMNS
                ]
                # A search with the same name is replaced, others are kept
                connection.execute(
                    "DELETE FROM savedsearches WHERE sTitle = ? AND bIsRadio = ?",
                    (search["sTitle"], int(radio)),
                )
                connection.execute(
                    "INSERT INTO savedsearches (%s) VALUES (%s)"
                    % (",".join(SEARCH_COLUMNS), ",".join("?" * len(SEARCH_COLUMNS))),
                    values,
                )
                count += 1
    finally:
        connection.close()
    return count


def find_channel(channels, name, radio):
    return next(
        (c for c in channels if c["label"] == name and c["radio"] == radio), None
    )


def export_timers(channels):
    result = jsonrpc(
        "PVR.GetTimers",
        properties=[
            "title",
            "channelid",
            "isradio",
            "istimerrule",
            "ismanual",
            "isreminder",
            "starttime",
            "endtime",
            "epgsearchstring",
        ],
    )
    names = {c["channelid"]: c["label"] for c in channels}
    timers = []
    for timer in result.get("timers", []):
        channel_id = timer.pop("channelid", -1)
        timer.pop("timerid", None)
        timer.pop("label", None)
        timer["channel_name"] = names.get(channel_id, "")
        timers.append(timer)
    return timers


def find_broadcast(broadcasts, timer):
    """The programme in the guide that a saved timer belongs to."""
    if timer.get("istimerrule"):
        titles = {timer.get("title"), timer.get("epgsearchstring")} - {None, ""}
        now = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
        upcoming = [
            b for b in broadcasts if b["title"] in titles and b["starttime"] > now
        ]
        same_time = [
            b
            for b in upcoming
            if b["starttime"][11:] == str(timer.get("starttime", ""))[11:]
        ]
        return (same_time or upcoming or [None])[0]
    return next(
        (
            b
            for b in broadcasts
            if b["title"] == timer.get("title")
            and b["starttime"] == timer.get("starttime")
        ),
        None,
    )


def restore_timers(timers, channels, problems):
    """Returns (added, already there). Timers are only ever added."""
    added = existing = 0
    now = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    guides = {}
    timers = [t for t in timers if isinstance(t, dict) and t.get("title")]
    # Rules first: they create some of the single timers themselves
    for timer in sorted(timers, key=lambda t: not t.get("istimerrule")):
        rule = bool(timer.get("istimerrule"))
        reminder = bool(timer.get("isreminder"))
        if not rule and str(timer.get("endtime", "")) <= now:
            continue  # it is over
        title = timer["title"]
        channel = find_channel(
            channels, timer.get("channel_name"), bool(timer.get("isradio"))
        )
        if not channel:
            problems.append("Timer '%s': its channel was not found." % title)
            continue
        channel_id = channel["channelid"]
        # Re-read after a change, to see which programmes now have a timer
        if channel_id not in guides:
            try:
                guides[channel_id] = jsonrpc(
                    "PVR.GetBroadcasts",
                    channelid=channel_id,
                    properties=[
                        "title",
                        "starttime",
                        "hastimer",
                        "hastimerrule",
                        "hasreminder",
                    ],
                ).get("broadcasts", [])
            except RuntimeError as error:
                log(error)
                guides[channel_id] = []
        broadcast = find_broadcast(guides[channel_id], timer)
        if not broadcast:
            problems.append("Timer '%s': not found in the TV guide." % title)
            continue
        flag = "hasreminder" if reminder else "hastimer"
        if broadcast.get(flag) and (not rule or broadcast.get("hastimerrule")):
            existing += 1
            continue
        try:
            jsonrpc(
                "PVR.AddTimer",
                broadcastid=broadcast["broadcastid"],
                timerrule=rule,
                reminder=reminder,
            )
            added += 1
            guides.pop(channel_id)
            xbmc.sleep(500)
        except RuntimeError as error:
            log(error)
            problems.append("Timer '%s': Kodi could not create it." % title)
    return added, existing


# Add-ons a backup depends on

ADDON_URL = re.compile(
    r"(?:plugin://|script://|resource://|special://home/addons/)([\w\-]+(?:\.[\w\-]+)+)"
)
ADDON_KINDS = ("plugin", "script", "resource", "service", "weather", "pvr")


def addon_ids(text):
    # Unquoted as well, for add-on paths nested inside another path
    ids = ADDON_URL.findall(text) + ADDON_URL.findall(unquote(text))
    return {i for i in ids if i.split(".")[0] in ADDON_KINDS}


def search_provider_addons(provider):
    """The add-ons the skin's search results use for this provider."""
    path = "special://home/addons/%s/xml/Variables.xml" % SKIN_ID
    with xbmcvfs.File(path) as variables:
        root = ET.fromstring(variables.read().encode("utf-8"))
    condition = "Skin.String(current_search_provider),%s)" % provider
    ids = set()
    for variable in root.iter("variable"):
        if not variable.get("name", "").startswith("SearchProvider"):
            continue
        for value in variable.findall("value"):
            if condition in value.get("condition", ""):
                ids |= addon_ids(value.text or "")
    return ids


def required_addons(data):
    """{add-on id: what needs it}, worked out from the contents of a backup."""
    needed = {}

    def need(ids, reason):
        for addon_id in ids:
            reasons = needed.setdefault(addon_id, [])
            if reason not in reasons:
                reasons.append(reason)

    need((SKIN_ID, "script.fentastic.helper"), "skin")
    for row in data.get("widgets", []):
        if isinstance(row, dict):
            is_menu = str(row.get("cpath_setting", "")).endswith("main_menu")
            need(
                addon_ids(str(row.get("cpath_path", ""))),
                "main menu" if is_menu else "widgets",
            )
    settings = data.get("skin_settings", {})
    strings, bools = settings.get("strings", {}), settings.get("bools", {})
    for value in strings.values():
        need(addon_ids(str(value)), "skin settings")
    provider = str(strings.get("current_search_provider", ""))
    # 0 is set automatically, so it only counts once something was searched
    if provider and (provider != "0" or data.get("search_history")):
        try:
            need(search_provider_addons(provider), "search")
        except Exception:
            log(traceback.format_exc())
    if bools.get("Enable.OneClickTrailers"):
        need(("plugin.video.youtube",), "one click trailers")
    if bools.get("show_mediaflags"):
        colour = "coloured" if bools.get("Disable.ColorStudio") else "white"
        need(("resource.images.studios.%s" % colour,), "studio media flags")
    need(data.get("live_tv", {}).get("pvr_addons", []), "Live TV")
    return {k: v for k, v in needed.items() if isinstance(k, str)}


def addon_details(addon_id):
    """(name, enabled) of an installed add-on, or None if it is not installed."""
    try:
        addon = jsonrpc(
            "Addons.GetAddonDetails",
            addonid=addon_id,
            properties=["name", "enabled"],
        )["addon"]
    except RuntimeError:
        return None
    return addon["name"], addon["enabled"]


def enabled_pvr_addons():
    result = jsonrpc("Addons.GetAddons", type="kodi.pvrclient", enabled=True)
    return [addon["addonid"] for addon in result.get("addons", [])]


def addon_names(data):
    """Saved in the backup, to name add-ons that are missing when importing."""
    names = {}
    for addon_id in sorted(required_addons(data)):
        details = addon_details(addon_id)
        if details:
            names[addon_id] = details[0]
    return names


class ReadyCheckDialog(xbmcgui.WindowXMLDialog):
    """One page with the add-on list and the choice to import. XML is in the skin."""

    text = warning = accept_label = ""
    accepted = False

    def onInit(self):
        self.getControl(5).setText(self.text)
        self.getControl(6).setText(self.warning)
        self.getControl(11).setLabel(self.accept_label)

    def onClick(self, control_id):
        if control_id in (10, 11):
            self.accepted = control_id == 11
            self.close()


def ready_check(data):
    """Shows the needed add-ons. Returns True if the user wants to import."""
    names = data.get("addons", {})
    rows = []
    for addon_id, reasons in required_addons(data).items():
        details = addon_details(addon_id)
        if not details:
            rank, color, status = 0, "red", "missing"
            name = names.get(addon_id, addon_id)
        elif not details[1]:
            rank, color, status = 1, "orange", "installed, but disabled"
            name = details[0]
        else:
            rank, color, status = 2, "limegreen", "installed"
            name = details[0]
        rows.append((rank, name.lower(), color, name, status, ", ".join(reasons)))
    live_tv = data.get("live_tv", {})
    # A backup without the list of PVR add-ons still needs one for its Live TV
    if (live_tv.get("saved_searches") or live_tv.get("timers")) and not live_tv.get(
        "pvr_addons"
    ):
        ready = bool(enabled_pvr_addons())
        rows.append(
            (
                2 if ready else 0,
                "pvr",
                "limegreen" if ready else "red",
                "A PVR add-on",
                "installed" if ready else "missing",
                "Live TV",
            )
        )
    lines = [
        "[COLOR %s]%s - %s[/COLOR]  (%s)" % (color, name, status, reasons)
        for rank, key, color, name, status, reasons in sorted(rows)
    ]
    dialog = ReadyCheckDialog(
        "script-backup-ready-check.xml",
        xbmcaddon.Addon().getAddonInfo("path"),
    )
    dialog.text = "%s %s:\n\n%s" % (
        xbmc.getInfoLabel("$LOCALIZE[31757]") or "Add-ons needed by the backup from",
        data.get("created", xbmc.getInfoLabel("$LOCALIZE[31763]") or "an unknown date"),
        "\n".join(lines),
    )
    if all(row[0] == 2 for row in rows):
        first = xbmc.getInfoLabel("$LOCALIZE[31761]") or "Everything needed is installed."
        dialog.accept_label = xbmc.getInfoLabel("$LOCALIZE[31762]") or "Import"
    else:
        first = "[COLOR red]%s[/COLOR]" % (
            xbmc.getInfoLabel("$LOCALIZE[31758]")
            or "Not everything is ready. Import at your own risk?"
        )
        dialog.accept_label = xbmc.getInfoLabel("$LOCALIZE[31760]") or "Import anyway"
    dialog.warning = "%s\n%s" % (
        first,
        xbmc.getInfoLabel("$LOCALIZE[31759]")
        or "Your settings, widgets and search history will be replaced.",
    )
    dialog.doModal()
    accepted = dialog.accepted
    del dialog
    return accepted


def export_live_tv():
    channels, groups = get_channels(), get_groups()
    return {
        "pvr_addons": enabled_pvr_addons(),
        "saved_searches": export_saved_searches(channels, groups),
        "timers": export_timers(channels),
    }


# Files and dialogs


def choose_folder():
    """Returns the chosen folder, or an empty string if cancelled."""
    current = xbmc.getInfoLabel("Skin.String(%s)" % FOLDER_SETTING)
    folder = xbmcgui.Dialog().browseSingle(
        3, "Choose backup folder", "files", "", False, False, current
    )
    # Kodi returns the starting folder when the browser is cancelled
    if folder and folder != current:
        skin_builtin("Skin.SetString", FOLDER_SETTING, folder)
    return folder


def backup_folder():
    return xbmc.getInfoLabel("Skin.String(%s)" % FOLDER_SETTING) or choose_folder()


def build_backup(problems):
    data = {
        "format": BACKUP_FORMAT,
        "version": BACKUP_VERSION,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "skin_version": xbmc.getInfoLabel("System.AddonVersion(%s)" % SKIN_ID),
    }
    sections = [
        ("appearance", export_appearance),
        ("skin_settings", export_skin_settings),
        ("widgets", export_widgets),
        ("search_history", export_search_history),
    ]
    if pvr_available():
        sections.append(("live_tv", export_live_tv))
    for name, export in sections:
        try:
            data[name] = export()
        except Exception:
            log(traceback.format_exc())
            problems.append("The %s section could not be saved." % name)
    data["addons"] = addon_names(data)
    return data


def write_backup(path, data):
    content = json.dumps(data, indent=2, ensure_ascii=False)
    with xbmcvfs.File(path, "w") as backup_file:
        return bool(backup_file.write(bytearray(content, "utf-8")))


def read_backup(path):
    with xbmcvfs.File(path) as backup_file:
        content = bytes(backup_file.readBytes())
    # utf-8-sig: some editors add a byte order mark
    data = json.loads(content.decode("utf-8-sig"))
    if not isinstance(data, dict) or data.get("format") != BACKUP_FORMAT:
        raise ValueError("This is not a FENtastic backup file.")
    if data.get("version") != BACKUP_VERSION:
        raise ValueError("Unsupported backup version: %s" % data.get("version"))
    for name, expected in (
        ("appearance", dict),
        ("skin_settings", dict),
        ("widgets", list),
        ("search_history", list),
        ("live_tv", dict),
        ("addons", dict),
    ):
        if name in data and not isinstance(data[name], expected):
            raise ValueError("The '%s' section has the wrong form." % name)
    for name in ("bools", "strings"):
        if not isinstance(data.get("skin_settings", {}).get(name, {}), dict):
            raise ValueError("The skin_settings section has the wrong form.")
    for name in ("saved_searches", "timers"):
        if not isinstance(data.get("live_tv", {}).get(name, []), list):
            raise ValueError("The live_tv section has the wrong form.")
    return data


def show_result(lines, problems):
    text = "\n".join(lines)
    if problems:
        text += "\n\n[B]Please note[/B]\n" + "\n".join(problems)
    if problems or len(lines) > 3:  # the OK dialog only shows three lines
        xbmcgui.Dialog().textviewer(HEADING, text)
    else:
        xbmcgui.Dialog().ok(HEADING, text)


def export_backup():
    folder = backup_folder()
    if not folder:
        return
    problems = []
    data = build_backup(problems)
    path = join_path(folder, "fentastic_backup_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
    if not write_backup(path, data):
        xbmcgui.Dialog().ok(
            HEADING, "Could not write to the backup folder.\nPlease choose another one."
        )
        return
    show_result(["Backup saved as", path], problems)


def import_backup():
    folder = xbmc.getInfoLabel("Skin.String(%s)" % FOLDER_SETTING)
    dialog = xbmcgui.Dialog()
    path = dialog.browseSingle(
        1, "Choose backup file", "files", ".json", False, False, folder
    )
    if not path or not path.lower().endswith(".json"):
        return
    try:
        data = read_backup(path)
    except (ValueError, UnicodeError) as error:
        dialog.ok(HEADING, "The backup was not imported.\n%s" % error)
        return
    if not ready_check(data):
        return
    lines, problems = [], []
    progress = xbmcgui.DialogProgressBG()
    progress.create(HEADING, "Restoring...")
    try:
        # A way back, next to the other backups
        if folder and not write_backup(
            join_path(folder, "fentastic_before_import.json"), build_backup([])
        ):
            log("could not save the current state before importing")
        restore_sections(data, lines, problems)
    finally:
        progress.close()
    show_result(["Backup restored."] + lines, problems)


def restore_sections(data, lines, problems):
    def run(name, function):
        # A failing section must not stop the others
        try:
            function()
        except Exception:
            log(traceback.format_exc())
            problems.append("The %s section could not be restored." % name)

    def widgets():
        count = restore_widgets(data["widgets"], problems)
        lines.append("Widgets and menu paths: %s" % count)

    def history():
        lines.append(
            "Search history entries: %s"
            % restore_search_history(data["search_history"])
        )

    def live_tv():
        if not pvr_available():
            problems.append(
                "Live TV was skipped: enable your PVR add-on, then import again."
            )
            return
        channels, groups = get_channels(), get_groups()
        saved = restore_saved_searches(
            data["live_tv"].get("saved_searches", []), channels, groups, problems
        )
        added, existing = restore_timers(
            data["live_tv"].get("timers", []), channels, problems
        )
        lines.append("Saved searches: %s" % saved)
        lines.append("Timers added: %s (already there: %s)" % (added, existing))

    def skin_settings():
        lines.append("Skin settings: %s" % restore_skin_settings(data["skin_settings"]))

    # Skin settings come after the widgets, which write menu labels themselves
    for name, function in (
        ("widgets", widgets),
        ("search_history", history),
        ("live_tv", live_tv),
        ("skin_settings", skin_settings),
    ):
        if name in data:
            run(name, function)
    if "appearance" in data:
        run("appearance", lambda: restore_appearance(data["appearance"], problems))
    run("reload", reload_after_restore)


def reload_after_restore():
    from modules.cpath_maker import starting_widgets
    from modules.custom_actions import modify_keymap

    xbmc.sleep(1000)  # let Kodi save the skin settings first
    modify_keymap()  # touch mode and one click trailers may have changed
    xbmc.executebuiltin("ReloadSkin()", True)
    xbmc.sleep(500)
    starting_widgets()
