"""Meshes: the bundled models, a minimal OBJ loader and a fallback head built in code.

Convention: +Y is up and the face looks toward +Z, which matches a default Blender
OBJ export (Forward -Z, Up Y) of a head modelled facing the Front view.
"""
import os
from math import sin, cos, exp, pi

from . import vec as V
from .guides import load_guides

TARGET_EXTENT = 2.5  # every mesh is rescaled so its largest side is this long

_MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models')

# Bundled models: key, menu name, file in models/, credit. A model whose file is missing is
# left out of the menu. Proportion guides come from an optional "<file>.guides.json".
BUILTIN_MODELS = [
    ('head', 'Head', 'planes_head.obj',
     '"planes of the head Asaro" by IdonKorch, CC BY 4.0 (simplified into planes)'),
    ('skull', 'Skull', 'skull_planes.obj',
     '"Skull Planes" by dorodo, CC BY-ND 4.0 (simplified)'),
]
DEFAULT_KEY = 'head'


class Mesh:
    """A model ready to draw. Every polygon (a "plane") is kept as one convex face when it is
    convex, or split into convex triangles when it is not; the pieces of one plane share the
    plane's normal, so the whole plane gets one tone, as in a planes study."""

    def __init__(self, verts, faces, name, source=None, frame=None):
        self.name = name
        self.source = source   # file path of a user model; None for the bundled ones
        self.key = None        # BUILTIN_MODELS key of a bundled model
        self.credit = None
        self.draft = None      # optional lighter Mesh drawn while the user drags
        self.guides = None     # optional proportion guides (guides.Guides)
        self.verts, polygons, self.frame = self._normalized(verts, faces, frame)
        self.faces, self.normals, self.centroids = [], [], []
        self.plane_of = []     # face index -> index of the plane (source polygon) it belongs to
        self.planes = 0
        for poly in polygons:
            pts = [self.verts[i] for i in poly]
            n = _newell(pts)
            if V.length(n) < 1e-12:
                continue  # degenerate polygon
            n = V.normalize(n)
            for piece in _convex_pieces(pts, n):
                face = tuple(poly[i] for i in piece)
                fp = [self.verts[i] for i in face]
                k = 1.0 / len(fp)
                self.faces.append(face)
                self.plane_of.append(self.planes)
                self.normals.append(n)
                self.centroids.append((sum(p[0] for p in fp) * k, sum(p[1] for p in fp) * k,
                                       sum(p[2] for p in fp) * k))
            self.planes += 1
        if not self.faces:
            raise ValueError('The model has no usable faces.')
        if self._signed_volume() < 0:  # inward winding: flip so back-face culling works
            self.faces = [tuple(reversed(f)) for f in self.faces]
            self.normals = [V.mul(n, -1.0) for n in self.normals]

    @staticmethod
    def _normalized(verts, faces, frame=None):
        """Center the model and scale it to TARGET_EXTENT, or reuse another mesh's frame
        (center, scale) so a draft version lines up exactly with its detailed version."""
        if not verts:
            raise ValueError('The model has no vertices.')
        if frame is None:
            lo = [min(v[i] for v in verts) for i in range(3)]
            hi = [max(v[i] for v in verts) for i in range(3)]
            center = tuple((lo[i] + hi[i]) * 0.5 for i in range(3))
            frame = (center, TARGET_EXTENT / (max(hi[i] - lo[i] for i in range(3)) or 1.0))
        (cx, cy, cz), s = frame
        out = [((x - cx) * s, (y - cy) * s, (z - cz) * s) for x, y, z in verts]
        faces = [tuple(f) for f in faces if len(f) >= 3 and all(0 <= i < len(out) for i in f)]
        if not faces:
            raise ValueError('The model has no faces.')
        return out, faces, frame

    def _signed_volume(self):
        total = 0.0
        for face in self.faces:
            pts = [self.verts[i] for i in face]
            total += V.dot(pts[0], _newell(pts))
        return total


def _newell(pts):
    """Unnormalized polygon normal (Newell's method); its length is twice the area."""
    nx = ny = nz = 0.0
    count = len(pts)
    for i in range(count):
        x1, y1, z1 = pts[i]
        x2, y2, z2 = pts[(i + 1) % count]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return (nx, ny, nz)


def _convex_pieces(pts, normal):
    """Index tuples (into pts) of convex pieces covering a polygon: the polygon itself when it
    is convex, otherwise ear-clipped triangles. Winding is kept, so each piece faces `normal`."""
    count = len(pts)
    if count == 3:
        return [(0, 1, 2)]
    # Project onto the plane's dominant axis; the cyclic axis order keeps the handedness.
    axis = max(range(3), key=lambda i: abs(normal[i]))
    a1, a2 = ((1, 2), (2, 0), (0, 1))[axis]
    sign = 1.0 if normal[axis] > 0 else -1.0
    p2 = [(p[a1], p[a2]) for p in pts]
    eps = 1e-14

    def turn(a, b, c):
        (ax, ay), (bx, by), (cx, cy) = p2[a], p2[b], p2[c]
        return ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) * sign

    if all(turn(i - 1, i, (i + 1) % count) >= -eps for i in range(count)):
        return [tuple(range(count))]

    def inside(j, a, b, c):
        return turn(a, b, j) >= 0 and turn(b, c, j) >= 0 and turn(c, a, j) >= 0

    idx = list(range(count))
    tris = []
    while len(idx) > 3:
        m = len(idx)
        for k in range(m):
            a, b, c = idx[k - 1], idx[k], idx[(k + 1) % m]
            if turn(a, b, c) <= eps:
                continue  # reflex or flat corner: not an ear
            if any(inside(j, a, b, c) for j in idx if j not in (a, b, c) and p2[j] not in (p2[a], p2[b], p2[c])):
                continue
            tris.append((a, b, c))
            idx.pop(k)
            break
        else:  # no ear (self-intersecting outline): fall back to a fan for the rest
            tris.extend((idx[0], idx[i], idx[i + 1]) for i in range(1, len(idx) - 1))
            return tris
    tris.append(tuple(idx))
    return tris


def load_obj(path, frame=None, guides=True):
    verts, faces = [], []
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if line.startswith('v '):
                parts = line.split()
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith('f '):
                face = []
                for token in line.split()[1:]:
                    index = int(token.split('/')[0])
                    face.append(index - 1 if index > 0 else len(verts) + index)
                if len(face) >= 3:
                    faces.append(face)
    name = os.path.splitext(os.path.basename(path))[0]
    mesh = Mesh(verts, faces, name, source=path, frame=frame)
    if guides:
        mesh.guides = load_guides(path, mesh.frame)
    return mesh


def builtin_models():
    """(key, menu name) of the bundled models that are installed."""
    return [(key, name) for key, name, filename, _ in BUILTIN_MODELS
            if os.path.isfile(os.path.join(_MODELS, filename))]


def load_builtin(key=DEFAULT_KEY):
    """A bundled model (with its lighter "_draft.obj" version if there is one). Falls back to
    the default head, and to the simple head built in code if no model file is installed."""
    entries = {entry[0]: entry for entry in BUILTIN_MODELS}
    for k in (key, DEFAULT_KEY):
        if k not in entries:
            continue
        _, name, filename, credit = entries[k]
        path = os.path.join(_MODELS, filename)
        try:
            mesh = load_obj(path)
        except (OSError, ValueError, IndexError):
            continue
        mesh.name, mesh.source, mesh.key, mesh.credit = name, None, k, credit
        try:
            mesh.draft = load_obj(os.path.splitext(path)[0] + '_draft.obj', frame=mesh.frame, guides=False)
        except (OSError, ValueError, IndexError):
            mesh.draft = None
        return mesh
    return simple_head()


def default_head():
    return load_builtin(DEFAULT_KEY)


# ---------------------------------------------------------------------------
# Simple head: a lofted, faceted head built in code. Only a fallback.
# ---------------------------------------------------------------------------

# (y, half width front, half width back, front depth, back depth, center z,
#  front squareness, chin narrowing)
_RINGS = [
    (0.94, 0.33, 0.33, 0.30, 0.40, -0.06, 2.0, 0.00),
    (0.82, 0.53, 0.53, 0.52, 0.68, -0.06, 2.1, 0.00),
    (0.64, 0.66, 0.66, 0.68, 0.88, -0.05, 2.3, 0.00),
    (0.44, 0.72, 0.72, 0.76, 0.98, -0.04, 2.5, 0.00),
    (0.26, 0.74, 0.74, 0.80, 1.02, -0.04, 2.6, 0.00),
    (0.13, 0.73, 0.73, 0.82, 1.01, -0.04, 2.6, 0.00),
    (0.04, 0.72, 0.72, 0.80, 0.99, -0.04, 2.5, 0.00),
    (-0.05, 0.71, 0.71, 0.79, 0.96, -0.04, 2.4, 0.00),
    (-0.15, 0.71, 0.70, 0.79, 0.92, -0.04, 2.3, 0.05),
    (-0.26, 0.69, 0.68, 0.80, 0.87, -0.04, 2.2, 0.10),
    (-0.36, 0.67, 0.64, 0.80, 0.80, -0.04, 2.1, 0.14),
    (-0.45, 0.65, 0.58, 0.80, 0.72, -0.04, 2.0, 0.18),
    (-0.55, 0.63, 0.50, 0.81, 0.64, -0.04, 2.0, 0.22),
    (-0.65, 0.61, 0.45, 0.81, 0.60, -0.04, 2.0, 0.28),
    (-0.76, 0.58, 0.42, 0.78, 0.58, -0.05, 2.0, 0.36),
    (-0.87, 0.52, 0.40, 0.74, 0.58, -0.06, 2.0, 0.45),
    (-0.96, 0.44, 0.39, 0.64, 0.58, -0.08, 2.0, 0.50),
    (-1.03, 0.42, 0.38, 0.36, 0.56, -0.10, 2.0, 0.20),
    (-1.12, 0.37, 0.37, 0.30, 0.42, -0.22, 2.0, 0.00),
    (-1.36, 0.36, 0.36, 0.33, 0.40, -0.24, 2.0, 0.00),
    (-1.62, 0.40, 0.40, 0.38, 0.42, -0.26, 2.0, 0.00),
]

# Angles around each ring, 0 = front. Denser at the front for the nose and eyes.
_HALF = [0.12, 0.25, 0.40, 0.55, 0.72, 0.90, 1.10, 1.32, 1.55, 1.80, 2.10, 2.45, 2.80]
_THETAS = [0.0] + _HALF + [pi] + [-t for t in reversed(_HALF)]

_NOSE = [(0.10, 0.0), (0.04, 0.03), (-0.05, 0.06), (-0.15, 0.11), (-0.26, 0.18),
         (-0.36, 0.26), (-0.45, 0.10), (-0.50, 0.0)]


def _g(value, center, width):
    d = (value - center) / width
    return exp(-d * d)


def _table(table, y):
    if y >= table[0][0]:
        return table[0][1]
    for (y0, v0), (y1, v1) in zip(table, table[1:]):
        if y1 <= y <= y0:
            return v0 + (v1 - v0) * (y0 - y) / (y0 - y1)
    return table[-1][1]


def _spow(value, exponent):
    return (abs(value) ** exponent) * (1.0 if value >= 0 else -1.0)


def _ring_point(row, theta):
    y, a_front, a_back, front, back, cz, square, chin = row
    s, c = sin(theta), cos(theta)
    t = abs(theta)
    if c >= 0:
        width, depth, p = a_front * (1.0 - chin * c * c), front, square
    else:
        width = a_front + (a_back - a_front) * min(1.0, -c * 1.6)
        depth, p = back, 2.2
    x = width * _spow(s, 2.0 / p)
    z = cz + depth * _spow(c, 2.0 / p)

    # Front features, pushed along +Z.
    nose_w = 0.13 + 0.09 * min(1.0, max(0.0, (0.04 - y) / 0.4))
    dz = _table(_NOSE, y) * max(0.0, 1.0 - t / nose_w)
    dz += 0.05 * _g(y, -0.43, 0.06) * _g(t, 0.18, 0.08)        # nostril wings
    dz += -0.10 * _g(y, -0.04, 0.07) * _g(t, 0.40, 0.17)       # eye sockets
    dz += 0.05 * _g(y, 0.12, 0.06) * _g(t, 0.35, 0.30)         # brow ridge
    dz += 0.05 * _g(y, -0.62, 0.12) * _g(t, 0.0, 0.5)          # muzzle
    dz += 0.05 * _g(y, -0.88, 0.07) * _g(t, 0.0, 0.3)          # chin
    # Side features, pushed outward.
    radial = 0.05 * _g(y, -0.15, 0.08) * _g(t, 0.85, 0.25)     # cheekbones
    radial -= 0.035 * _g(y, -0.48, 0.10) * _g(t, 1.00, 0.25)   # cheek hollows
    radial -= 0.03 * _g(y, 0.15, 0.10) * _g(t, 1.10, 0.20)     # temples
    radial += 0.03 * _g(y, -0.80, 0.08) * _g(t, 1.55, 0.25)    # jaw corners
    radial += 0.05 * _g(y, -0.20, 0.13) * _g(t, 1.75, 0.12)    # ears
    if c > 0:
        z += dz * c
    return (x + radial * s, y, z + radial * c)


def simple_head():
    verts = [(0.0, 1.0, -0.06)]  # crown
    count = len(_THETAS)
    for row in _RINGS:
        verts.extend(_ring_point(row, th) for th in _THETAS)
    last = _RINGS[-1]
    verts.append((0.0, last[0], last[5]))  # bottom of the neck
    bottom = len(verts) - 1

    def ring(r, j):
        return 1 + r * count + (j % count)

    faces = [(0, ring(0, j + 1), ring(0, j)) for j in range(count)]
    for r in range(len(_RINGS) - 1):
        for j in range(count):
            faces.append((ring(r, j), ring(r, j + 1), ring(r + 1, j + 1), ring(r + 1, j)))
    r = len(_RINGS) - 1
    faces.extend((bottom, ring(r, j), ring(r, j + 1)) for j in range(count))
    return Mesh(verts, faces, 'Simple head')
