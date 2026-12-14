"""Export proportion guides drawn in Blender to the JSON file the plugin reads (run headless).

    blender --background FILE.blend --python dev/blender_guides.py -- "REFERENCE OBJECT" OUT.guides.json

Draw the guides over the planes model that was exported as the plugin's OBJ (the reference object):

- boxes (8 vertices, 6 faces): the biggest one is the head box; every other box marks a band, and the
  heights of its top and bottom become horizontal lines around the head box (for example the thirds);
- circles (closed loops without faces): drawn on the side of the head box they sit on (the cranium ball).

Every other object is ignored. The coordinates are written in the OBJ's own frame (Y up, face toward +Z),
so the plugin can place them with the same centering and scale as the model.
"""
import json
import sys

import bpy

EPS = 1e-3  # relative to the head box size: heights closer than this are one line


def to_obj(p):
    """Blender (Z up, face toward -Y) to the OBJ frame (Y up, face toward +Z)."""
    return (p[0], p[2], -p[1])


def bounds(points):
    return ([min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)])


def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    ref_name, out_path = argv[0], argv[1]
    ref = bpy.data.objects[ref_name]
    to_local = ref.matrix_world.inverted()

    boxes, circles = [], []
    for obj in bpy.data.objects:
        if obj is ref or obj.type != 'MESH':
            continue
        mesh = obj.data
        pts = [to_obj(to_local @ (obj.matrix_world @ v.co)) for v in mesh.vertices]
        if len(mesh.vertices) == 8 and len(mesh.polygons) == 6:
            lo, hi = bounds(pts)
            boxes.append((lo, hi, obj.name))
        elif len(mesh.polygons) == 0 and len(mesh.vertices) >= 8 and len(mesh.edges) == len(mesh.vertices):
            circles.append((pts, obj.name))
    if not boxes:
        raise SystemExit('No guide box found (a mesh with 8 vertices and 6 faces).')

    def volume(box):
        lo, hi, _ = box
        return (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])

    boxes.sort(key=volume, reverse=True)
    lo, hi, box_name = boxes[0]
    size = max(hi[i] - lo[i] for i in range(3))
    levels = []
    for b_lo, b_hi, _ in boxes[1:]:
        for y in (b_lo[1], b_hi[1]):
            if all(abs(y - other) > EPS * size for other in levels):
                levels.append(y)
    levels.sort()

    out_circles = []
    for pts, name in circles:
        c_lo, c_hi = bounds(pts)
        extent = [c_hi[i] - c_lo[i] for i in range(3)]
        axis = min(range(3), key=lambda i: extent[i])  # the circle is flat along this axis
        center = [(c_lo[i] + c_hi[i]) * 0.5 for i in range(3)]
        radius = sum(extent[i] for i in range(3) if i != axis) / 4.0
        out_circles.append({'center': [round(c, 5) for c in center], 'radius': round(radius, 5),
                            'axis': 'xyz'[axis]})
        print(f'CIRCLE {name}: center {center}, radius {radius:.4f}, flat along {"xyz"[axis]}')

    data = {
        'about': f'Proportion guides drawn over "{ref_name}" in Blender; OBJ frame (Y up, face toward +Z).',
        'box': [[round(c, 5) for c in lo], [round(c, 5) for c in hi]],
        'levels': [round(y, 5) for y in levels],
        'circles': out_circles,
    }
    with open(out_path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(data, handle, indent=1)
        handle.write('\n')
    print(f'BOX {box_name}: {lo} .. {hi}')
    print(f'LEVELS {levels}')
    print('WROTE', out_path)


if __name__ == '__main__':
    main()
