# -*- coding: utf-8 -*-
import json
import time

import xbmc
import xbmcgui

# from modules.logger import logger


def _json_rpc(method):
    request = json.dumps({"jsonrpc": "2.0", "method": method, "id": 1})
    response_text = xbmc.executeJSONRPC(request)
    try:
        response = json.loads(response_text)
    except (TypeError, ValueError) as error:
        raise RuntimeError("Invalid response from Kodi JSON-RPC") from error

    if not isinstance(response, dict):
        raise RuntimeError("Invalid response from Kodi JSON-RPC")
    if "error" in response:
        error = response["error"]
        message = error.get("message", "Kodi JSON-RPC error")
        raise RuntimeError(message)
    return response.get("result")


def _wait_for_window(window_id, active, timeout=5):
    condition = "Window.IsActive(%s)" % window_id
    deadline = time.time() + timeout
    while time.time() < deadline:
        if bool(xbmc.getCondVisibility(condition)) == active:
            return True
        xbmc.sleep(100)
    return bool(xbmc.getCondVisibility(condition)) == active


def _open_current_profile_editor(setting):
    current_profile = _json_rpc("Profiles.GetCurrentProfile")
    profiles = _json_rpc("Profiles.GetProfiles")
    if not isinstance(current_profile, dict) or not isinstance(profiles, dict):
        raise RuntimeError("Kodi did not return profile information")

    current_name = current_profile.get("label")
    profile_list = profiles.get("profiles")
    if not current_name or not isinstance(profile_list, list):
        raise RuntimeError("Kodi returned incomplete profile information")

    profile_index = next(
        (
            index
            for index, profile in enumerate(profile_list)
            if profile.get("label") == current_name
        ),
        None,
    )
    if profile_index is None:
        raise RuntimeError("Could not find the active Kodi profile")

    xbmc.executebuiltin("ActivateWindow(Profiles)")
    if not _wait_for_window(10034, True):
        raise RuntimeError("Kodi did not open profile settings")
    xbmc.executebuiltin("SetFocus(9000,1,absolute)")
    if not _wait_for_condition("Control.IsVisible(2)"):
        raise RuntimeError("Kodi did not show the profile list")
    xbmc.executebuiltin("SetFocus(2,%s,absolute)" % profile_index)
    xbmc.executebuiltin("Action(Select)")
    if not _wait_for_window(10130, True):
        raise RuntimeError("Kodi did not open the profile editor")
    if setting == "image":
        xbmc.executebuiltin("Action(Down)")
    xbmc.executebuiltin("Action(Select)")
    while xbmc.getCondVisibility("Window.IsActive(10130)"):
        xbmc.sleep(250)
    xbmc.executebuiltin("ActivateWindow(Home)")


def _wait_for_condition(condition, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if xbmc.getCondVisibility(condition):
            return True
        xbmc.sleep(100)
    return bool(xbmc.getCondVisibility(condition))


def show_profile_context_menu(params):
    dialog = xbmcgui.Dialog()
    xbmc.executebuiltin("Skin.SetBool(ProfileOptionsOpen)")
    xbmc.executebuiltin("SetProperty(fentastic.dialog_focus_suppressed,true,home)")
    try:
        choice = dialog.select(
            "Profile Options",
            [
                xbmc.getLocalizedString(20093),
                xbmc.getLocalizedString(20065),
                xbmc.getLocalizedString(20126),
            ]
        )
    finally:
        try:
            xbmc.sleep(250)
        finally:
            xbmc.executebuiltin("Skin.Reset(ProfileOptionsOpen)")
            xbmc.executebuiltin("ClearProperty(fentastic.dialog_focus_suppressed,home)")

    if choice in (0, 1):
        try:
            _open_current_profile_editor("name" if choice == 0 else "image")
        except (RuntimeError, ValueError, TypeError) as error:
            xbmc.log(
                "FENtastic Helper: Unable to open profile editor: %s" % error,
                xbmc.LOGERROR,
            )
            dialog.notification(
                "FENtastic",
                "Unable to open profile settings.",
                xbmcgui.NOTIFICATION_ERROR,
            )
    elif choice == 2:
        xbmc.executebuiltin("System.LogOff")


def person_search(params):
    return xbmc.executebuiltin(
        "RunPlugin(plugin://plugin.video.fen/?mode=person_search_choice&query=%s)"
        % params["query"]
    )


def show_power_menu(params):
    xbmc.executebuiltin("SetProperty(fentastic.dialog_focus_suppressed,true,home)")
    try:
        xbmc.executebuiltin("ActivateWindow(shutdownmenu)")
        if _wait_for_window(10111, True):
            while xbmc.getCondVisibility("Window.IsActive(10111)"):
                xbmc.sleep(100)
            if xbmc.getCondVisibility("Window.IsActive(home)"):
                xbmc.sleep(250)
    finally:
        xbmc.executebuiltin("ClearProperty(fentastic.dialog_focus_suppressed,home)")


def extras(params):
    return xbmc.executebuiltin(
        "RunPlugin(%s)" % xbmc.getInfoLabel("ListItem.Property(fen.extras_params)")
    )
