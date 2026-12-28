# -*- coding: utf-8 -*-
# The search page shows history from window properties, so it needs no add-on
# call to load. The database stays the source of truth.
import xbmcgui

HISTORY_SLOTS = 50  # must match the items in Includes_SearchHistory.xml


def publish(rows):
    """rows: (spath_id, term) tuples, newest first"""
    home = xbmcgui.Window(10000)
    terms = [term for _, term in rows[:HISTORY_SLOTS]]
    for slot in range(HISTORY_SLOTS):
        name = "fentastic.history.%d" % (slot + 1)
        if slot < len(terms):
            home.setProperty(name, terms[slot])
        else:
            home.clearProperty(name)
