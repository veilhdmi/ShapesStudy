# ShapesStudy

Free drawing-reference tools: a lit 3D planes-of-the-head model (and a skull) that you can pose and light next to
your canvas, with optional proportion guides.

| Part | What it is |
| --- | --- |
| [`krita-plugin/`](krita-plugin/README.md) | **A Krita docker.** Pure Python, no browser, no OpenGL, about 17 MB of RAM. Its model is included, so the zip is all you need. |
| `index.html` + `launch.ps1` | A desktop viewer (Three.js in an always-on-top Edge window) that floats over any painting app, with photo matching. Windows only. |

## Desktop viewer

A single-file 3D viewer built as a drawing reference tool. It uses Three.js from a CDN, so there is nothing to
install, but you need an internet connection to load the library.

The 3D model is not in this repository. Download "planes of the head Asaro" by IdonKorch from
[Sketchfab](https://sketchfab.com/3d-models/planes-of-the-head-asaro-a8949dea30ad48f5936c6c5848674858)
(CC BY 4.0) in glTF binary format and save it next to `index.html` as `planes_of_the_head_asaro.glb`.

### Run

Double-click `start.bat` (or the "ShapesStudy" desktop shortcut). `launch.ps1` opens the viewer in its own
Microsoft Edge app window, using a dedicated profile with file access enabled, and pins it **always on top**. This lets you
keep it floating over Clip Studio Paint. Close the window to unpin it. No server or install is needed.

### Features

- Three tabs: 💡 Lights, 🗿 Pose & camera, 🎨 Look.
- **Light ball:** a shaded sphere preview of all the lights. Drag on it to aim the selected light relative to your current
  view. Dashed dots are lights behind the head. Shift + drag on the head does the same thing.
- Up to 6 lights with brightness, color swatches and per-light shadows. The sun/spot type, distance and cone settings are under "More light options".
- Lighting styles: Rembrandt, Loop, Split, Butterfly, Top, Under, Double rim, Three-point, Warm/cool.
- Head pose sliders (turn / look up-down / tilt), a random pose button, camera angle presets and a perspective (lens) slider.
- "See it as" modes: color, grayscale, or tones (2 = notan, up to 8), with contrast.
- **📸 Reference photo:** open, paste (Ctrl+V) or drop a photo to see it as a ghost overlay or a corner thumbnail.
  **Match pose + light** copies the head pose and the main light direction onto the 3D head.

### How the photo match works

Everything runs locally in the browser with MediaPipe Tasks Vision. The models (about 19 MB) are downloaded the first time you use the match and cached afterwards. Photos never leave the PC.

1. **Find the head.** The Face Landmarker gives 478 3D face landmarks. If the face is too small to detect, as in a full-body shot, the Pose Landmarker finds the head first and the face is detected again on an upscaled crop.
2. **Pose.** A face frame is built from the landmarks (cheek to cheek and chin to forehead), then corrected by a one-time calibration: the face AI is run on the 3D head itself, which removes the sculpture's own built-in tilt.
3. **Main light.** Surface normals come from the face-mesh triangles. Brightness is sampled on the skin landmarks (eyes, brows and lips are excluded) and the model `brightness = ambient + k·max(0, n·L)` is fitted by searching about 1500 directions and solving `ambient` and `k` exactly for each, followed by a local refinement and one outlier-trimming pass. A plain linear fit was biased toward side light, because only the front of the face is visible and shadowed skin stays flat at the ambient level.
4. **Ghost alignment.** The 3D head is rendered off-screen and analysed the same way, and the photo is scaled and moved to fit those landmarks.

Self-test: open `index.html?selftest`. It renders the head at known poses and lights and logs `SELFTEST` lines with the errors. Last run: pose error about 2–7° per axis with the signs correct, and main-light error averaging about 9°. The plaster head is only recognised near-frontal, so large rotations cannot be self-tested; that is a limitation of testing on the sculpture, not of matching photos.
- PNG export with the light markers hidden. Settings are saved in the browser between sessions.

### Keys

| Key | Action |
| --- | --- |
| Drag / right-drag / wheel | Orbit / pan / zoom |
| Shift + drag | Move the selected light |
| H | Hide the UI for a clean reference view |
| P | Save a PNG |
| R | Random head pose |

### Notes

- The model is about 1M triangles. Each light that casts shadows renders it again, so turn shadows off on fill lights if the frame rate drops.

## License

The code is licensed under the [GNU General Public License v3.0](LICENSE): you can use, study, share and modify
it, and any version you distribute must stay open under the same license.

The 3D models are not covered by that license. The bundled head is "planes of the head Asaro" by IdonKorch,
licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The skull is "Skull Planes" by dorodo, licensed
[CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/): its simplified version is only built locally and is
not part of this repository. See
[`krita-plugin/shapes_study/models/CREDITS.txt`](krita-plugin/shapes_study/models/CREDITS.txt).
