# STIFF video presentation

The editable cut is in [storyboard.json](storyboard.json). Each scene has a stable ID, a duration in seconds, its on-screen content and its caption. The order of the scenes is the playback order. For revisions by prompt, specify the scene ID or a moment in the video and describe the change.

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

The preview writes one PNG per scene to `tmp/film/`. The selected cut also goes to that temporary directory. The full render updates the silent MP4, the poster and the English WebVTT file in `static/videos/`. The player in `index.html` uses the poster together with the narrated version described below, so render both versions after a change.

## Version with narration

The silent film and the film with sound are separate files. The commands above write only the silent `stiff-presentation.mp4`, which is kept without a place on the page. The page shows the narrated version. It has its own text and timing in [narration.json](narration.json) and its own output, `stiff-presentation-narrated.mp4` with captions of the spoken sentences:

```powershell
twin/narration/.venv/Scripts/python tools/presentation/narrate.py
twin/.venv/Scripts/python -B tools/presentation/render.py --narrated
```

Values in `narration.json` replace those of the storyboard for the same scene. An item of `narration` is either a text that follows the previous one, or `[start, text]` with a start time in seconds of the scene. A scene lasts until shortly after its last word; `seconds` can make it longer. `reveal` lists the moments at which the pictures, bars or labels of a scene appear. A moment is a time in seconds or a spoken word, for example `["lateral", "torque"]`, so the pictures follow the voice after a new recording. `gap` and `switch` accept a word too.

`narrate.py` records only new or changed sentences, makes several attempts, checks each one with a speech recognizer and keeps the best. Add scene IDs to record a scene again, with another `--seed` for a different delivery and `--fast` to prefer shorter takes. The recordings are in `voice/`, and `voice/clips.json` lists their lengths and the time of every word, so the film can be rendered without the voice model. The renderer stops if a recording does not match its text. The unprocessed takes stay in `twin/narration/takes`; `--master` repeats their sound processing without recording. The film plays the voice 2.5% faster than recorded and adds a faint room tone.

The narrator is a computer voice, not a recording or a copy of a real person. [Breeze TTS 2](https://huggingface.co/BreezeBlue/Breeze-TTS-2) created it from the description in `voice/reference.json`; `voice/reference.flac` keeps the voice the same in every sentence. The license of the model allows research and non-commercial use and asks for an acknowledgement of Breeze TTS 2 where the film is published. The closing slide of the narrated film shows it (`credit` in `narration.json`). The model, its Python environment and the helper scripts are in `twin/narration`, outside Git.

## Sources and timing

- Each video reference is an array of file path relative to `static/videos/`, source start time in seconds and playback speed. A 10-second scene at 2× consumes 20 seconds of footage. Robot footage shows its speed in the corner of the picture, “1× speed (real time)” in the present cut. Check the source duration after changing a scene. The clips themselves are silent; the only sound is the narration.
- Image paths use `static/images/stiff/`. The presentation uses the original overview, logos and unaltered CAD renders from the Figure 1 project. References beginning with `@` use the files under `art/`, PNG unless the name has another extension.
- `render.py` contains the shot layouts, typography, framing, motion, curve plotting and bar scaling. The renderer uses 1920 × 1080 frames at 30 fps. The crossfades occupy the first eleven frames of incoming scenes and do not change the total duration.
- The force-deformation comparison reports the mean change relative to 0° across six angles. The model curves use the loading coefficients of the normal-force quadratic in the paper. The reported R² is for held-out intermediate angles.
- The force-time curves in `art/forces.json` were traced from the force graph in the paper because the recordings are not part of this repository. They follow the printed lines within about 0.06 N on average. The `grasp_20`, `grasp_30` and `grasp_40` photos come from the same graph.
- Pull-out data are grouped by angle. Both angle ranges share one bar scale per quantity. Teleoperation means cover the four objects common to all three finger designs. Deployment footage shows individual examples and is not used to estimate success rates.
- The `network` scene animates the learning diagram of the page (`tools/build_learning_diagram.py`). `reveal` lists the moments of the three training inputs, the latent variable, the observations and the decoder. `switch` is the second at which training turns into deployment and the z-style encoder fades out. The `act_*.png` files are CAD renders of the project; the robot arm is a simplified model. The top and wrist views are renders of the digital twin, the side view is a photo of the experiment.
- The success rates in `rates` come from the results table of the learning section (10 rollouts per object and finger, one training seed). The peak forces are the means of the rollouts in the box plot of the same section (5 to 10 rollouts per object and finger). The rigid overall values cover four objects. `reveal` gives the start of the two blocks. The `policy_*.jpg` photos are frames of the STIFF deployment clips.
