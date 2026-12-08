"""Open EnviroStyle as one centered, modeless design window."""
from pathlib import Path
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from .i18n import install_translator, remove_translator, tr


class EnviroStylePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.studio = None
        self.provider = None
        install_translator()   # before any widget is built

    def initProcessing(self):
        from qgis.core import QgsApplication
        from .processing_provider import EnviroStyleProvider
        if self.provider is not None:
            return
        registry = QgsApplication.processingRegistry()
        stale = registry.providerById('envirostyle')   # e.g. after a plugin reload
        if stale is not None:
            registry.removeProvider('envirostyle')   # by id: works even for orphaned wrappers
        provider = EnviroStyleProvider()
        # QGIS deletes the provider itself if registration fails
        self.provider = provider if registry.addProvider(provider) else None

    def initGui(self):
        self.initProcessing()
        self.action = QAction(tr('EnviroStyle Studio') + '...', self.iface.mainWindow())
        self.action.setIcon(QIcon(str(Path(__file__).parent / 'icon.png')))
        self.action.triggered.connect(self.run)
        self.iface.addPluginToMenu('EnviroStyle', self.action)
        self.iface.addToolBarIcon(self.action)

    def run(self):
        if self.studio is None:
            from .studio import EnviroStyleStudio
            self.studio = EnviroStyleStudio(self.iface, self.iface.mainWindow())
        self.studio.refresh_layers()
        self.studio.show()
        self.studio.raise_()
        self.studio.activateWindow()

    def unload(self):
        if self.action:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu('EnviroStyle', self.action)
            self.action = None
        if self.studio:
            self.studio.close()
            self.studio.deleteLater()
            self.studio = None
        if self.provider is not None:
            from qgis.core import QgsApplication
            try:
                QgsApplication.processingRegistry().removeProvider(self.provider)
            except RuntimeError:
                pass   # already removed by QGIS
            self.provider = None
        remove_translator()
