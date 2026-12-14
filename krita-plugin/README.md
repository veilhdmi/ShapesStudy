# ShapesStudy for Krita

A free Krita docker that shows a lit 3D planes-of-the-head reference next to your canvas. It is written for modest
PCs: pure Python and QPainter, no OpenGL, no browser and no extra installs.

- **Models:** a menu next to "Send to layer" switches between the planes head, a skull and your own OBJ.
- **Proportion guides:** a box around the head with the thirds (hairline, brow, nose base, chin) and the cranium
  circles on its sides. They follow the head pose; lines hidden behind the box are dashed. They were drawn in Blender
  over the head and exported with `dev/blender_guides.py`, so they can be redrawn without touching the code.

## Install

1. In Krita: **Tools > Scripts > Import Python Plugin from File…** and pick `dist/shapes_study.zip`.
2. Accept enabling the plugin (or enable it in **Settings > Configure Krita > Python Plugin Manager**).
3. Restart Krita, then open **Settings > Dockers > ShapesStudy**.

Works with Krita 5.x (PyQt5) and Krita 6.x (PyQt6).

## How it stays light

- **No idle work.** It renders only when something changes. There is no animation loop.
- **Progressive frames.** While you drag, it draws a half-resolution draft without antialiasing. Once you stop for
  180 ms, it draws one sharp frame.
- **Staged caches.** Head pose → shading and shadows → camera projection. Orbiting the camera only redoes the
  projection, and moving one light only recomputes that light's shadows.
- **A model made of planes.** The 1M-triangle sculpture is first reduced to 20,000 triangles, then every group of
  faces that meet at less than 12° is merged into one flat polygon (Blender's planar decimation): 2,565 planes.
  A plain triangle decimator leaves long thin triangles, so shadows zigzag along them; here the terminator follows
  real plane edges. Each plane is drawn as one convex face, or as convex pieces that share the plane's normal (one
  tone per plane), and pieces of one plane never shade each other.
- **Optional draft model.** A model can ship a lighter `*_draft.obj` that is drawn while you drag. The default
  head does not use one: its planes stay the same while you move the light.
- **Small faces are sampled.** In a shadow map, a face only a few pixels wide can lose all of them to its neighbors.
  Such faces are tested with a few sample points instead of a pixel count, so lit faces do not show as shadow noise.

Cast shadows use an ID buffer seen from each light: every face that faces the light is painted there in a unique
color, nearest last, so the pixels a face keeps are the part of it that light reaches. In the final frame, faces that
are only partly lit are subdivided and each piece is tested, which draws shadow shapes such as the Rembrandt triangle.

Measured outside Krita (`dev/preview.py --bench`; the numbers vary between runs):

| Action | Time per frame |
| --- | --- |
| Orbit the camera (draft) | 8–9 ms |
| Drag a light (draft, shadows recomputed) | 39–46 ms |
| Sharp frame after you stop | 14–120 ms |
| Extra memory | about 17 MB |

## Files

| Path | What it is |
| --- | --- |
| `shapes_study/render.py` | Scene, lights, shadow maps and the software renderer |
| `shapes_study/ui.py` | Viewport, light ball and the Light / Pose / Look tabs (no Krita imports) |
| `shapes_study/docker.py` | Krita docker, saved settings, "Send to layer" |
| `shapes_study/mesh.py` | OBJ loader, bundled models, fallback head built in code |
| `shapes_study/guides.py` | Proportion guides read from a model's `*.guides.json` |
| `shapes_study/qt_compat.py` | PyQt5 / PyQt6 differences |
| `dev/preview.py` | Run the panel or a benchmark without Krita (needs PyQt5 or PyQt6) |
| `dev/blender_planar.py` | Make a planes model from a `.glb` with headless Blender (used for the head and the skull) |
| `dev/blender_guides.py` | Export guides drawn in Blender (boxes and circles) to `*.guides.json` |
| `dev/decimate_glb.py` | Plain triangle decimation of a `.glb` (needs numpy and fast-simplification) |
| `dev/build_zip.py` | Build the installable zip |

## Credits

Default model: "planes of the head Asaro" by IdonKorch
([Sketchfab](https://sketchfab.com/3d-models/planes-of-the-head-asaro-a8949dea30ad48f5936c6c5848674858)),
licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), simplified from 1,023,640 triangles into 2,565
planes.

Skull: "Skull Planes" by dorodo
([Sketchfab](https://sketchfab.com/3d-models/skull-planes-2363b34481234eab996d6a5c3f7ee3fa)), licensed
[CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/), reduced from 206,346 triangles to 2,744 faces.
Because of the NoDerivatives clause, the simplified skull is not in this repository: it is rebuilt locally, and
`dev/build_zip.py` warns when a zip contains it. Do not publish such a zip without the author's permission.

To rebuild the models and the guides (Blender installed; the `.glb` files are downloaded from Sketchfab):

```
blender --background --factory-startup --python dev/blender_planar.py -- ../planes_of_the_head_asaro.glb out 12 --pre 20000
blender --background --factory-startup --python dev/blender_planar.py -- ../skull_planes.glb out 8 --pre 5000 --turn 180
blender --background ../blender/planes_head_planar.blend --python dev/blender_guides.py -- "Planar 12 deg (2,565 planes)" shapes_study/models/planes_head.guides.json
```

Copy `out/planar_12.obj` to `shapes_study/models/planes_head.obj` and `out/planar_8.obj` to
`shapes_study/models/skull_planes.obj`.

## License

Code: [GPL-3.0](../LICENSE). Head model: CC BY 4.0. Skull model: CC BY-ND 4.0 (local builds only). See
`shapes_study/models/CREDITS.txt`.
