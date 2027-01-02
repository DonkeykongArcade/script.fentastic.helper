import random, time
import xbmc, xbmcgui

# name: (seconds on screen, shortest pause, longest pause)
CRITTERS = {"mouse": (11, 20, 70), "bat": (7, 15, 50)}
# the values the skin has an animation for; the bat has four flight paths
ROUTES = {
    "mouse": ("left", "right"),
    "bat": tuple("%s%d" % (side, path) for side in ("left", "right") for path in range(1, 5)),
}
# Cats theme: every other "bat" turn is shooting stars instead of birds
SHOOTING_STARS = ("star1", "star2")


def seasonal_critters():
    """Sends the theme's animals (Christmas: snowball and sleigh, Summer: squirrel and bees, Cats: yarn chase and balloon cat) across the screen at random times."""
    monitor = xbmc.Monitor()
    home = xbmcgui.Window(10000)
    now = time.monotonic()
    start = {name: now + random.uniform(5, 20) for name in CRITTERS}
    stop = {}
    stars_next = False
    while not monitor.waitForAbort(1):
        active = xbmc.getCondVisibility(
            "[String.IsEqual(Skin.CurrentTheme,Halloween) | String.IsEqual(Skin.CurrentTheme,Christmas) | String.IsEqual(Skin.CurrentTheme,Summer) | String.IsEqual(Skin.CurrentTheme,Cats)]"
            " + !Player.HasVideo + !System.ScreenSaverActive"
        )
        now = time.monotonic()
        for name, (duration, shortest, longest) in CRITTERS.items():
            if name in stop:
                if not active or now >= stop[name]:
                    home.clearProperty("fentastic.%s" % name)
                    del stop[name]
                    start[name] = now + random.uniform(shortest, longest)
            elif active and now >= start[name]:
                routes = ROUTES[name]
                if name == "bat" and xbmc.getCondVisibility("String.IsEqual(Skin.CurrentTheme,Cats)"):
                    if stars_next:
                        routes = SHOOTING_STARS
                    stars_next = not stars_next
                home.setProperty("fentastic.%s" % name, random.choice(routes))
                stop[name] = now + duration
