"""Software renderer: flat-shaded polygons drawn back to front with QPainter.

No OpenGL, so it works whatever canvas backend Krita uses (ANGLE, OpenGL, Metal).
Work is cached in three stages and only the stages that a change touches are redone:

1. world geometry   - mesh, head pose
2. shading          - lights and look settings (camera independent): one color per plane
3. projection       - camera; this is the only stage that runs while orbiting

Every plane gets one flat tone from its angle to the lights, as in a plaster planes study.
There are no cast shadows: a plane turned away from a light simply gets none of it.
"""
import random
from math import atan, tan, sin, cos, radians
from time import perf_counter

from .qt_compat import QtCore, QtGui, ANTIALIAS, NO_PEN, DASH_LINE, FMT_RGB32, FMT_ARGB32_PRE, TRANSPARENT
from . import vec as V

WHITE = (1.0, 1.0, 1.0)
FRAME_RADIUS = 1.35   # world radius kept in frame at zoom 1
NEAR = 0.05
MAX_LIGHTS = 6

# Lighting styles, relative to the head (x = viewer's right, y = up, z = toward the viewer):
# (direction, intensity, color)
PRESETS = {
    'Rembrandt': [((-1.0, 0.9, 0.85), 1.1, WHITE), ((0.9, 0.1, 1.0), 0.08, WHITE)],
    'Loop': [((-0.6, 0.6, 1.1), 1.05, WHITE), ((0.8, 0.0, 1.0), 0.08, WHITE)],
    'Split': [((-1.0, 0.15, 0.02), 1.15, WHITE)],
    'Butterfly': [((0.0, 1.0, 1.3), 1.05, WHITE)],
    'Top light': [((0.05, 1.0, 0.15), 1.1, WHITE)],
    'Under light': [((0.0, -1.0, 0.7), 1.0, WHITE)],
    'Double rim': [((-1.0, 0.25, -0.8), 0.95, WHITE), ((1.0, 0.25, -0.8), 0.95, WHITE),
                   ((0.0, 0.2, 1.0), 0.15, WHITE)],
    'Three-point': [((-1.0, 0.8, 1.0), 1.0, WHITE), ((1.0, 0.1, 1.0), 0.35, WHITE),
                    ((0.5, 0.9, -1.0), 0.7, WHITE)],
    'Warm / cool': [((-1.0, 0.6, 0.9), 1.05, (1.0, 0.82, 0.62)),
                    ((1.0, 0.1, 0.6), 0.45, (0.55, 0.70, 1.0))],
}

MODES = ('color', 'gray', 'tones')
GUIDE_COLORS = {'box': (80, 200, 255), 'circle': (255, 196, 70)}
GUIDE_ALPHA = {True: 230, False: 110}   # line in front / hidden behind the guide box


def _clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


class Light:
    def __init__(self, direction, intensity=1.0, color=WHITE):
        self.dir = V.normalize(direction)
        self.intensity = float(intensity)
        self.color = tuple(float(c) for c in color)

    def to_dict(self):
        return {'dir': list(self.dir), 'intensity': self.intensity, 'color': list(self.color)}

    @classmethod
    def from_dict(cls, d):
        return cls(tuple(d['dir']), d.get('intensity', 1.0), tuple(d.get('color', WHITE)))


class Scene:
    """Everything the user can change. Plain data, saved between sessions."""

    def __init__(self, mesh):
        self.mesh = mesh
        self.model_turn = 0                       # fixes a model's facing, in 90 degree steps
        self.turn = self.look = self.tilt = 0.0   # head pose, degrees
        self.az = self.el = 0.0                   # camera orbit, degrees
        self.zoom, self.pan_x, self.pan_y = 1.0, 0.0, 0.0
        self.lens = 50.0                          # mm, full-frame equivalent
        self.ambient = 0.10
        self.albedo = (0.86, 0.84, 0.80)
        self.background = (0.17, 0.17, 0.18)
        self.mode, self.tones, self.contrast = 'color', 3, 1.0
        self.show_guides = True                   # proportion guides, on models that have them
        self.lights, self.selected = [], 0
        self.apply_preset('Rembrandt')

    # --- transforms ---------------------------------------------------------
    def pose_matrix(self):
        return V.mat_mul(V.rot_y(self.turn), V.mat_mul(V.rot_x(-self.look), V.rot_z(self.tilt)))

    def head_matrix(self):
        return V.mat_mul(self.pose_matrix(), V.rot_y(self.model_turn))

    def camera_basis(self):
        """forward, right, up and the unit offset from the target to the eye."""
        az, el = radians(self.az), radians(self.el)
        offset = (cos(el) * sin(az), sin(el), cos(el) * cos(az))
        forward = V.mul(offset, -1.0)
        right = V.normalize(V.cross(forward, (0.0, 1.0, 0.0)))
        up = V.cross(right, forward)
        return forward, right, up, offset

    # --- edits --------------------------------------------------------------
    def apply_preset(self, name):
        pose = self.pose_matrix()
        self.lights = [Light(V.mat_vec(pose, V.normalize(d)), i, c) for d, i, c in PRESETS[name]]
        self.selected = 0

    def random_pose(self):
        self.turn = random.uniform(-60, 60)
        self.look = random.uniform(-25, 25)
        self.tilt = random.uniform(-15, 15)

    def add_light(self):
        if len(self.lights) >= MAX_LIGHTS:
            return
        forward, right, up, _ = self.camera_basis()
        d = V.add(V.add(V.mul(right, 0.6), V.mul(up, 0.5)), V.mul(forward, -0.6))
        self.lights.append(Light(d, 0.6, WHITE))
        self.selected = len(self.lights) - 1

    def remove_light(self):
        if len(self.lights) > 1:
            del self.lights[self.selected]
            self.selected = min(self.selected, len(self.lights) - 1)

    # --- persistence --------------------------------------------------------
    _FIELDS = ('model_turn', 'turn', 'look', 'tilt', 'az', 'el', 'zoom', 'pan_x', 'pan_y', 'lens',
               'ambient', 'mode', 'tones', 'contrast', 'selected', 'show_guides')

    def to_dict(self):
        d = {name: getattr(self, name) for name in self._FIELDS}
        d.update(albedo=list(self.albedo), background=list(self.background),
                 lights=[light.to_dict() for light in self.lights], model_path=self.mesh.source,
                 model_key=self.mesh.key)
        return d

    def load_dict(self, d):
        for name in self._FIELDS:
            if name in d and isinstance(d[name], (int, float, str)):
                setattr(self, name, type(getattr(self, name))(d[name]))
        for name in ('albedo', 'background'):
            if isinstance(d.get(name), list) and len(d[name]) == 3:
                setattr(self, name, tuple(float(c) for c in d[name]))
        try:
            lights = [Light.from_dict(item) for item in d.get('lights', [])][:MAX_LIGHTS]
            if lights:
                self.lights = lights
        except (KeyError, TypeError, ValueError):
            pass
        if self.mode not in MODES:
            self.mode = 'color'
        self.tones = int(_clamp(self.tones, 2, 8))
        self.selected = int(_clamp(self.selected, 0, len(self.lights) - 1))


LUT_SIZE = 4096


class Renderer:
    def __init__(self, scene):
        self.scene = scene
        self.stats = {}
        self._lut_key = self._lut = None
        self._guide_pens = {}
        self.invalidate_mesh()

    def invalidate_mesh(self):
        self._world = {}        # id(mesh) -> (key, verts, normals, centroids)
        self._shade = {}        # quality -> (key, one (brush, pen) per face)

    def mesh_for(self, quality):
        """The model to draw: its lighter version while something is being dragged, if it has one."""
        mesh = self.scene.mesh
        return (mesh.draft or mesh) if quality == 'draft' else mesh

    # --- stage 1: world geometry ----------------------------------------------
    def _world_data(self, quality):
        s = self.scene
        mesh = self.mesh_for(quality)
        key = (id(mesh), s.model_turn, s.turn, s.look, s.tilt)
        cached = self._world.get(id(mesh))
        if cached is None or cached[0] != key:
            (a, b, c), (d, e, f), (g, h, i) = s.head_matrix()

            def xf(points):
                return [(a * x + b * y + c * z, d * x + e * y + f * z, g * x + h * y + i * z)
                        for x, y, z in points]
            live = (id(s.mesh), id(s.mesh.draft))
            self._world = {k: v for k, v in self._world.items() if k in live}
            cached = self._world[id(mesh)] = (key, xf(mesh.verts), xf(mesh.normals), xf(mesh.centroids))
        return cached

    # --- stage 2: shading -------------------------------------------------------
    def _display_lut(self):
        """Linear value -> display byte, with gamma, contrast and tones baked in."""
        s = self.scene
        key = (s.mode, s.tones, s.contrast)
        if self._lut_key != key:
            lut = []
            for i in range(LUT_SIZE + 1):
                x = _clamp(0.5 + ((i / LUT_SIZE) ** (1.0 / 2.2) - 0.5) * s.contrast)
                if s.mode == 'tones':
                    x = 0.08 + 0.87 * min(s.tones - 1, int(x * s.tones)) / (s.tones - 1)
                lut.append(int(x * 255 + 0.5))
            self._lut, self._lut_key = lut, key
        return self._lut

    def _light_terms(self):
        """Per light: direction and color premultiplied by intensity and plaster color."""
        s = self.scene
        ar, ag, ab = s.albedo
        return [(l.dir[0], l.dir[1], l.dir[2], l.intensity * l.color[0] * ar, l.intensity * l.color[1] * ag,
                 l.intensity * l.color[2] * ab) for l in s.lights]

    def _to_rgb(self, r, g, b, lut):
        top = LUT_SIZE
        if self.scene.mode != 'color':
            v = lut[int(min(1.0, 0.2126 * r + 0.7152 * g + 0.0722 * b) * top)]
            return v * 0x10101
        return (lut[int(min(1.0, r) * top)] << 16) | (lut[int(min(1.0, g) * top)] << 8) | lut[int(min(1.0, b) * top)]

    def shade_normal(self, n):
        """Display color (0xRRGGBB) of a surface normal."""
        s = self.scene
        nx, ny, nz = n
        ar, ag, ab = s.albedo
        r, g, b = s.ambient * ar, s.ambient * ag, s.ambient * ab
        for lx, ly, lz, cr, cg, cb in self._light_terms():
            k = nx * lx + ny * ly + nz * lz
            if k > 0.0:
                r += k * cr
                g += k * cg
                b += k * cb
        return self._to_rgb(r, g, b, self._display_lut())

    def _shade_data(self, quality):
        """One (brush, pen) per face, from its normal and the lights."""
        s = self.scene
        world_key, _, normals, _ = self._world_data(quality)
        lights_key = tuple((l.dir, l.intensity, l.color) for l in s.lights)
        key = (world_key, lights_key, s.mode, s.tones, s.contrast, s.ambient, s.albedo)
        cached = self._shade.get(quality)
        if cached is not None and cached[0] == key:
            return cached[1]

        styles = {}
        lut = self._display_lut()
        top = LUT_SIZE
        gray = s.mode != 'color'
        terms = self._light_terms()
        ar, ag, ab = s.albedo
        ambient = (s.ambient * ar, s.ambient * ag, s.ambient * ab)
        face_styles = []
        append = face_styles.append
        for nx, ny, nz in normals:
            r, g, b = ambient
            for lx, ly, lz, cr, cg, cb in terms:
                k = nx * lx + ny * ly + nz * lz
                if k > 0.0:
                    r += k * cr
                    g += k * cg
                    b += k * cb
            # Inlined _to_rgb: this loop runs once per face.
            if gray:
                y = 0.2126 * r + 0.7152 * g + 0.0722 * b
                rgb = lut[int((y if y < 1.0 else 1.0) * top)] * 0x10101
            else:
                rgb = ((lut[int((r if r < 1.0 else 1.0) * top)] << 16) | (lut[int((g if g < 1.0 else 1.0) * top)] << 8)
                       | lut[int((b if b < 1.0 else 1.0) * top)])
            st = styles.get(rgb)
            if st is None:
                color = QtGui.QColor((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255)
                st = styles[rgb] = (QtGui.QBrush(color), QtGui.QPen(color, 1.0))
            append(st)
        self._shade[quality] = (key, face_styles)
        return face_styles

    # --- stage 3: projection and drawing -----------------------------------------
    def render(self, width, height, quality='final', transparent=False):
        """Render the scene into a new QImage of the given pixel size."""
        t0 = perf_counter()
        s = self.scene
        _, verts, normals, centroids = self._world_data(quality)
        face_styles = self._shade_data(quality)
        t1 = perf_counter()

        image = QtGui.QImage(max(1, width), max(1, height), FMT_ARGB32_PRE if transparent else FMT_RGB32)
        if transparent:
            image.fill(QtGui.QColor(TRANSPARENT))
        else:
            image.fill(QtGui.QColor(*[int(c * 255) for c in s.background]))

        forward, right, up, offset = s.camera_basis()
        fov = 2.0 * atan(12.0 / s.lens)
        dist = FRAME_RADIUS / s.zoom / sin(fov / 2.0)
        ex, ey, ez = V.mul(offset, dist)
        short = min(width, height)
        focal = 0.5 * short / tan(fov / 2.0)
        cx, cy = width * 0.5 + s.pan_x * short, height * 0.5 + s.pan_y * short
        fx, fy, fz = forward
        rx, ry, rz = right
        ux, uy, uz = up
        QPointF, QPolygonF = QtCore.QPointF, QtGui.QPolygonF

        def project(p):
            dx, dy, dz = p[0] - ex, p[1] - ey, p[2] - ez
            k = focal / max(NEAR, dx * fx + dy * fy + dz * fz)
            return QPointF(cx + (dx * rx + dy * ry + dz * rz) * k, cy - (dx * ux + dy * uy + dz * uz) * k)

        points = [project(p) for p in verts]
        order = []
        for fi, (c, n) in enumerate(zip(centroids, normals)):
            dx, dy, dz = c[0] - ex, c[1] - ey, c[2] - ez
            if dx * n[0] + dy * n[1] + dz * n[2] < 0.0:  # faces the camera
                order.append((dx * fx + dy * fy + dz * fz, fi))
        order.sort(reverse=True)  # far to near

        final = quality == 'final'
        painter = QtGui.QPainter(image)
        if final:
            painter.setRenderHint(ANTIALIAS)
        else:
            painter.setPen(NO_PEN)
        faces = self.mesh_for(quality).faces
        for _, fi in order:
            brush, pen = face_styles[fi]
            painter.setBrush(brush)
            if final:
                painter.setPen(pen)
            painter.drawPolygon(QPolygonF([points[k] for k in faces[fi]]))
        guides = s.mesh.guides if s.show_guides else None
        if guides is not None:
            self._draw_guides(painter, guides, (ex, ey, ez), project, max(1.0, short / 360.0), final)
        painter.end()
        t2 = perf_counter()
        self.stats = {'quality': quality, 'size': (width, height), 'faces': len(order),
                      'shade_ms': (t1 - t0) * 1000.0, 'draw_ms': (t2 - t1) * 1000.0,
                      'total_ms': (t2 - t0) * 1000.0}
        return image

    def _draw_guides(self, painter, guides, eye, project, width, antialias):
        """Proportion guides over the frame: solid where their side of the guide box faces the
        camera, dashed and fainter where the box hides them."""
        (a, b, c), (d, e, f), (g, h, i) = self.scene.head_matrix()

        def rotate(p):
            x, y, z = p
            return (a * x + b * y + c * z, d * x + e * y + f * z, g * x + h * y + i * z)

        segments, side_points, side_normals = guides.transformed(rotate)
        ex, ey, ez = eye
        facing = [(p[0] - ex) * n[0] + (p[1] - ey) * n[1] + (p[2] - ez) * n[2] < 0.0
                  for p, n in zip(side_points, side_normals)]
        painter.save()
        if antialias:
            painter.setRenderHint(ANTIALIAS)
        for front in (False, True):  # hidden lines first, so visible ones stay on top
            lines = {}
            for p0, p1, sides, kind in segments:
                if any(facing[k] for k in sides) == front:
                    lines.setdefault(kind, []).append(QtCore.QLineF(project(p0), project(p1)))
            for kind, group in lines.items():
                painter.setPen(self._guide_pen(kind, front, width))
                painter.drawLines(group)
        painter.restore()

    def _guide_pen(self, kind, front, width):
        key = (kind, front, width)
        pen = self._guide_pens.get(key)
        if pen is None:
            if len(self._guide_pens) > 32:
                self._guide_pens.clear()
            r, g, b = GUIDE_COLORS.get(kind, GUIDE_COLORS['box'])
            color = QtGui.QColor(r, g, b, GUIDE_ALPHA[front])
            pen = QtGui.QPen(color, width) if front else QtGui.QPen(color, width * 0.8, DASH_LINE)
            self._guide_pens[key] = pen
        return pen
