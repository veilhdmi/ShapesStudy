"""Qt5 / Qt6 compatibility layer.

Krita 5.x ships PyQt5 and Krita 6.x ships PyQt6. Krita imports its own PyQt before
loading plugins, so whichever one is already in ``sys.modules`` is the right one.
Qt6 also requires fully scoped enums (``Qt.MouseButton.LeftButton``); ``enum`` below
resolves a name either way so the rest of the plugin never has to care.
"""
import sys


def _pick_binding():
    loaded = [name for name in ('PyQt6', 'PyQt5') if name in sys.modules]
    order = loaded + [name for name in ('PyQt5', 'PyQt6') if name not in loaded]
    for name in order:
        try:
            core = __import__(name + '.QtCore', fromlist=['QtCore'])
            gui = __import__(name + '.QtGui', fromlist=['QtGui'])
            widgets = __import__(name + '.QtWidgets', fromlist=['QtWidgets'])
            return name, core, gui, widgets
        except ImportError:
            continue
    raise ImportError('ShapesStudy needs PyQt5 or PyQt6.')


QT_API, QtCore, QtGui, QtWidgets = _pick_binding()
QT6 = QT_API == 'PyQt6'
Qt = QtCore.Qt
Signal = QtCore.pyqtSignal


def enum(owner, scope, name):
    """Return ``owner.scope.name`` (Qt6 style) or ``owner.name`` (Qt5 style)."""
    group = getattr(owner, scope, None)
    if group is not None and hasattr(group, name):
        return getattr(group, name)
    return getattr(owner, name)


LEFT = enum(Qt, 'MouseButton', 'LeftButton')
RIGHT = enum(Qt, 'MouseButton', 'RightButton')
MIDDLE = enum(Qt, 'MouseButton', 'MiddleButton')
SHIFT = enum(Qt, 'KeyboardModifier', 'ShiftModifier')
NO_PEN = enum(Qt, 'PenStyle', 'NoPen')
DASH_LINE = enum(Qt, 'PenStyle', 'DashLine')
NO_BRUSH = enum(Qt, 'BrushStyle', 'NoBrush')
HORIZONTAL = enum(Qt, 'Orientation', 'Horizontal')
ALIGN_CENTER = enum(Qt, 'AlignmentFlag', 'AlignCenter')
ALIGN_RIGHT = enum(Qt, 'AlignmentFlag', 'AlignRight')
ALIGN_VCENTER = enum(Qt, 'AlignmentFlag', 'AlignVCenter')
TRANSPARENT = enum(Qt, 'GlobalColor', 'transparent')
WAIT_CURSOR = enum(Qt, 'CursorShape', 'WaitCursor')
UP_ARROW = enum(Qt, 'ArrowType', 'UpArrow')
DOWN_ARROW = enum(Qt, 'ArrowType', 'DownArrow')

ANTIALIAS = enum(QtGui.QPainter, 'RenderHint', 'Antialiasing')
SMOOTH_PIXMAP = enum(QtGui.QPainter, 'RenderHint', 'SmoothPixmapTransform')

FMT_RGB32 = enum(QtGui.QImage, 'Format', 'Format_RGB32')
FMT_ARGB32 = enum(QtGui.QImage, 'Format', 'Format_ARGB32')
FMT_ARGB32_PRE = enum(QtGui.QImage, 'Format', 'Format_ARGB32_Premultiplied')

SP_EXPANDING = enum(QtWidgets.QSizePolicy, 'Policy', 'Expanding')
SP_FIXED = enum(QtWidgets.QSizePolicy, 'Policy', 'Fixed')
SP_PREFERRED = enum(QtWidgets.QSizePolicy, 'Policy', 'Preferred')
ADJUST_TO_MIN_LENGTH = enum(QtWidgets.QComboBox, 'SizeAdjustPolicy', 'AdjustToMinimumContentsLengthWithIcon')


def event_xy(event):
    """Mouse position as floats (Qt6 ``position()``, Qt5 ``pos()``)."""
    if hasattr(event, 'position'):
        p = event.position()
    else:
        p = event.pos()
    return p.x(), p.y()


def image_bytes(image):
    """A copy of a QImage's raw pixel buffer."""
    size = image.sizeInBytes() if hasattr(image, 'sizeInBytes') else image.byteCount()
    ptr = image.constBits()
    ptr.setsize(size)
    return bytes(ptr)


def device_pixel_ratio(widget):
    getter = getattr(widget, 'devicePixelRatioF', None) or widget.devicePixelRatio
    return float(getter())
