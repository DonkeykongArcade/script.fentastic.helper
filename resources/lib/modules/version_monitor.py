# -*- coding: utf-8 -*-
import xbmc
from xbmcgui import Window
from xbmc import sleep, getInfoLabel
from xbmcvfs import translatePath
from xbmcaddon import Addon
import json
import os
import traceback

window = Window(10000)

PROFILE_PATH = os.path.join(
    translatePath("special://userdata/addon_data/script.fentastic.helper"),
    "current_profile.json",
)
VERSION_PATH = os.path.join(os.path.dirname(PROFILE_PATH), "installed_version.json")


def check_for_update(skin_id):
    installed_version = Addon(id=skin_id).getAddonInfo("version")
    saved_version = get_saved_version()
    if saved_version == installed_version:
        return
    from modules.cpath_maker import remake_all_cpaths

    # Saved first, so the skin reload doesn't start a second remake
    save_version(installed_version)
    try:
        sleep(1000)
        # The skin reload that follows also runs starting_widgets()
        remake_all_cpaths(silent=True)
    except Exception:
        save_version(saved_version)  # try again on the next Home visit
        raise


def get_saved_version():
    try:
        with open(VERSION_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return ""


def save_version(version):
    os.makedirs(os.path.dirname(VERSION_PATH), exist_ok=True)
    with open(VERSION_PATH, "w") as f:
        json.dump(version, f)


def set_current_profile(skin_id, current_profile):
    dir_path = os.path.dirname(PROFILE_PATH)
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
    with open(PROFILE_PATH, "w") as f:
        json.dump(current_profile, f)
    window.setProperty("%s.current_profile" % skin_id, current_profile)


def check_for_profile_change(skin_id):
    current_profile = getInfoLabel("System.ProfileName")
    saved_profile = window.getProperty("%s.current_profile" % skin_id)
    try:
        with open(PROFILE_PATH, "r") as f:
            saved_profile = json.load(f)
    except FileNotFoundError:
        saved_profile = None
    if not saved_profile:
        set_current_profile(skin_id, current_profile)
        return
    if saved_profile == current_profile:
        return
    from modules.cpath_maker import remake_all_cpaths

    set_current_profile(skin_id, current_profile)
    sleep(200)
    remake_all_cpaths(silent=True)


def home_startup(skin_id):
    """Everything Home needs on each visit, in one interpreter instead of five."""
    from modules.cpath_maker import ensure_main_menu_touch_actions
    from modules.custom_actions import modify_keymap

    steps = [modify_keymap]
    if xbmc.getCondVisibility("Skin.HasSetting(firsttimerun)"):
        steps.append(lambda: check_for_update(skin_id))
    steps.append(lambda: check_for_profile_change(skin_id))
    steps.append(ensure_main_menu_touch_actions)
    for step in steps:
        # A failing step must not stop the others
        try:
            step()
        except Exception:
            xbmc.log(
                "###FENtastic: home startup: %s" % traceback.format_exc(),
                xbmc.LOGERROR,
            )
