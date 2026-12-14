"""The Krita side: the docker itself, saved settings and "Send to layer"."""
import json

from krita import DockWidget, Krita

from .qt_compat import QtCore, QtWidgets, FMT_ARGB32, image_bytes
from .ui import StudioPanel

MAX_EXPORT_SIDE = 4096


class KritaStore:
    """Settings saved in kritarc, so they survive restarts."""
    GROUP, KEY = 'ShapesStudy', 'state'

    def load(self):
        raw = Krita.instance().readSetting(self.GROUP, self.KEY, '')
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def save(self, data):
        Krita.instance().writeSetting(self.GROUP, self.KEY, json.dumps(data))


class ShapesStudyDocker(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ShapesStudy')
        self.panel = StudioPanel(store=KritaStore(), send_to_layer=self.send_to_layer)
        self.setWidget(self.panel)

    def canvasChanged(self, canvas):
        pass

    def _warn(self, text):
        QtWidgets.QMessageBox.information(self, 'ShapesStudy', text)

    def send_to_layer(self):
        doc = Krita.instance().activeDocument()
        if doc is None:
            self._warn('Open or create a document first.')
            return
        if doc.colorModel() != 'RGBA' or doc.colorDepth() != 'U8':
            self._warn('For now "Send to layer" works with 8-bit RGB documents only.\n'
                       'You can check it in Image > Properties.')
            return
        self.add_view_as_layer(doc)

    def add_view_as_layer(self, doc):
        """Render the current view, transparent background, into a new layer centered in doc."""
        view = self.panel.viewport
        vw, vh = max(1, view.width()), max(1, view.height())
        scale = min(doc.width() * 0.9 / vw, doc.height() * 0.9 / vh)
        scale = min(scale, MAX_EXPORT_SIDE / max(vw, vh))
        w, h = max(16, int(vw * scale)), max(16, int(vh * scale))
        image = view.renderer.render(w, h, 'final', transparent=True).convertToFormat(FMT_ARGB32)

        node = doc.createNode('ShapesStudy reference', 'paintlayer')
        # QImage ARGB32 bytes are B, G, R, A on little-endian machines: Krita's RGBA 8-bit layout.
        node.setPixelData(QtCore.QByteArray(image_bytes(image)), (doc.width() - w) // 2,
                          (doc.height() - h) // 2, w, h)
        active = doc.activeNode()
        if active is not None and active.parentNode() is not None:
            active.parentNode().addChildNode(node, active)
        else:
            doc.rootNode().addChildNode(node, None)
        doc.setActiveNode(node)
        doc.refreshProjection()
        return node, image
