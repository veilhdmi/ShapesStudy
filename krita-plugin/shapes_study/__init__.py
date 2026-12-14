"""ShapesStudy: a lit 3D planes-of-the-head reference in a Krita docker."""
try:
    from krita import Krita, DockWidgetFactory, DockWidgetFactoryBase
except ImportError:  # imported outside Krita, e.g. by dev/preview.py
    Krita = None

if Krita is not None:
    from .docker import ShapesStudyDocker
    from .qt_compat import enum

    Krita.instance().addDockWidgetFactory(DockWidgetFactory(
        'shapes_study', enum(DockWidgetFactoryBase, 'DockPosition', 'DockRight'), ShapesStudyDocker))
