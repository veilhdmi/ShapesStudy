"""Make a low-poly OBJ for the plugin from a binary glTF (.glb).

    python dev/decimate_glb.py model.glb out.obj --faces 4000

Development tool only (the plugin itself needs neither of these):
    python -m pip install numpy fast-simplification

Steps: read every triangle primitive with its node transforms, weld duplicated
vertices (glTF splits them at UV and normal seams), then quadric decimation.
"""
import argparse
import json
import struct

import numpy as np
import fast_simplification

COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def read_glb(path):
    with open(path, 'rb') as handle:
        data = handle.read()
    magic, _, length = struct.unpack_from('<4sII', data, 0)
    if magic != b'glTF':
        raise ValueError('Not a binary glTF file.')
    offset, doc, blob = 12, None, None
    while offset < length:
        size, kind = struct.unpack_from('<I4s', data, offset)
        chunk = data[offset + 8: offset + 8 + size]
        offset += 8 + size
        if kind == b'JSON':
            doc = json.loads(chunk)
        elif kind == b'BIN\x00':
            blob = chunk
    if doc.get('extensionsRequired'):
        raise ValueError(f'Unsupported compressed glTF: {doc["extensionsRequired"]}')
    return doc, blob


def accessor(doc, blob, index):
    acc = doc['accessors'][index]
    view = doc['bufferViews'][acc['bufferView']]
    dtype = np.dtype(COMPONENT[acc['componentType']])
    width = WIDTH[acc['type']]
    start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = view.get('byteStride') or dtype.itemsize * width
    arr = np.ndarray((acc['count'], width), dtype, buffer=blob, offset=start, strides=(stride, dtype.itemsize))
    return np.array(arr)


def node_matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], dtype=float).reshape(4, 4).T
    x, y, z, w = node.get('rotation', (0, 0, 0, 1))
    rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = rot * np.array(node.get('scale', (1, 1, 1)))
    m[:3, 3] = node.get('translation', (0, 0, 0))
    return m


def collect(doc, blob):
    points, faces, base = [], [], 0

    def visit(index, parent):
        nonlocal base
        node = doc['nodes'][index]
        matrix = parent @ node_matrix(node)
        if 'mesh' in node:
            for prim in doc['meshes'][node['mesh']]['primitives']:
                if prim.get('mode', 4) != 4:
                    continue
                p = accessor(doc, blob, prim['attributes']['POSITION']).astype(float)
                p = (np.c_[p, np.ones(len(p))] @ matrix.T)[:, :3]
                if 'indices' in prim:
                    tri = accessor(doc, blob, prim['indices']).reshape(-1, 3).astype(np.int64)
                else:
                    tri = np.arange(len(p)).reshape(-1, 3)
                points.append(p)
                faces.append(tri + base)
                base += len(p)
        for child in node.get('children', []):
            visit(child, matrix)

    for index in doc['scenes'][doc.get('scene', 0)]['nodes']:
        visit(index, np.eye(4))
    return np.vstack(points), np.vstack(faces)


def weld(points, faces):
    tol = np.linalg.norm(points.max(0) - points.min(0)) * 1e-6
    keys = np.round(points / tol).astype(np.int64)
    _, first, inverse = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    faces = inverse.reshape(-1)[faces]
    good = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
    return points[first], faces[good]


def write_obj(path, points, faces, header):
    with open(path, 'w', encoding='utf-8', newline='\n') as out:
        for line in header:
            out.write(f'# {line}\n')
        for x, y, z in points:
            out.write(f'v {x:.5f} {y:.5f} {z:.5f}\n')
        for a, b, c in faces + 1:
            out.write(f'f {a} {b} {c}\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('glb')
    parser.add_argument('obj')
    parser.add_argument('--faces', type=int, default=4000)
    args = parser.parse_args()
    doc, blob = read_glb(args.glb)
    points, faces = collect(doc, blob)
    raw = len(faces)
    points, faces = weld(points, faces)
    reduction = max(0.0, 1.0 - args.faces / len(faces))
    low_points, low_faces = fast_simplification.simplify(points.astype(np.float32), faces.astype(np.int64),
                                                         target_reduction=reduction)
    extras = doc.get('asset', {}).get('extras', {})
    header = [f'{extras.get("title", "model")} - decimated from {raw:,} to {len(low_faces):,} triangles',
              f'Author: {extras.get("author", "unknown")}', f'License: {extras.get("license", "unknown")}',
              f'Source: {extras.get("source", "unknown")}']
    write_obj(args.obj, low_points, low_faces, header)
    print(f'{raw:,} triangles -> welded {len(faces):,} -> {len(low_faces):,} triangles, '
          f'{len(low_points):,} vertices: {args.obj}')


if __name__ == '__main__':
    main()
