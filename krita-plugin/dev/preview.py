"""Develop the plugin outside Krita.

    python dev/preview.py --bench [--out DIR] [--obj model.obj]   # timings, memory, PNGs (offscreen)
    python dev/preview.py --window [--obj model.obj]              # the docker UI in a plain window

Needs PyQt5 or PyQt6 on the Python path (Krita bundles its own; this is only for development).
"""
import argparse
import ctypes
import os
import sys
import tempfile
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def working_set_mb():
    """Process working set on Windows (None elsewhere)."""
    if os.name != 'nt':
        return None

    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong),
                    ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    psapi = ctypes.WinDLL('psapi')
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return counters.WorkingSetSize / 1e6


def load_mesh(path):
    from shapes_study.mesh import default_head, load_obj
    return load_obj(path) if path else default_head()


def bench(args):
    from shapes_study.qt_compat import QtWidgets, QT_API
    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)  # noqa: F841 keep alive
    base_mb = working_set_mb()
    from shapes_study.render import Scene, Renderer
    t = perf_counter()
    mesh = load_mesh(args.obj)
    print(f'{QT_API}: mesh "{mesh.name}" {len(mesh.verts)} verts, {len(mesh.faces)} faces, '
          f'loaded in {(perf_counter() - t) * 1000:.0f} ms')
    scene = Scene(mesh)
    renderer = Renderer(scene)
    os.makedirs(args.out, exist_ok=True)
    w, h = args.size

    def run(label, quality, save=True):
        image = renderer.render(w if quality == 'final' else w // 2, h if quality == 'final' else h // 2, quality)
        st = renderer.stats
        print(f'  {label:<34} {quality:<5} shade {st["shade_ms"]:6.1f} ms  draw {st["draw_ms"]:6.1f} ms  '
              f'total {st["total_ms"]:6.1f} ms  faces {st["faces"]}  pieces {st["pieces"]}')
        if save:
            image.save(os.path.join(args.out, f'{label.replace(" ", "_").replace("/", "-")}_{quality}.png'))

    print('Cold start (everything computed):')
    run('rembrandt front', 'draft')
    run('rembrandt front', 'final')
    print('Camera orbit only (shading cached):')
    for az in (20, 40, 60):
        scene.az = az
        run(f'orbit az{az}', 'draft', save=False)
    scene.az = 35
    run('rembrandt three-quarter', 'final')
    print('Light drag (shadows recomputed):')
    for i in range(3):
        scene.lights[0].dir = (scene.lights[0].dir[0] + 0.05, scene.lights[0].dir[1], scene.lights[0].dir[2])
        run(f'light drag {i}', 'draft', save=False)
    for preset in ('Loop', 'Split', 'Butterfly', 'Top light', 'Under light', 'Double rim', 'Three-point',
                   'Warm / cool'):
        scene.apply_preset(preset)
        run(preset.lower(), 'final')
    scene.apply_preset('Rembrandt')
    scene.az, scene.el = -90, 0
    run('profile', 'final')
    scene.az, scene.el = -30, -25
    run('below', 'final')
    scene.az, scene.el = 25, 10
    scene.turn, scene.look, scene.tilt = -20, 15, 8
    run('posed', 'final')
    scene.mode, scene.tones = 'tones', 2
    run('notan', 'final')
    scene.mode, scene.tones = 'tones', 4
    run('tones4', 'final')
    scene.mode = 'gray'
    run('gray', 'final')
    if base_mb is not None:
        print(f'Working set: {base_mb:.1f} MB with Qt loaded, {working_set_mb():.1f} MB after rendering '
              f'(plugin cost ~{working_set_mb() - base_mb:.1f} MB)')
    print('PNGs in', args.out)


class JsonStore:
    def __init__(self, path):
        self.path = path

    def load(self):
        import json
        try:
            with open(self.path, 'r', encoding='utf-8') as handle:
                return json.load(handle)
        except (OSError, ValueError):
            return None

    def save(self, data):
        import json
        with open(self.path, 'w', encoding='utf-8') as handle:
            json.dump(data, handle)


def window(args):
    from shapes_study.qt_compat import QtWidgets
    from shapes_study.ui import StudioPanel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    store = JsonStore(os.path.join(tempfile.gettempdir(), 'shapes_study_dev.json'))
    panel = StudioPanel(store=store)
    if args.obj:
        panel.load_model(args.obj)
    panel.setWindowTitle('ShapesStudy (dev)')
    panel.resize(300, 720)
    panel.show()
    if args.screenshot:
        from shapes_study.qt_compat import QtCore
        QtCore.QTimer.singleShot(600, lambda: (panel.grab().save(args.screenshot), app.quit()))
    exec_ = getattr(app, 'exec', None) or app.exec_
    exec_()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bench', action='store_true')
    parser.add_argument('--window', action='store_true')
    parser.add_argument('--obj')
    parser.add_argument('--out', default=os.path.join(tempfile.gettempdir(), 'shapes_study_preview'))
    parser.add_argument('--size', type=int, nargs=2, default=(420, 540))
    parser.add_argument('--screenshot', help='window mode: save a screenshot and quit')
    args = parser.parse_args()
    if args.window:
        window(args)
    else:
        bench(args)


if __name__ == '__main__':
    main()
