# ShapesStudy for Krita

A free Krita docker that shows a lit 3D planes-of-the-head reference next to your canvas. It is written for modest
PCs: pure Python and QPainter, no OpenGL, no browser and no extra installs.

<!-- Demo images: put three screenshots in docs/ with these names (PNG, or change the extension here). -->
<table>
  <tr>
    <td><img src="docs/demo-1.png" alt="Demo 1" width="100%"></td>
    <td><img src="docs/demo-2.png" alt="Demo 2" width="100%"></td>
    <td><img src="docs/demo-3.png" alt="Demo 3" width="100%"></td>
  </tr>
  <tr>
    <td align="center">Caption 1</td>
    <td align="center">Caption 2</td>
    <td align="center">Caption 3</td>
  </tr>
</table>

- **Lighting:** lighting styles (Rembrandt, Loop, Split…), up to 6 lights, and a light ball to aim them.
- **Pose and camera:** turn, look up and tilt the head, camera angles and lens.
- **Look:** color, grayscale or tones (2 tones = notan), contrast, plaster and background colors.
- **Models:** a menu next to "Send to layer" switches between the planes head, a skull and your own OBJ.
- **Proportion guides:** a box around the head with the thirds (hairline, brow, nose base, chin) and the cranium
  circles on its sides. They follow the head pose, and lines hidden behind the box are dashed.
- **Send to layer:** adds the current view to your document as a new layer with a transparent background.

## Install

1. Download `shapes_study.zip` from the [Releases](../../releases) page, or build it with
   `python krita-plugin/dev/build_zip.py` (it is written to `krita-plugin/dist/`).
2. In Krita: **Tools > Scripts > Import Python Plugin from File…** and pick the zip.
3. Accept enabling the plugin (or enable it in **Settings > Configure Krita > Python Plugin Manager**).
4. Restart Krita, then open **Settings > Dockers > ShapesStudy**.

Works with Krita 5.x (PyQt5) and Krita 6.x (PyQt6).

## How it stays light

- **No idle work.** It renders only when something changes. There is no animation loop.
- **Progressive frames.** While you drag, it draws a half-resolution draft without antialiasing. Once you stop for
  180 ms, it draws one sharp frame.
- **Staged caches.** Head pose → shading → camera projection. Orbiting the camera only redoes the projection.
- **Flat planes, no cast shadows.** Every plane gets one tone from its angle to the lights, as in a plaster planes
  study, so moving a light only recomputes one color per plane.
- **A model made of planes.** The 1M-triangle head sculpture is first reduced to 20,000 triangles, then every group
  of faces that meet at less than 12° is merged into one flat polygon (Blender's planar decimation): 2,565 planes.
  Each plane is drawn as one convex face, or as convex pieces that share the plane's normal (one tone per plane).

Measured outside Krita (`krita-plugin/dev/preview.py --bench`; the numbers vary between runs):

| Action | Time per frame |
| --- | --- |
| Orbit the camera (draft) | 8–9 ms |
| Drag a light (draft) | about 13 ms |
| Sharp frame after you stop | 13–22 ms |
| Extra memory | about 13 MB |

## Your own model

**Look > Load OBJ…** accepts any Wavefront OBJ. Low-poly works best: up to about 5,000 faces. In Blender, add a
Decimate modifier and export with Forward -Z, Up Y. A model can bring its own guides in a `<name>.guides.json` file
next to the OBJ (see `krita-plugin/dev/blender_guides.py`).

## Files

| Path | What it is |
| --- | --- |
| `krita-plugin/shapes_study/render.py` | Scene, lights and the software renderer |
| `krita-plugin/shapes_study/ui.py` | Viewport, light ball and the Light / Pose / Look tabs (no Krita imports) |
| `krita-plugin/shapes_study/docker.py` | Krita docker, saved settings, "Send to layer" |
| `krita-plugin/shapes_study/mesh.py` | OBJ loader, bundled models, fallback head built in code |
| `krita-plugin/shapes_study/guides.py` | Proportion guides read from a model's `*.guides.json` |
| `krita-plugin/shapes_study/qt_compat.py` | PyQt5 / PyQt6 differences |
| `krita-plugin/shapes_study/models/` | The head, the skull, the head's guides and the credits |
| `krita-plugin/dev/preview.py` | Run the panel or a benchmark without Krita (needs PyQt5 or PyQt6) |
| `krita-plugin/dev/blender_planar.py` | Make a planes model from a `.glb` with headless Blender |
| `krita-plugin/dev/blender_guides.py` | Export guides drawn in Blender (boxes and circles) to `*.guides.json` |
| `krita-plugin/dev/decimate_glb.py` | Plain triangle decimation of a `.glb` (needs numpy and fast-simplification) |
| `krita-plugin/dev/build_zip.py` | Build the installable zip |

To rebuild the models and the guides (Blender installed, the `.glb` files downloaded from Sketchfab, commands run
from `krita-plugin/`):

```
blender --background --factory-startup --python dev/blender_planar.py -- planes_of_the_head_asaro.glb out 12 --pre 20000
blender --background --factory-startup --python dev/blender_planar.py -- skull_planes.glb out 8 --pre 5000 --turn 180
blender --background planes_head_planar.blend --python dev/blender_guides.py -- "Planar 12 deg (2,565 planes)" shapes_study/models/planes_head.guides.json
```

Copy `out/planar_12.obj` to `shapes_study/models/planes_head.obj` and `out/planar_8.obj` to
`shapes_study/models/skull_planes.obj`.

## Credits

- Head: "planes of the head Asaro" by IdonKorch
  ([Sketchfab](https://sketchfab.com/3d-models/planes-of-the-head-asaro-a8949dea30ad48f5936c6c5848674858)),
  licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), simplified from 1,023,640 triangles into
  2,565 planes.
- Skull: "Skull Planes" by dorodo
  ([Sketchfab](https://sketchfab.com/3d-models/skull-planes-2363b34481234eab996d6a5c3f7ee3fa)), licensed
  [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/), reduced from 206,346 triangles to 2,744 faces.
  The simplified version is shared with the author's permission.

## License

The code is licensed under the [GNU General Public License v3.0](LICENSE): you can use, study, share and modify it,
and any version you distribute must stay open under the same license.

The 3D models are not covered by that license; see the credits above and
[`krita-plugin/shapes_study/models/CREDITS.txt`](krita-plugin/shapes_study/models/CREDITS.txt).
