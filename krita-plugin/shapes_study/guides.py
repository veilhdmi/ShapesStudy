"""Proportion guides: a box around the head, horizontal bands and side circles.

A model can ship them in a sidecar file next to its OBJ (``name.guides.json``, written by
dev/blender_guides.py from guides drawn in Blender). They are line segments in the model's
own frame, so they follow the head pose. Each segment knows which sides of the box it lies
on: it is drawn solid when one of those sides faces the camera and dashed when the box
hides it, the way construction lines are drawn by hand.
"""
import json
import os
from math import cos, sin, pi

CIRCLE_SEGMENTS = 48

# Box sides: 0 = -x, 1 = +x, 2 = -y (bottom), 3 = +y (top), 4 = -z (back), 5 = +z (front).
_NORMALS = ((-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0), (0.0, 0.0, 1.0))


class Guides:
    """Segments (start, end, sides, kind) in model coordinates, plus the box sides."""

    def __init__(self, lo, hi, levels, circles):
        self.side_points = []   # one point on each box side, to test which way it faces
        for axis in range(3):
            for value in (lo[axis], hi[axis]):
                p = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
                p[axis] = value
                self.side_points.append(tuple(p))
        self.side_normals = _NORMALS
        self.segments = []
        x0, y0, z0 = lo
        x1, y1, z1 = hi

        # The 12 box edges; each one lies on two sides.
        for y, sy in ((y0, 2), (y1, 3)):
            for z, sz in ((z0, 4), (z1, 5)):
                self._add((x0, y, z), (x1, y, z), (sy, sz), 'box')
        for x, sx in ((x0, 0), (x1, 1)):
            for z, sz in ((z0, 4), (z1, 5)):
                self._add((x, y0, z), (x, y1, z), (sx, sz), 'box')
            for y, sy in ((y0, 2), (y1, 3)):
                self._add((x, y, z0), (x, y, z1), (sx, sy), 'box')
        # Bands: a line around the four vertical sides at each height.
        for y in levels:
            self._add((x0, y, z0), (x1, y, z0), (4,), 'box')
            self._add((x0, y, z1), (x1, y, z1), (5,), 'box')
            self._add((x0, y, z0), (x0, y, z1), (0,), 'box')
            self._add((x1, y, z0), (x1, y, z1), (1,), 'box')
        # Circles, on the box side nearest to them along their flat axis.
        for center, radius, axis in circles:
            mid = (lo[axis] + hi[axis]) * 0.5
            side = axis * 2 + (1 if center[axis] > mid else 0)
            a1, a2 = [i for i in range(3) if i != axis]
            ring = []
            for k in range(CIRCLE_SEGMENTS):
                t = 2.0 * pi * k / CIRCLE_SEGMENTS
                p = list(center)
                p[a1] += radius * cos(t)
                p[a2] += radius * sin(t)
                ring.append(tuple(p))
            for k in range(CIRCLE_SEGMENTS):
                self._add(ring[k], ring[(k + 1) % CIRCLE_SEGMENTS], (side,), 'circle')

    def _add(self, a, b, sides, kind):
        self.segments.append((a, b, sides, kind))

    def transformed(self, rotate):
        """Segments, side points and side normals moved by ``rotate`` (the head pose, a rotation
        about the origin, so it applies to points and normals alike)."""
        return ([(rotate(a), rotate(b), sides, kind) for a, b, sides, kind in self.segments],
                [rotate(p) for p in self.side_points], [rotate(n) for n in self.side_normals])


def load_guides(obj_path, frame):
    """The guides stored next to an OBJ (``name.guides.json``), in the mesh frame, or None."""
    path = os.path.splitext(obj_path)[0] + '.guides.json'
    if not os.path.isfile(path):
        return None
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
        (cx, cy, cz), s = frame

        def place(p):
            return ((float(p[0]) - cx) * s, (float(p[1]) - cy) * s, (float(p[2]) - cz) * s)

        lo, hi = place(data['box'][0]), place(data['box'][1])
        levels = [(float(y) - cy) * s for y in data.get('levels', [])]
        circles = [(place(c['center']), float(c['radius']) * s, 'xyz'.index(c.get('axis', 'x')))
                   for c in data.get('circles', [])]
        return Guides(lo, hi, levels, circles)
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None  # a broken guides file must not stop the model from loading
