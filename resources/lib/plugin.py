# -*- coding: utf-8 -*-
import sys
from urllib.parse import parse_qsl
import xbmcgui
import xbmcplugin
from modules.search_utils import SPaths
from modules.list_filter import list_filtered


def run_plugin():
    handle = int(sys.argv[1])
    params = dict(parse_qsl(sys.argv[2].lstrip("?"), keep_blank_values=True))
    mode = params.get("mode")

    if mode == "filtered":
        list_filtered(handle, sys.argv[2])
        return

    if mode == "search_history":
        spaths = SPaths().fetch_all_spaths()
        items = []
        for _, spath in spaths:
            list_item = xbmcgui.ListItem(label=spath, offscreen=True)
            items.append(
                ("plugin://script.fentastic.helper/?mode=re_search", list_item, False)
            )
        xbmcplugin.addDirectoryItems(handle, items, len(items))
        xbmcplugin.endOfDirectory(handle, succeeded=True, cacheToDisc=False)
        return

    xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)


if __name__ == "__main__":
    run_plugin()
