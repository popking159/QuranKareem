from Plugins.Plugin import PluginDescriptor

PLUGIN_NAME = "QuranKareem"
PLUGIN_VERSION = "2.1.0"


def main(session, **kwargs):
    from .screens import QuranMainScreen
    session.open(QuranMainScreen)


def menu(menuid, **kwargs):
    if menuid == "mainmenu":
        return [(PLUGIN_NAME, main, "qurankareem_browser", 50)]
    return []


def Plugins(**kwargs):
    from .skins import PLUGIN_LOGO, register_fonts
    register_fonts()
    return [
        PluginDescriptor(
            name=PLUGIN_NAME,
            description="Browse & Listen to Quran Kareem",
            where=PluginDescriptor.WHERE_PLUGINMENU,
            icon=PLUGIN_LOGO,
            fnc=main
        ),
        PluginDescriptor(
            name=PLUGIN_NAME,
            description="Browse & Listen to Quran Kareem",
            where=PluginDescriptor.WHERE_MENU,
            fnc=menu
        ),
    ]
