"""Docker UI: the 3D viewport, the light ball and the Light / Pose / Look tabs.

Nothing here imports Krita, so the whole panel also runs in a plain window
(see dev/preview.py --window).
"""
import os
from math import acos, atan2, cos, sin, pi, hypot, sqrt

from .qt_compat import (QtCore, QtGui, QtWidgets, Signal, LEFT, RIGHT, MIDDLE, SHIFT, DASH_LINE, NO_BRUSH,
                        HORIZONTAL, ALIGN_RIGHT, ALIGN_VCENTER, ANTIALIAS, SMOOTH_PIXMAP, FMT_ARGB32_PRE,
                        TRANSPARENT, SP_EXPANDING, WAIT_CURSOR, ADJUST_TO_MIN_LENGTH, UP_ARROW, DOWN_ARROW, event_xy,
                        device_pixel_ratio)
from . import vec as V
from .mesh import builtin_models, load_builtin, load_obj
from .render import Scene, Renderer, PRESETS, MAX_LIGHTS

IDLE_MS = 180          # after this long without changes, the draft frame is replaced by a final one
HEAVY_MESH = 15000     # faces; above this, suggest decimating the model
STATE_VERSION = 1


def _qcolor(rgb):
    return QtGui.QColor(*[max(0, min(255, int(round(c * 255)))) for c in rgb])


class LabeledSlider(QtWidgets.QWidget):
    valueChanged = Signal(int)

    def __init__(self, label, lo, hi, value, fmt='{}', parent=None):
        super().__init__(parent)
        self._fmt = fmt
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.label = QtWidgets.QLabel(label)
        self.label.setMinimumWidth(62)
        self.slider = QtWidgets.QSlider(HORIZONTAL)
        self.slider.setRange(lo, hi)
        self.slider.setValue(int(value))
        self.value_label = QtWidgets.QLabel()
        self.value_label.setMinimumWidth(40)
        self.value_label.setAlignment(ALIGN_RIGHT | ALIGN_VCENTER)
        layout.addWidget(self.label)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.value_label)
        self.slider.valueChanged.connect(self._changed)
        self._show(self.slider.value())

    def _changed(self, value):
        self._show(value)
        self.valueChanged.emit(value)

    def _show(self, value):
        self.value_label.setText(self._fmt.format(value))

    def set_value(self, value):
        """Set without emitting valueChanged."""
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(value)))
        self.slider.blockSignals(False)
        self._show(self.slider.value())


class ColorButton(QtWidgets.QToolButton):
    colorChanged = Signal(object)

    def __init__(self, rgb, title, parent=None):
        super().__init__(parent)
        self._rgb, self._title = tuple(rgb), title
        self.setFixedSize(34, 20)
        self.setToolTip(title)
        self.clicked.connect(self._pick)
        self._paint()

    def set_rgb(self, rgb):
        self._rgb = tuple(rgb)
        self._paint()

    def _paint(self):
        r, g, b = [int(round(c * 255)) for c in self._rgb]
        self.setStyleSheet(f'QToolButton {{ background: rgb({r},{g},{b}); border: 1px solid #666;'
                           f' border-radius: 3px; }}')

    def _pick(self):
        color = QtWidgets.QColorDialog.getColor(_qcolor(self._rgb), self, self._title)
        if color.isValid():
            self.set_rgb((color.redF(), color.greenF(), color.blueF()))
            self.colorChanged.emit(self._rgb)


class Viewport(QtWidgets.QWidget):
    """Shows the head. Renders a half-resolution draft while something changes and a
    full-quality frame once things are still for IDLE_MS. Nothing runs while idle."""

    edited = Signal(bool)   # changed by the mouse; True if a light moved
    rendered = Signal()

    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.renderer = Renderer(scene)
        self._frame = None
        self._drag = None
        self._last = (0.0, 0.0)
        self._idle = QtCore.QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.setInterval(IDLE_MS)
        self._idle.timeout.connect(lambda: self._render('final'))
        self.setMinimumSize(160, 180)
        self.setSizePolicy(SP_EXPANDING, SP_EXPANDING)
        self.setToolTip('Drag: orbit · Right-drag: pan · Wheel: zoom\n'
                        'Shift + drag: move the selected light · Double-click: reset the view')

    def invalidate(self, interactive=True):
        if not self.isVisible() or self.width() < 2 or self.height() < 2:
            self._frame = None
            self._idle.stop()
            return
        if interactive:
            self._render('draft')
            self._idle.start()
        else:
            self._idle.stop()
            self._render('final')

    def _render(self, quality):
        if not self.isVisible():
            return
        dpr = device_pixel_ratio(self)
        w, h = max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr))
        if quality == 'draft':
            w, h = max(1, w // 2), max(1, h // 2)
        image = self.renderer.render(w, h, quality)
        if quality == 'final':
            image.setDevicePixelRatio(dpr)
        self._frame = image
        self.update()
        self.rendered.emit()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        if self._frame is None:
            painter.fillRect(self.rect(), _qcolor(self.scene.background))
            painter.end()
            QtCore.QTimer.singleShot(0, lambda: self.invalidate(False))
            return
        painter.setRenderHint(SMOOTH_PIXMAP, False)  # a draft frame shows as big pixels
        painter.drawImage(QtCore.QRectF(self.rect()), self._frame)
        painter.end()

    def resizeEvent(self, event):
        self.invalidate(True)

    def showEvent(self, event):
        QtCore.QTimer.singleShot(0, lambda: self.invalidate(False))

    def mousePressEvent(self, event):
        self._last = event_xy(event)
        if event.button() == LEFT:
            self._drag = 'light' if event.modifiers() & SHIFT else 'orbit'
        elif event.button() in (RIGHT, MIDDLE):
            self._drag = 'pan'

    def mouseMoveEvent(self, event):
        if not self._drag:
            return
        x, y = event_xy(event)
        dx, dy = x - self._last[0], y - self._last[1]
        self._last = (x, y)
        s = self.scene
        if self._drag == 'orbit':
            s.az = (s.az - dx * 0.5 + 180.0) % 360.0 - 180.0
            s.el = max(-85.0, min(85.0, s.el + dy * 0.5))
        elif self._drag == 'pan':
            short = max(1, min(self.width(), self.height()))
            s.pan_x += dx / short
            s.pan_y += dy / short
        else:
            light = s.lights[s.selected]
            _, right, up, _ = s.camera_basis()
            d = V.rotate_axis(light.dir, up, dx * 0.01)
            light.dir = V.normalize(V.rotate_axis(d, right, dy * 0.01))
        self.invalidate(True)
        self.edited.emit(self._drag == 'light')

    def mouseReleaseEvent(self, event):
        self._drag = None

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        self.scene.zoom = max(0.3, min(6.0, self.scene.zoom * (1.1 ** steps)))
        self.invalidate(True)
        self.edited.emit(False)

    def mouseDoubleClickEvent(self, event):
        s = self.scene
        s.az = s.el = s.pan_x = s.pan_y = 0.0
        s.zoom = 1.0
        self.invalidate(False)
        self.edited.emit(False)


class LightBall(QtWidgets.QWidget):
    """A shaded sphere showing every light, relative to the current view.
    Inside the ball = in front of the head; the outer ring = behind it."""

    lightChanged = Signal()
    selectionChanged = Signal()
    PREVIEW = 40  # pixels of the shaded sphere, upscaled smoothly

    def __init__(self, scene, renderer, parent=None):
        super().__init__(parent)
        self.scene, self.renderer = scene, renderer
        self.setFixedSize(132, 132)
        self._preview = None
        self._drag = False
        self.setToolTip('Drag to aim the selected light, relative to your view.\n'
                        'Inside the ball: in front of the head. Outer ring: behind it (rim light).\n'
                        'Click a dot to select that light.')

    def refresh(self):
        self._preview = None
        self.update()

    def _radius(self):
        return self.width() * 0.25

    def _center(self):
        return self.width() / 2.0, self.height() / 2.0

    def _screen_pos(self, d):
        forward, right, up, _ = self.scene.camera_basis()
        x, y, z = V.dot(d, right), V.dot(d, up), -V.dot(d, forward)
        theta = acos(max(-1.0, min(1.0, z)))
        phi = atan2(y, x)
        rad = self._radius() * theta / (pi / 2.0)
        cx, cy = self._center()
        return cx + rad * cos(phi), cy - rad * sin(phi), theta > pi / 2.0

    def _dir_at(self, px, py):
        cx, cy = self._center()
        dx, dy = px - cx, cy - py
        theta = min(pi * 0.97, hypot(dx, dy) / self._radius() * (pi / 2.0))
        phi = atan2(dy, dx)
        x, y, z = sin(theta) * cos(phi), sin(theta) * sin(phi), cos(theta)
        forward, right, up, _ = self.scene.camera_basis()
        return V.normalize(V.add(V.add(V.mul(right, x), V.mul(up, y)), V.mul(forward, -z)))

    def _build_preview(self):
        n = self.PREVIEW
        image = QtGui.QImage(n, n, FMT_ARGB32_PRE)
        image.fill(QtGui.QColor(TRANSPARENT))
        forward, right, up, _ = self.scene.camera_basis()
        shade = self.renderer.shade_normal
        for py in range(n):
            y = 1.0 - (py + 0.5) * 2.0 / n
            for px in range(n):
                x = (px + 0.5) * 2.0 / n - 1.0
                rr = x * x + y * y
                if rr > 1.0:
                    continue
                z = sqrt(1.0 - rr)
                normal = (right[0] * x + up[0] * y - forward[0] * z,
                          right[1] * x + up[1] * y - forward[1] * z,
                          right[2] * x + up[2] * y - forward[2] * z)
                image.setPixel(px, py, 0xFF000000 | shade(normal))
        self._preview = image

    def paintEvent(self, event):
        if self._preview is None:
            self._build_preview()
        p = QtGui.QPainter(self)
        p.setRenderHint(ANTIALIAS)
        p.setRenderHint(SMOOTH_PIXMAP)
        cx, cy = self._center()
        r = self._radius()
        center = QtCore.QPointF(cx, cy)
        p.setPen(QtGui.QPen(QtGui.QColor(110, 110, 115), 1.0, DASH_LINE))
        p.setBrush(QtGui.QColor(255, 255, 255, 12))
        p.drawEllipse(center, 2 * r - 1, 2 * r - 1)
        p.drawImage(QtCore.QRectF(cx - r, cy - r, 2 * r, 2 * r), self._preview)
        for i, light in enumerate(self.scene.lights):
            x, y, behind = self._screen_pos(light.dir)
            pos = QtCore.QPointF(x, y)
            color = _qcolor(light.color)
            selected = i == self.scene.selected
            size = 6.0 if selected else 4.5
            if behind:
                p.setPen(QtGui.QPen(color, 1.6, DASH_LINE))
                p.setBrush(NO_BRUSH)
            else:
                p.setPen(QtGui.QPen(QtGui.QColor(25, 25, 25), 1.2))
                p.setBrush(color)
            p.drawEllipse(pos, size, size)
            if selected:
                p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1.4))
                p.setBrush(NO_BRUSH)
                p.drawEllipse(pos, size + 3, size + 3)
            p.setPen(QtGui.QColor(200, 200, 200))
            p.drawText(QtCore.QPointF(x + 8, y - 6), str(i + 1))
        p.end()

    def mousePressEvent(self, event):
        x, y = event_xy(event)
        self._drag = True
        for i, light in enumerate(self.scene.lights):
            lx, ly, _ = self._screen_pos(light.dir)
            if hypot(lx - x, ly - y) <= 9:
                if i != self.scene.selected:
                    self.scene.selected = i
                    self.selectionChanged.emit()
                self.update()
                return
        self._move(x, y)

    def mouseMoveEvent(self, event):
        if self._drag:
            self._move(*event_xy(event))

    def mouseReleaseEvent(self, event):
        self._drag = False

    def _move(self, x, y):
        self.scene.lights[self.scene.selected].dir = self._dir_at(x, y)
        self.refresh()
        self.lightChanged.emit()


class StudioPanel(QtWidgets.QWidget):
    """The docker's content. ``store`` saves settings between sessions;
    ``send_to_layer`` is provided by the Krita docker."""

    def __init__(self, store=None, send_to_layer=None, parent=None):
        super().__init__(parent)
        self._store = store
        self._send = send_to_layer
        state = store.load() if store else None
        state = state if isinstance(state, dict) and state.get('v') == STATE_VERSION else {}
        scene_state = state.get('scene', {})
        ui_state = state.get('ui', {})

        mesh = None
        path = scene_state.get('model_path')
        if path and os.path.isfile(path):
            try:
                mesh = load_obj(path)
            except (OSError, ValueError, IndexError):
                mesh = None
        custom = ui_state.get('custom_path')
        if mesh is not None:
            custom = mesh.source
        self._custom_path = custom if isinstance(custom, str) and os.path.isfile(custom) else None  # user's OBJ
        self.scene = Scene(mesh or load_builtin(scene_state.get('model_key') or 'head'))
        if scene_state:
            self.scene.load_dict(scene_state)

        self.viewport = Viewport(self.scene)
        self.ball = LightBall(self.scene, self.viewport.renderer)
        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self._save)
        self._build(ui_state)
        self._sync_all()

    # --- layout -------------------------------------------------------------
    def _build(self, ui_state):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        root.addWidget(self.viewport, 1)

        row = QtWidgets.QHBoxLayout()
        self.send_button = QtWidgets.QPushButton('Send to layer')
        if self._send is None:
            self.send_button.setEnabled(False)
            self.send_button.setToolTip('Available inside Krita.')
        else:
            self.send_button.setToolTip('Adds the current view as a new layer (transparent background).')
            self.send_button.clicked.connect(self._send)
        self.model_combo = QtWidgets.QComboBox()
        self.model_combo.setToolTip('3D model')
        self.model_combo.setMinimumContentsLength(5)
        self.model_combo.setSizeAdjustPolicy(ADJUST_TO_MIN_LENGTH)
        self.model_combo.activated.connect(self._pick_from_combo)
        self.guides_check = QtWidgets.QCheckBox('Guides')
        self.guides_check.toggled.connect(self._set_guides)
        self.toggle_button = QtWidgets.QToolButton()
        self.toggle_button.setCheckable(True)
        self.toggle_button.toggled.connect(self._toggle_controls)
        row.addWidget(self.send_button)
        row.addWidget(self.model_combo, 1)
        row.addWidget(self.guides_check)
        row.addWidget(self.toggle_button)
        root.addLayout(row)

        self.stats_label = QtWidgets.QLabel()
        self.stats_label.setStyleSheet('color: #888; font-size: 10px;')
        self.stats_label.setWordWrap(True)
        root.addWidget(self.stats_label)

        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._light_tab(), 'Light')
        self.tabs.addTab(self._pose_tab(), 'Pose')
        self.tabs.addTab(self._look_tab(), 'Look')
        self.tabs.setCurrentIndex(int(ui_state.get('tab', 0)) % 3)
        self.tabs.currentChanged.connect(lambda _: self._schedule_save())
        root.addWidget(self.tabs)

        self.stats_check.setChecked(bool(ui_state.get('stats', False)))
        self.toggle_button.setChecked(not ui_state.get('controls', True))
        self._toggle_controls(self.toggle_button.isChecked())

        self.viewport.edited.connect(self._viewport_edited)
        self.viewport.rendered.connect(self._update_stats)
        self.ball.lightChanged.connect(lambda: self._changed(interactive=True))
        self.ball.selectionChanged.connect(self._sync_light)

    def _light_tab(self):
        page = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(page)
        self.style_combo = QtWidgets.QComboBox()
        self.style_combo.addItem('Lighting style…')
        self.style_combo.addItems(list(PRESETS))
        self.style_combo.activated.connect(self._apply_style)
        v.addWidget(self.style_combo)

        mid = QtWidgets.QHBoxLayout()
        mid.addWidget(self.ball)
        col = QtWidgets.QVBoxLayout()
        self.light_combo = QtWidgets.QComboBox()
        self.light_combo.activated.connect(self._select_light)
        col.addWidget(self.light_combo)
        buttons = QtWidgets.QHBoxLayout()
        self.add_button = QtWidgets.QPushButton('+')
        self.add_button.setToolTip('Add a light')
        self.add_button.clicked.connect(self._add_light)
        self.remove_button = QtWidgets.QPushButton('−')
        self.remove_button.setToolTip('Remove the selected light')
        self.remove_button.clicked.connect(self._remove_light)
        for b in (self.add_button, self.remove_button):
            b.setFixedWidth(30)
            buttons.addWidget(b)
        buttons.addStretch(1)
        col.addLayout(buttons)
        color_row = QtWidgets.QHBoxLayout()
        color_row.addWidget(QtWidgets.QLabel('Color'))
        self.light_color = ColorButton((1, 1, 1), 'Light color')
        self.light_color.colorChanged.connect(self._set_light_color)
        color_row.addWidget(self.light_color)
        color_row.addStretch(1)
        col.addLayout(color_row)
        self.shadow_check = QtWidgets.QCheckBox('Shadows')
        self.shadow_check.setToolTip('Cast shadows from this light. Turn it off on fill lights.')
        self.shadow_check.toggled.connect(self._set_shadows)
        col.addWidget(self.shadow_check)
        col.addStretch(1)
        mid.addLayout(col, 1)
        v.addLayout(mid)

        self.brightness = LabeledSlider('Brightness', 0, 200, 100, '{}%')
        self.brightness.valueChanged.connect(self._set_brightness)
        self.ambient = LabeledSlider('Ambient', 0, 60, 16, '{}%')
        self.ambient.valueChanged.connect(self._set_ambient)
        v.addWidget(self.brightness)
        v.addWidget(self.ambient)
        v.addStretch(1)
        return page

    def _pose_tab(self):
        page = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(page)
        self.turn = LabeledSlider('Turn', -180, 180, 0, '{}°')
        self.look = LabeledSlider('Look up', -60, 60, 0, '{}°')
        self.tilt = LabeledSlider('Tilt', -45, 45, 0, '{}°')
        for slider, name in ((self.turn, 'turn'), (self.look, 'look'), (self.tilt, 'tilt')):
            slider.valueChanged.connect(lambda value, name=name: self._set_pose(name, value))
            v.addWidget(slider)
        row = QtWidgets.QHBoxLayout()
        random_button = QtWidgets.QPushButton('Random pose')
        random_button.clicked.connect(self._random_pose)
        reset_button = QtWidgets.QPushButton('Reset pose')
        reset_button.clicked.connect(self._reset_pose)
        row.addWidget(random_button)
        row.addWidget(reset_button)
        v.addLayout(row)

        v.addWidget(QtWidgets.QLabel('Camera'))
        grid = QtWidgets.QGridLayout()
        views = [('Front', 0, 0), ('3/4', -35, 5), ('Profile', -90, 0), ('Below', -25, -30), ('Above', -25, 35)]
        for i, (label, az, el) in enumerate(views):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda _=False, az=az, el=el: self._set_view(az, el))
            grid.addWidget(button, i // 3, i % 3)
        v.addLayout(grid)
        self.lens = LabeledSlider('Lens', 18, 135, 50, '{} mm')
        self.lens.setToolTip('Short lens = strong perspective, long lens = flat. The head keeps its size.')
        self.lens.valueChanged.connect(self._set_lens)
        v.addWidget(self.lens)
        v.addStretch(1)
        return page

    def _look_tab(self):
        page = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(page)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel('See it as'))
        self.mode_combo = QtWidgets.QComboBox()
        self.mode_combo.addItems(['Color', 'Grayscale', 'Tones'])
        self.mode_combo.currentIndexChanged.connect(self._set_mode)
        row.addWidget(self.mode_combo, 1)
        v.addLayout(row)
        self.tones = LabeledSlider('Tones', 2, 8, 3)
        self.tones.setToolTip('2 tones = notan (light and shadow only).')
        self.tones.valueChanged.connect(self._set_tones)
        self.contrast = LabeledSlider('Contrast', 50, 200, 100, '{}%')
        self.contrast.valueChanged.connect(self._set_contrast)
        v.addWidget(self.tones)
        v.addWidget(self.contrast)

        colors = QtWidgets.QHBoxLayout()
        colors.addWidget(QtWidgets.QLabel('Plaster'))
        self.albedo_button = ColorButton(self.scene.albedo, 'Plaster color')
        self.albedo_button.colorChanged.connect(lambda rgb: self._set_attr('albedo', rgb))
        colors.addWidget(self.albedo_button)
        colors.addSpacing(10)
        colors.addWidget(QtWidgets.QLabel('Background'))
        self.bg_button = ColorButton(self.scene.background, 'Background color')
        self.bg_button.colorChanged.connect(lambda rgb: self._set_attr('background', rgb))
        colors.addWidget(self.bg_button)
        colors.addStretch(1)
        v.addLayout(colors)

        v.addWidget(QtWidgets.QLabel('Model'))
        self.model_label = QtWidgets.QLabel()
        self.model_label.setWordWrap(True)
        self.model_label.setStyleSheet('color: #999;')
        v.addWidget(self.model_label)
        models = QtWidgets.QHBoxLayout()
        load_button = QtWidgets.QPushButton('Load OBJ…')
        load_button.setToolTip('A low-poly model works best (up to ~5,000 faces).\n'
                               'Bundled models are in the menu next to "Send to layer".')
        load_button.clicked.connect(self._pick_model)
        turn_button = QtWidgets.QPushButton('Turn 90°')
        turn_button.setToolTip('Fix a model that does not face the front.')
        turn_button.clicked.connect(self._turn_model)
        for b in (load_button, turn_button):
            models.addWidget(b)
        v.addLayout(models)
        self.stats_check = QtWidgets.QCheckBox('Show render stats')
        self.stats_check.toggled.connect(self._stats_toggled)
        v.addWidget(self.stats_check)
        v.addStretch(1)
        return page

    # --- syncing controls from the scene -------------------------------------------
    def _sync_all(self):
        s = self.scene
        self.turn.set_value(s.turn)
        self.look.set_value(s.look)
        self.tilt.set_value(s.tilt)
        self.lens.set_value(s.lens)
        self.ambient.set_value(s.ambient * 100)
        self.mode_combo.blockSignals(True)
        self.mode_combo.setCurrentIndex(('color', 'gray', 'tones').index(s.mode))
        self.mode_combo.blockSignals(False)
        self.tones.set_value(s.tones)
        self.tones.setEnabled(s.mode == 'tones')
        self.contrast.set_value(s.contrast * 100)
        self.albedo_button.set_rgb(s.albedo)
        self.bg_button.set_rgb(s.background)
        self._sync_light()
        self._sync_model()

    def _sync_light(self):
        s = self.scene
        self.light_combo.blockSignals(True)
        self.light_combo.clear()
        self.light_combo.addItems([f'Light {i + 1}' for i in range(len(s.lights))])
        self.light_combo.setCurrentIndex(s.selected)
        self.light_combo.blockSignals(False)
        light = s.lights[s.selected]
        self.brightness.set_value(light.intensity * 100)
        self.light_color.set_rgb(light.color)
        self.shadow_check.blockSignals(True)
        self.shadow_check.setChecked(light.shadows)
        self.shadow_check.blockSignals(False)
        self.add_button.setEnabled(len(s.lights) < MAX_LIGHTS)
        self.remove_button.setEnabled(len(s.lights) > 1)
        self.ball.refresh()

    def _sync_model(self):
        mesh = self.scene.mesh
        text = f'{mesh.name} · {mesh.planes:,} faces'
        if mesh.draft is not None:
            text += f' ({mesh.draft.planes:,} while dragging)'
        if mesh.credit:
            text += f'\n{mesh.credit}'
        if len(mesh.faces) > HEAVY_MESH:  # pieces actually drawn
            text += '\nHeavy model: decimate it to about 5,000 faces (Blender: Decimate modifier) ' \
                    'for smooth rotation.'
        self.model_label.setText(text)

        # Model menu: the bundled models, plus the user's own OBJ once one was loaded.
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for key, name in builtin_models():
            self.model_combo.addItem(name, 'builtin:' + key)
        if self._custom_path:
            name = os.path.splitext(os.path.basename(self._custom_path))[0]
            self.model_combo.addItem(f'{name} (OBJ)', 'file:' + self._custom_path)
        current = 'file:' + mesh.source if mesh.source else 'builtin:' + (mesh.key or '')
        index = self.model_combo.findData(current)
        if index < 0:  # the fallback head built in code
            self.model_combo.addItem(mesh.name, current)
            index = self.model_combo.count() - 1
        self.model_combo.setCurrentIndex(index)
        self.model_combo.blockSignals(False)

        has_guides = mesh.guides is not None
        self.guides_check.blockSignals(True)
        self.guides_check.setEnabled(has_guides)
        self.guides_check.setChecked(has_guides and self.scene.show_guides)
        self.guides_check.blockSignals(False)
        self.guides_check.setToolTip('Proportion guides: head box, thirds and cranium circles.\n'
                                     'Dashed lines are hidden behind the box.' if has_guides
                                     else 'This model has no proportion guides.')

    # --- edits --------------------------------------------------------------
    def _changed(self, interactive=True):
        self.viewport.invalidate(interactive)
        self.ball.refresh()
        self._schedule_save()

    def _viewport_edited(self, light_moved):
        self.ball.refresh()
        self._schedule_save()

    def _apply_style(self, index):
        if index <= 0:
            return
        self.scene.apply_preset(self.style_combo.itemText(index))
        self.style_combo.setCurrentIndex(0)
        self._sync_light()
        self._changed(interactive=False)

    def _select_light(self, index):
        self.scene.selected = index
        self._sync_light()

    def _add_light(self):
        self.scene.add_light()
        self._sync_light()
        self._changed(interactive=False)

    def _remove_light(self):
        self.scene.remove_light()
        self._sync_light()
        self._changed(interactive=False)

    def _set_light_color(self, rgb):
        self.scene.lights[self.scene.selected].color = tuple(rgb)
        self._changed(interactive=False)

    def _set_shadows(self, on):
        self.scene.lights[self.scene.selected].shadows = bool(on)
        self._changed(interactive=False)

    def _set_brightness(self, value):
        self.scene.lights[self.scene.selected].intensity = value / 100.0
        self._changed()

    def _set_ambient(self, value):
        self.scene.ambient = value / 100.0
        self._changed()

    def _set_pose(self, name, value):
        setattr(self.scene, name, float(value))
        self._changed()

    def _random_pose(self):
        self.scene.random_pose()
        self._sync_all()
        self._changed(interactive=False)

    def _reset_pose(self):
        self.scene.turn = self.scene.look = self.scene.tilt = 0.0
        self._sync_all()
        self._changed(interactive=False)

    def _set_view(self, az, el):
        s = self.scene
        s.az, s.el, s.pan_x, s.pan_y = float(az), float(el), 0.0, 0.0
        self._changed(interactive=False)

    def _set_lens(self, value):
        self.scene.lens = float(value)
        self._changed()

    def _set_mode(self, index):
        self.scene.mode = ('color', 'gray', 'tones')[index]
        self.tones.setEnabled(self.scene.mode == 'tones')
        self._changed(interactive=False)

    def _set_tones(self, value):
        self.scene.tones = int(value)
        self._changed()

    def _set_contrast(self, value):
        self.scene.contrast = value / 100.0
        self._changed()

    def _set_attr(self, name, value):
        setattr(self.scene, name, tuple(value))
        self._changed(interactive=False)

    def _pick_model(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Load a 3D model', '', 'Wavefront OBJ (*.obj)')
        if path:
            self.load_model(path)

    def load_model(self, path):
        QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(WAIT_CURSOR))
        try:
            mesh = load_obj(path)
        except (OSError, ValueError, IndexError) as exc:
            QtWidgets.QApplication.restoreOverrideCursor()
            QtWidgets.QMessageBox.warning(self, 'ShapesStudy', f'Could not load the model:\n{exc}')
            self._sync_model()  # back to the model that is still shown
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        self._custom_path = mesh.source
        self._set_mesh(mesh)

    def _pick_from_combo(self, index):
        data = self.model_combo.itemData(index) or ''
        kind, _, value = data.partition(':')
        mesh = self.scene.mesh
        if (kind == 'file' and value == mesh.source) or (kind == 'builtin' and value == mesh.key):
            return
        if kind == 'file':
            self.load_model(value)
        elif kind == 'builtin':
            QtWidgets.QApplication.setOverrideCursor(QtGui.QCursor(WAIT_CURSOR))
            try:
                mesh = load_builtin(value)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            self._set_mesh(mesh)

    def _set_guides(self, on):
        self.scene.show_guides = bool(on)
        self._changed(interactive=False)

    def _set_mesh(self, mesh):
        self.scene.mesh = mesh
        self.scene.model_turn = 0
        self.viewport.renderer.invalidate_mesh()
        self._sync_model()
        self._changed(interactive=False)

    def _turn_model(self):
        self.scene.model_turn = (self.scene.model_turn + 90) % 360
        self._changed(interactive=False)

    def _toggle_controls(self, hidden):
        self.tabs.setVisible(not hidden)
        self.toggle_button.setArrowType(UP_ARROW if hidden else DOWN_ARROW)
        self.toggle_button.setToolTip('Show controls' if hidden else 'Hide controls')
        self._schedule_save()

    def _stats_toggled(self, on):
        self.stats_label.setVisible(on)
        self._update_stats()
        self._schedule_save()

    def _update_stats(self):
        if not self.stats_check.isChecked():
            return
        st = self.viewport.renderer.stats
        if not st:
            return
        w, h = st['size']
        text = f'{st["quality"]} {st["total_ms"]:.0f} ms · {st["faces"]} faces'
        if st['pieces']:
            text += f' + {st["pieces"]} shadow pieces'
        self.stats_label.setText(text + f' · {w}×{h}px')

    # --- persistence ----------------------------------------------------------
    def _schedule_save(self):
        if self._store is not None:
            self._save_timer.start()

    def _save(self):
        if self._store is None:
            return
        data = {'v': STATE_VERSION, 'scene': self.scene.to_dict(),
                'ui': {'tab': self.tabs.currentIndex(), 'stats': self.stats_check.isChecked(),
                       'controls': not self.toggle_button.isChecked(), 'custom_path': self._custom_path}}
        try:
            self._store.save(data)
        except Exception:  # settings are a convenience; never break the docker over them
            pass

    def hideEvent(self, event):
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()
        super().hideEvent(event)
