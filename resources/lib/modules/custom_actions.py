import xbmc, xbmcgui, xbmcvfs
import xml.etree.ElementTree as ET
from xml.dom import minidom

KEYMAP_LOCATION = "special://userdata/keymaps/"
POSSIBLE_KEYMAP_NAMES = ["gen.xml", "keyboard.xml", "keymap.xml"]
TOUCH_KEYMAP_LOCATION = "special://profile/keymaps/script.fentastic.helper.touch.xml"
TOUCH_KEYMAP_MARKER = "managed by script.fentastic.helper"
TOUCH_KEYMAP_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<!-- {marker} -->
<keymap>
  <Home>
    <touch>
      <longpress>Info</longpress>
      <swipe direction="left">Left</swipe>
      <swipe direction="right">Right</swipe>
      <swipe direction="up">Up</swipe>
      <swipe direction="down">Down</swipe>
    </touch>
  </Home>
  <!-- Search results (window 1121) has no scroll bar, so it needs these too -->
  <window1121>
    <touch>
      <swipe direction="up">Up</swipe>
      <swipe direction="down">Down</swipe>
    </touch>
  </window1121>
  <tvguide>
    <touch>
      <tap>Select</tap>
      <swipe direction="left">Left</swipe>
      <swipe direction="right">Right</swipe>
    </touch>
  </tvguide>
</keymap>
""".format(marker=TOUCH_KEYMAP_MARKER)


def set_image():
    image_file = xbmcgui.Dialog().browse(
        2, "Choose Custom Background Image", "network", ".jpg|.png|.bmp", False, False
    )
    if image_file:
        xbmc.executebuiltin("Skin.SetString(CustomBackground,%s)" % image_file)


def fix_black_screen():
    if xbmc.getCondVisibility("Skin.HasSetting(TrailerPlaying)"):
        xbmc.executebuiltin("Skin.ToggleSetting(TrailerPlaying)")


def watch_epg_group_changes():
    if xbmc.getCondVisibility("Skin.HasSetting(DisableGuideCurrentTimeFocus)"):
        return

    window_id = 10702
    window = xbmcgui.Window(window_id)
    monitor = xbmc.Monitor()
    previous_group = None
    pending_group = None
    stable_time = 0

    while not monitor.abortRequested() and xbmc.getCondVisibility(
        "Window.IsVisible(MyPVRGuide.xml)"
    ):
        group = (
            xbmc.getInfoLabel("Container(11).CurrentItem"),
            xbmc.getInfoLabel("Container(11).ListItem.Label"),
        )
        if group[0] and group[1]:
            if previous_group is None:
                if group != pending_group:
                    pending_group = group
                    stable_time = 0
                else:
                    stable_time += 0.1
                    if (
                        stable_time >= 0.7
                        and xbmcgui.getCurrentWindowId() == window_id
                    ):
                        xbmc.executebuiltin(
                            "PVR.EpgGridControl(CurrentProgramme)"
                        )
                        previous_group = group
                        pending_group = None
                        stable_time = 0
            elif group != previous_group:
                if group != pending_group:
                    pending_group = group
                    stable_time = 0
                else:
                    stable_time += 0.1
                    if stable_time >= 0.4 and xbmcgui.getCurrentWindowId() == window_id:
                        xbmc.executebuiltin(
                            "PVR.EpgGridControl(CurrentProgramme)"
                        )
                        previous_group = group
                        pending_group = None
                        stable_time = 0
            else:
                pending_group = None
                stable_time = 0

        if monitor.waitForAbort(0.1):
            break


# def get_current_keymap_path():
#     for keymap_name in POSSIBLE_KEYMAP_NAMES:
#         keymap_path = xbmcvfs.translatePath(KEYMAP_LOCATION + keymap_name)
#         if xbmcvfs.exists(keymap_path):
#             return keymap_path
#     return None


def make_backup(keymap_path):
    backup_path = f"{keymap_path}.backup"
    if not xbmcvfs.exists(backup_path):
        xbmcvfs.copy(keymap_path, backup_path)


def restore_from_backup(keymap_path):
    backup_path = f"{keymap_path}.backup"
    if xbmcvfs.exists(backup_path):
        xbmcvfs.delete(keymap_path)
        xbmcvfs.rename(backup_path, keymap_path)


def get_all_existing_keymap_paths():
    existing_paths = []
    for name in POSSIBLE_KEYMAP_NAMES:
        path = xbmcvfs.translatePath(f"special://profile/keymaps/{name}")
        if xbmcvfs.exists(path):
            existing_paths.append(path)
    return existing_paths


def create_new_keymap_file():
    default_keymap_name = "gen.xml"
    new_keymap_path = xbmcvfs.translatePath(f"{KEYMAP_LOCATION}{default_keymap_name}")
    root = ET.Element("keymap")
    tree = ET.ElementTree(root)
    tree.write(new_keymap_path)
    return new_keymap_path


def update_touch_keymap():
    keymap_path = xbmcvfs.translatePath(TOUCH_KEYMAP_LOCATION)
    if xbmc.getCondVisibility("Skin.HasSetting(touchmode)"):
        if xbmcvfs.exists(keymap_path):
            with xbmcvfs.File(keymap_path, "r") as keymap_file:
                existing_content = keymap_file.read()
            if TOUCH_KEYMAP_MARKER not in existing_content:
                xbmc.log(
                    "FENtastic touch keymap already exists and is not managed by this addon",
                    xbmc.LOGERROR,
                )
                return
            if existing_content == TOUCH_KEYMAP_CONTENT:
                return
        else:
            keymap_directory = xbmcvfs.translatePath("special://profile/keymaps/")
            if not xbmcvfs.exists(keymap_directory) and not xbmcvfs.mkdir(
                keymap_directory
            ):
                raise OSError("Unable to create Kodi keymaps directory")
        with xbmcvfs.File(keymap_path, "w") as keymap_file:
            keymap_file.write(TOUCH_KEYMAP_CONTENT)
    elif xbmcvfs.exists(keymap_path):
        with xbmcvfs.File(keymap_path, "r") as keymap_file:
            existing_content = keymap_file.read()
        if TOUCH_KEYMAP_MARKER not in existing_content:
            xbmc.log(
                "FENtastic touch keymap exists but is not managed by this addon; leaving it unchanged",
                xbmc.LOGERROR,
            )
            return
        xbmcvfs.delete(keymap_path)


# def get_parent_map(tree):
#     return {c: p for p in tree.iter() for c in p}


def modify_keymap():
    keymap_paths = get_all_existing_keymap_paths()
    if not keymap_paths:
        new_keymap_path = create_new_keymap_file()
        keymap_paths = [new_keymap_path]
    setting_value = xbmc.getCondVisibility("Skin.HasSetting(Enable.OneClickTrailers)")
    for keymap_path in keymap_paths:
        if not setting_value:
            restore_from_backup(keymap_path)
            continue
        make_backup(keymap_path)
        tree = ET.parse(keymap_path)
        root = tree.getroot()

        def has_play_trailer_tag(tag):
            return tag.text == "RunScript(script.fentastic.helper, mode=play_trailer)"

        play_pause_tags = root.findall(".//play_pause[@mod='longpress']")
        t_key_tags = root.findall(".//t")
        global_tag = root.find("global")
        if global_tag is None:
            global_tag = ET.SubElement(root, "global")
        keyboard_tag = global_tag.find("keyboard")
        if keyboard_tag is None:
            keyboard_tag = ET.SubElement(global_tag, "keyboard")
        if setting_value:
            if t_key_tags:
                t_key_tags[
                    0
                ].text = "RunScript(script.fentastic.helper, mode=play_trailer)"
                for tag in t_key_tags[1:]:
                    keyboard_tag.remove(tag)
            else:
                t_key_tag = ET.SubElement(keyboard_tag, "t")
                t_key_tag.text = "RunScript(script.fentastic.helper, mode=play_trailer)"
            if play_pause_tags:
                play_pause_tags[
                    0
                ].text = "RunScript(script.fentastic.helper, mode=play_trailer)"
                for tag in play_pause_tags[1:]:
                    keyboard_tag.remove(tag)
            else:
                play_pause_tag = ET.SubElement(
                    keyboard_tag, "play_pause", mod="longpress"
                )
                play_pause_tag.text = (
                    "RunScript(script.fentastic.helper, mode=play_trailer)"
                )
        else:
            for tag_list in [play_pause_tags, t_key_tags]:
                for tag in tag_list:
                    if has_play_trailer_tag(tag):
                        keyboard_tag.remove(tag)
        xml_string = ET.tostring(root, encoding="utf-8").decode("utf-8")
        pretty_xml = minidom.parseString(xml_string).toprettyxml(indent="  ")
        pretty_xml = "\n".join(
            [line for line in pretty_xml.split("\n") if line.strip()]
        )
        with xbmcvfs.File(keymap_path, "w") as xml_file:
            xml_file.write(pretty_xml)
    update_touch_keymap()
    xbmc.executebuiltin("Action(reloadkeymaps)")
