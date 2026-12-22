# STIFF video presentation

The editable cut is in [storyboard.json](storyboard.json). Each scene has a stable ID, a duration in seconds, its on-screen content and optional English caption text. The order of the scenes is the playback order. For revisions by prompt, specify the scene ID or a moment in the video and describe the change.

Example prompts

- “Shorten the assembly scene to ten seconds and keep the finished gripper in view.”
- “In the banana comparison, slow down both releases and hold the last frame for two seconds.”
- “Replace the closing message with a summary of the holding-force experiment.”

## Rendering

Run from the project root with Python 3.12. The default font folder is `C:/Windows/Fonts`. To use an alternative folder containing `segoeui.ttf`, `seguisb.ttf` and `segoeuib.ttf`, set `STIFF_FONTS`. The imageio-ffmpeg wheel supplies the encoder.

```powershell
py -m pip install -r tools/presentation/requirements.txt
py tools/presentation/render.py --preview
py tools/presentation/render.py --only model twin
py tools/presentation/render.py
```

The preview writes one PNG per scene to `tmp/film/`. The selected cut also goes to that temporary directory. The full render updates the MP4, poster and English WebVTT file in `static/videos/`. The player in `index.html` uses those files directly.

## Sources and timing

- Each video reference is an array of file path relative to `static/videos/`, source start time in seconds and playback speed. A 10-second scene at 2× consumes 20 seconds of footage. Check the source duration after changing a scene. No audio is mixed.
- Image paths use `static/images/stiff/`. The presentation uses the original overview, logos and unaltered CAD renders from the Figure 1 project. References beginning with `@` use the files under `art/`, PNG unless the name has another extension.
- `render.py` contains the shot layouts, typography, framing, motion, curve plotting and bar scaling. The renderer uses 1920 × 1080 frames at 30 fps. The crossfades occupy the first eleven frames of incoming scenes and do not change the total duration.
- The force-deformation comparison reports the mean change relative to 0° across six angles. The model curves use the loading coefficients of the normal-force quadratic in the paper. The reported R² is for held-out intermediate angles.
- The force-time curves in `art/forces.json` were traced from the force graph in the paper because the recordings are not part of this repository. They follow the printed lines within about 0.06 N on average. The `grasp_20`, `grasp_30` and `grasp_40` photos come from the same graph.
- Pull-out data are grouped by angle. Both angle ranges share one bar scale per quantity. Teleoperation means cover the four objects common to all three finger designs. Deployment footage shows individual examples and is not used to estimate success rates.
- The `network` scene animates the learning diagram of the page (`tools/build_learning_diagram.py`). `switch` is the second at which training turns into deployment and the force path fades out. The `act_*.png` files are CAD renders of the project; the robot arm is a simplified model. The predicted-force curve is schematic and shows no measured data.
- The success rates in `rates` come from the results table of the learning section (10 rollouts per object and finger, one training seed). The rigid average covers four objects. The `policy_*.jpg` photos are frames of the STIFF deployment clips.
