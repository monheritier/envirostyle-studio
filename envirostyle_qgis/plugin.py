"""Open EnviroStyle as one centered, modeless design window."""
from pathlib import Path
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from .i18n import (install_translator, remove_translator, tr,
                   language_preference, set_language_preference)


class EnviroStylePlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.studio = None
        self.provider = None
        self.layer_doctor_action = None
        self.layer_doctor_dock = None
        self.sample_action = None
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
        # Share the SAME QGIS menu: do not create a second plugin or submenu.
        self.layer_doctor_action = QAction(tr('Layer Doctor · Qualità dei dati…'), self.iface.mainWindow())
        self.layer_doctor_action.setObjectName('EnviroStyleLayerDoctorAction')
        self.layer_doctor_action.setToolTip(tr('Analizza i dati GIS in sola lettura'))
        self.layer_doctor_action.triggered.connect(self.open_layer_doctor)
        self.iface.addPluginToMenu('EnviroStyle', self.layer_doctor_action)
        self.sample_action = QAction(tr('Apri mappa di esempio…'), self.iface.mainWindow())
        self.sample_action.setObjectName('EnviroStyleSampleProjectAction')
        self.sample_action.setToolTip(tr('Prova EnviroStyle su una città sintetica, senza i tuoi dati'))
        self.sample_action.triggered.connect(self.open_sample_project)
        self.iface.addPluginToMenu('EnviroStyle', self.sample_action)

    def open_sample_project(self):
        """Open a fresh copy of the synthetic demo city, then show the Studio."""
        from qgis.PyQt.QtWidgets import QMessageBox
        from .sample_project import copy_sample, find_sample_dir
        sample_dir = find_sample_dir(Path(__file__).parent)
        if sample_dir is None:
            QMessageBox.warning(self.iface.mainWindow(), 'EnviroStyle',
                                tr('Mappa di esempio non trovata in questa installazione.'))
            return
        # Lets QGIS ask to save the current project; False means the user cancelled.
        if not self.iface.newProject(True):
            return
        try:
            project_path = copy_sample(sample_dir)
        except OSError as exc:
            QMessageBox.warning(self.iface.mainWindow(), 'EnviroStyle',
                                tr('Impossibile preparare la mappa di esempio: ') + str(exc))
            return
        if not self.iface.addProject(str(project_path)):
            return
        if self.studio is not None:
            self.studio.close()
            self.studio.deleteLater()
            self.studio = None
        self.run()

    def run(self):
        if self.studio is None:
            from .studio import EnviroStyleStudio
            self.studio = EnviroStyleStudio(self.iface, self.iface.mainWindow())
            self.studio.on_language_change = self.change_language
            self.studio.on_layer_doctor = self.open_layer_doctor
        self.studio.refresh_layers()
        self.studio.show()
        self.studio.raise_()
        self.studio.activateWindow()

    def open_layer_doctor(self):
        """Show data-quality checks in the real QGIS map while retaining Studio state."""
        from qgis.PyQt.QtCore import Qt
        if self.layer_doctor_dock is None:
            from .layer_doctor.ui.dock import LayerDoctorDock
            dock = LayerDoctorDock(self.iface)
            self.layer_doctor_dock = dock
            dock.on_back_to_studio = self.return_to_studio
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        # Studio is modeless and can cover the QGIS canvas. Hide, do not close,
        # so the user can return with the normal Studio toolbar action.
        if self.studio is not None and self.studio.isVisible():
            self.studio.hide()
        self.layer_doctor_dock.show()
        self.layer_doctor_dock.raise_()
        return self.layer_doctor_dock

    def return_to_studio(self):
        """Restore the same Studio window and its palette state with one click."""
        if self.layer_doctor_dock is not None:
            self.layer_doctor_dock.cancel_scan()
            self.layer_doctor_dock.clear_highlight()
            self.layer_doctor_dock.hide()
        if self.studio is not None:
            # Keep layer, palette and tab exactly as they were. run() would
            # refresh_layers() and may silently replace the user's selection.
            self.studio.show()
            self.studio.raise_()
            self.studio.activateWindow()
        else:
            self.run()

    def change_language(self, language):
        """Save the preference and rebuild the UI without changing map styles."""
        if language == language_preference():
            return
        set_language_preference(language)
        from qgis.PyQt.QtCore import QTimer
        QTimer.singleShot(0, self._rebuild_for_language)

    def _rebuild_for_language(self):
        old = self.studio
        state = {}
        if old is not None:
            state = {
                'geometry': old.saveGeometry(),
                'layer_id': old.layer_choice.currentData(),
                'scope': getattr(old, '_scope', 'layer'),
                'source': getattr(old, '_source', 'palette'),
                'sector': getattr(old, '_sector', 'all'),
                'last_applied': old._last_applied,
                'last_area': getattr(old, '_last_area', None),
                'last_map': getattr(old, '_last_map', False),
                'makeover_transaction': old._makeover_transaction,
                'photo_candidates': getattr(old, '_photo_candidates', []),
                'photo_swatches': getattr(old, '_photo_swatches', None),
                'describe_candidates': getattr(old, '_describe_candidates', []),
                'describe_text': old.describe_input.text(),
            }
            old.close()
            old.deleteLater()
            self.studio = None
        install_translator()
        if not state:
            return
        from .studio import EnviroStyleStudio
        studio = EnviroStyleStudio(self.iface, self.iface.mainWindow())
        studio.on_language_change = self.change_language
        studio.on_layer_doctor = self.open_layer_doctor
        self.studio = studio
        # Keep the undo history intact after changing languages.
        studio._last_applied = state['last_applied']
        studio._last_area = state['last_area']
        studio._last_map = state['last_map']
        studio._makeover_transaction = state['makeover_transaction']
        studio.undo_btn.setEnabled(bool(state['last_applied'] or state['last_area'] or state['last_map']))
        studio.undo_makeover_btn.setEnabled(bool(
            studio._makeover_transaction and studio._makeover_transaction.can_undo))
        choice_index = studio.layer_choice.findData(state['layer_id'])
        if choice_index >= 0:
            studio.layer_choice.setCurrentIndex(choice_index)
        if state['sector'] in studio.sector_buttons:
            studio._set_sector(state['sector'])
        studio._photo_candidates = state['photo_candidates']
        studio._photo_swatches = state['photo_swatches']
        studio._describe_candidates = state['describe_candidates']
        studio.describe_input.setText(state['describe_text'])
        # Do not re-open the file picker when the previous source was a photo.
        if state['source'] == 'describe':
            studio._set_source('describe')
        elif state['source'] == 'photo':
            if studio._photo_candidates:
                studio._set_source('photo')
            else:
                studio._source = 'palette'  # no image should be reopened implicitly
        if state['scope'] == 'map':
            studio._set_scope('map')
        studio._positioned_once = True
        studio.restoreGeometry(state['geometry'])
        studio.show()
        studio._adapt_workspace()
        studio.raise_()
        studio.activateWindow()

    def unload(self):
        if self.sample_action is not None:
            self.iface.removePluginMenu('EnviroStyle', self.sample_action)
            self.sample_action.deleteLater()
            self.sample_action = None
        if self.layer_doctor_action is not None:
            self.iface.removePluginMenu('EnviroStyle', self.layer_doctor_action)
            self.layer_doctor_action.deleteLater()
            self.layer_doctor_action = None
        if self.layer_doctor_dock is not None:
            self.layer_doctor_dock._closing_for_unload = True
            self.layer_doctor_dock.on_back_to_studio = None
            self.layer_doctor_dock.cancel_scan()
            self.layer_doctor_dock.clear_highlight()
            self.iface.removeDockWidget(self.layer_doctor_dock)
            self.layer_doctor_dock.close()
            self.layer_doctor_dock.deleteLater()
            self.layer_doctor_dock = None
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
