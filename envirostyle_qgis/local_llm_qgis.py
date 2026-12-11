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


class StyleInterpretWorker(QThread):
    """Asks the local model what the category values mean (see envirostyle/style_llm.py)."""
    proposed = pyqtSignal(object)
    problem = pyqtSignal(str)

    def __init__(self, layer_name, field, values, parent=None):
        super().__init__(parent)
        self.layer_name, self.field, self.values = str(layer_name), str(field), list(values)

    def run(self):
        try:
            from .qgis_http import post_json
            from .envirostyle.style_llm import ask_local_llm
            self.proposed.emit(ask_local_llm(self.layer_name, self.field, self.values, post=post_json))
        except Exception as exc:
            self.problem.emit(str(exc))
