# -*- coding: utf-8 -*-
import sys
from urllib.parse import parse_qsl
import xbmc


def routing():
    params = dict(parse_qsl(sys.argv[1], keep_blank_values=True))
    _get = params.get
    mode = _get("mode", "check_for_update")
    if mode == "widget_monitor":
        from modules.widget_utils import widget_monitor

        return widget_monitor(params.get("list_id"))

    if mode == "scroll_category":
        from modules.list_filter import scroll_to_start

        return scroll_to_start(_get("list_id"))

    if mode == "filter_list":
        from modules.list_filter import ask_filter

        return ask_filter(_get("list_id"))

    if mode == "clear_list_filter":
        from modules.list_filter import clear_filter

        return clear_filter(_get("list_id"), focus=True)

    if mode.startswith("actions"):
        from modules import actions

        action_name = mode.partition(".")[2]
        action = getattr(actions, action_name, None)
        if not action_name or not callable(action):
            xbmc.log("FENtastic Helper: Invalid action mode: %s" % mode, xbmc.LOGERROR)
            return
        return action(params)

    if mode == "choose_search_provider":
        from modules.search_utils import choose_search_provider

        return choose_search_provider()

    if mode == "choose_search_widget_style":
        from modules.search_utils import choose_search_widget_style

        return choose_search_widget_style()

    if mode == "prefill_search_rows":
        from modules.search_utils import prefill_stacked_rows

        return prefill_stacked_rows()

    if mode == "home_startup":
        from modules.version_monitor import home_startup

        return home_startup(_get("skin_id"))

    if mode == "check_for_update":
        from modules.version_monitor import check_for_update

        return check_for_update(_get("skin_id"))

    if mode == "check_for_profile_change":
        from modules.version_monitor import check_for_profile_change

        return check_for_profile_change(_get("skin_id"))

    if mode == "manage_widgets":
        from modules.cpath_maker import CPaths

        return CPaths(_get("cpath_setting")).manage_widgets()

    if mode == "manage_main_menu_path":
        from modules.cpath_maker import CPaths

        return CPaths(_get("cpath_setting")).manage_main_menu_path()

    if mode == "starting_widgets":
        from modules.cpath_maker import starting_widgets

        return starting_widgets()

    if mode == "remake_all_cpaths":
        from modules.cpath_maker import remake_all_cpaths

        return remake_all_cpaths()

    if mode == "ensure_main_menu_touch_actions":
        from modules.cpath_maker import ensure_main_menu_touch_actions

        return ensure_main_menu_touch_actions()

    if mode == "search_input":
        from modules.search_utils import SPaths

        return SPaths().search_input()

    if mode == "remove_all_spaths":
        from modules.search_utils import SPaths

        return SPaths().remove_all_spaths()

    if mode == "re_search":
        from modules.search_utils import SPaths

        return SPaths().re_search()

    if mode == "set_api_key":
        from modules.MDbList import set_api_key

        return set_api_key()

    if mode == "delete_all_ratings":
        from modules.MDbList import MDbListAPI

        return MDbListAPI().delete_all_ratings()

    if mode.startswith("backup_"):
        from modules import backup

        actions = {
            "backup_folder": backup.choose_folder,
            "backup_export": backup.export_backup,
            "backup_import": backup.import_backup,
        }
        return actions[mode]()

    if mode == "set_image":
        from modules.custom_actions import set_image

        return set_image()

    if mode == "modify_keymap":
        from modules.custom_actions import modify_keymap

        return modify_keymap()

    if mode == "play_trailer":
        from modules.MDbList import play_trailer

        return play_trailer()

    if mode == "fix_black_screen":
        from modules.custom_actions import fix_black_screen

        return fix_black_screen()

    if mode == "watch_epg_group_changes":
        from modules.custom_actions import watch_epg_group_changes

        return watch_epg_group_changes()
