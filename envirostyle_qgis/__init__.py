"""EnviroStyle QGIS plugin (no external Python installation required)."""


def classFactory(iface):
    from .plugin import EnviroStylePlugin
    return EnviroStylePlugin(iface)
