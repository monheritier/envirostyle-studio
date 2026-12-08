"""Optional user-triggered local inference; runs off the GUI thread."""
from qgis.PyQt.QtCore import QThread, pyqtSignal
from .envirostyle.local_llm import tag_with_local_ollama


class OllamaPromptWorker(QThread):
    proposed = pyqtSignal(object)
    problem = pyqtSignal(str)

    def __init__(self, prompt, parent=None):
        super().__init__(parent)
        self.prompt = str(prompt)[:400]

    def run(self):
        try:
            from .qgis_http import post_json
            self.proposed.emit(tag_with_local_ollama(self.prompt, post=post_json))
        except Exception as exc:
            self.problem.emit(str(exc))
