# -*- coding: utf-8 -*-
import sys
from urllib.parse import parse_qsl
import xbmcplugin
from modules.list_filter import list_filtered


def run_plugin():
    handle = int(sys.argv[1])
    params = dict(parse_qsl(sys.argv[2].lstrip("?"), keep_blank_values=True))
    mode = params.get("mode")

    if mode == "filtered":
        list_filtered(handle, sys.argv[2])
        return

    xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)


if __name__ == "__main__":
    run_plugin()
