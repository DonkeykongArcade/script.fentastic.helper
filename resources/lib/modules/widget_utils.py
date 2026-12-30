# -*- coding: utf-8 -*-
import time
import xbmc, xbmcgui

WIDGET_WINDOWS = (10000, 11121)
POLL = 0.1


def widget_monitor(list_id):
    """Follow the focused category and load its stacked row after the set delay."""
    if len(list_id) != 5:
        return
    monitor = xbmc.Monitor()
    try:
        delay = float(xbmc.getInfoLabel("Skin.String(category_widget_delay)")) / 1000
    except ValueError:
        delay = 0.75
    display_delay = (
        xbmc.getInfoLabel("Skin.HasSetting(category_widget_display_delay)") == "True"
    )
    stack_id = list_id + "1"
    # Leaving and re-entering the list starts a new monitor: the older one stops
    home = xbmcgui.Window(10000)
    owner_property = "fentastic.%s.monitor" % list_id
    owner = str(time.time())
    home.setProperty(owner_property, owner)

    def usable(window_id):
        return (
            window_id in WIDGET_WINDOWS
            and home.getProperty(owner_property) == owner
        )

    while not monitor.abortRequested():
        window_id = xbmcgui.getCurrentWindowId()
        if not usable(window_id):
            break
        window = xbmcgui.Window(window_id)
        if monitor.waitForAbort(POLL):
            break
        if list_id != str(window.getFocusId()):
            break
        last_path = window.getProperty("fentastic.%s.path" % list_id)
        cpath_path = xbmc.getInfoLabel("ListItem.FolderPath")
        if (
            not cpath_path
            or last_path == cpath_path
            or xbmc.getCondVisibility("System.HasActiveModalDialog")
        ):
            continue
        stack_control = window.getControl(int(stack_id))
        stack_label_control = window.getControl(int(stack_id + "666"))
        widget_label = xbmc.getInfoLabel("ListItem.Label")

        def still_wanted():
            return (
                list_id == str(window.getFocusId())
                and xbmc.getInfoLabel("ListItem.FolderPath") == cpath_path
                and not xbmc.getCondVisibility("System.HasActiveModalDialog")
                and usable(xbmcgui.getCurrentWindowId())
            )

        deadline = time.monotonic() + delay
        switch_widget = still_wanted()
        while switch_widget:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if display_delay:
                stack_label_control.setLabel(
                    "Loading [COLOR accent_color][B]{}[/B][/COLOR] in [B]{:0.2f}[/B] seconds".format(
                        widget_label, remaining
                    )
                )
            if monitor.waitForAbort(min(POLL, remaining)):
                return
            switch_widget = still_wanted()

        if not switch_widget:
            stack_label_control.setLabel(
                window.getProperty("fentastic.%s.label" % list_id)
            )
            continue
        stack_label_control.setLabel(widget_label)
        window.setProperty("fentastic.%s.label" % list_id, widget_label)
        window.setProperty("fentastic.%s.path" % list_id, cpath_path)
        # A hidden list loads nothing: this tells the row it has content coming
        window.setProperty("fentastic.%s.path" % stack_id, cpath_path)
        window.clearProperty("fentastic.%s.hidden" % stack_id)
        monitor.waitForAbort(0.2)
        update_wait_time = 0
        while (
            xbmc.getCondVisibility("Container(%s).IsUpdating" % stack_id)
            and not update_wait_time > 3
        ):
            monitor.waitForAbort(POLL)
            update_wait_time += POLL
        # Let the row settle before rewinding it, unless the user has moved on
        for _ in range(5):
            if monitor.waitForAbort(POLL) or not still_wanted():
                break
        try:
            stack_control.selectItem(0)
        except RuntimeError:
            pass
