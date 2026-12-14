"""Planar simplification of a planes-of-the-head model with Blender (run headless).

    blender --background --factory-startup --python dev/blender_planar.py -- MODEL.glb OUT_DIR ANGLE [ANGLE ...]
        [--pre TRIANGLES] [--blend FILE.blend]

For each angle (degrees), faces that meet at less than that angle are merged into one flat
polygon ("Decimate > Planar" in Blender), so the shadows follow the real plane edges instead
of a decimator's thin triangles. Writes OUT_DIR/planar_<angle>.obj (n-gons, Y up, face +Z)
and optionally a .blend with every version side by side to inspect in Blender.

--pre first reduces the model to that many triangles with the regular (collapse) decimator,
which removes sculpting noise that would otherwise survive as many tiny planes.
"""
import math
import os
import sys
import time

import bmesh
import bpy

HEADER = [
    'planes of the head Asaro - planar simplification ({detail})',
    'Author: IdonKorch (https://sketchfab.com/hellneroooo93)',
    'License: CC-BY-4.0 (http://creativecommons.org/licenses/by/4.0/)',
    'Source: https://sketchfab.com/3d-models/planes-of-the-head-asaro-a8949dea30ad48f5936c6c5848674858',
]


def parse_args():
    argv = sys.argv[sys.argv.index('--') + 1:]
    opts = {'pre': None, 'blend': None}
    rest = []
    i = 0
    while i < len(argv):
        if argv[i] in ('--pre', '--blend'):
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    return rest[0], rest[1], [float(a) for a in rest[2:]], opts


def import_joined(path):
    """Import the glb and return one welded mesh object with transforms applied."""
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for obj in meshes:
        part = bmesh.new()
        part.from_mesh(obj.evaluated_get(depsgraph).data)
        part.transform(obj.matrix_world)
        tmp = bpy.data.meshes.new('tmp')
        part.to_mesh(tmp)
        part.free()
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    size = max((max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts)) for i in range(3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=size * 1e-5)
    return bm


def bm_to_object(bm, name, collection):
    """A fresh mesh object (no custom normals, flat shading) from a bmesh."""
    verts = [v.co.copy() for v in bm.verts]
    bm.verts.index_update()
    polys = [[v.index for v in f.verts] for f in bm.faces]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], polys)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def collapse(bm, triangles):
    """Regular (collapse) decimation to about `triangles`, via a temporary modifier."""
    col = bpy.context.scene.collection
    obj = bm_to_object(bm, 'pre', col)
    count = sum(len(f.verts) - 2 for f in bm.faces)
    mod = obj.modifiers.new('decimate', 'DECIMATE')
    mod.decimate_type = 'COLLAPSE'
    mod.ratio = min(1.0, triangles / count)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    out = bmesh.new()
    out.from_mesh(evaluated.to_mesh())
    evaluated.to_mesh_clear()
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    return out


def planar(bm, angle_deg):
    out = bm.copy()
    bmesh.ops.dissolve_limit(out, angle_limit=math.radians(angle_deg), use_dissolve_boundaries=False,
                             verts=out.verts, edges=out.edges)
    return out


def write_obj(bm, path, detail):
    """OBJ with n-gons, converted from Blender's Z-up to Y-up / face +Z (the glTF orientation)."""
    bm.verts.index_update()
    with open(path, 'w', encoding='utf-8', newline='\n') as out:
        for line in HEADER:
            out.write('# ' + line.format(detail=detail) + '\n')
        for v in bm.verts:
            x, y, z = v.co
            out.write(f'v {x:.5f} {z:.5f} {-y:.5f}\n')
        for f in bm.faces:
            out.write('f ' + ' '.join(str(v.index + 1) for v in f.verts) + '\n')


def main():
    model, out_dir, angles, opts = parse_args()
    os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t = time.time()
    base = import_joined(model)
    original = base.copy() if opts['blend'] else None
    print(f'IMPORT {len(base.faces):,} faces, {len(base.verts):,} verts in {time.time() - t:.1f} s')
    if opts['pre']:
        t = time.time()
        base = collapse(base, int(opts['pre']))
        print(f'PRE {len(base.faces):,} faces in {time.time() - t:.1f} s')

    keep = bpy.data.collections.new('Planar versions')
    bpy.context.scene.collection.children.link(keep)
    for i, angle in enumerate(angles):
        t = time.time()
        bm = planar(base, angle)
        tris = sum(len(f.verts) - 2 for f in bm.faces)
        detail = f'{angle:g} degrees' + (f', pre-reduced to {int(opts["pre"]):,} triangles' if opts['pre'] else '')
        path = os.path.join(out_dir, f'planar_{angle:g}.obj')
        write_obj(bm, path, detail)
        print(f'ANGLE {angle:5.1f}: {len(bm.faces):6,} planes, {tris:7,} triangles, {len(bm.verts):6,} verts '
              f'in {time.time() - t:5.1f} s -> {path}')
        if opts['blend']:
            obj = bm_to_object(bm, f'Planar {angle:g} deg ({len(bm.faces):,} planes)', keep)
            obj.location.x = (i + 1) * 3.0 * max(obj.dimensions)
        bm.free()

    if opts['blend']:
        # The original sits at the origin; the versions are lined up to its right.
        ref = bpy.data.collections.new('Original (1M triangles)')
        bpy.context.scene.collection.children.link(ref)
        bm_to_object(original, 'Original model', ref)
        if opts['pre']:
            bm_to_object(base, f'Pre-reduced ({int(opts["pre"]):,} triangles)', ref).location.x = -3.0 * max(
                ref.objects[0].dimensions)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opts['blend']))
        print('BLEND', os.path.abspath(opts['blend']))


if __name__ == '__main__':
    main()
