# Tools for capturing and comparing runs

How we made the work measurable: record the original renderer and ours, match them frame by frame using AquaMark3's
on-screen frame counter, and let the computer find what changed. Python 3 with `opencv-python` and `numpy`; `ffmpeg` on
the PATH for the video tools.

## capture/

- `grab_frame.py [out.jpg] [index] [count] [interval_s]`: grab single frames from a capture card (we used an AVerMedia
  Live Gamer MINI on a second PC, fed by the test PC's HDMI output). Good for quick looks during a run.
- `obs_rec.py start | stop | status`: start and stop an OBS recording over obs-websocket (needs `websockets`). We
  recorded complete runs at 1080p60 this way, of the original renderer and of ours.

Record the original with a 60 fps cap (for example NVIDIA Control Panel, Vertical sync on for `aquamark.exe`): uncapped
it runs at hundreds of frames per second and a 60 fps recording misses most game frames.

## compare/

- `read_counter.py`: reads the frame counter at the top right of a 1920x1080 picture by template matching
  (`digits.npy` are the trained digits). The counter only goes up, so a whole recording is read as one consistent sequence.
- `video60.py scan VIDEO OUT.npz`: game frame number, per-block changes and mean colour for every distinct picture of a
  full recording. `video60.py flicker VIDEO OUT.npz flicker.npz`: second pass that removes camera motion (optical flow)
  and keeps changes that reverse in the next frame, i.e. single-frame errors.
- `compare_runs.py report OURS ORIGINAL`: frame rate, brightness and colour per benchmark chapter, and flicker that the
  original doesn't have. `compare_runs.py sheet OURS ORIGINAL out.jpg FRAME...`: side-by-side sheet at given game frames.
- `pair_frames.py ORIGINAL OURS OUT_DIR FRAME...`: frame-matched picture pairs (the before/after pictures on the project page).

Recordings are named `NAME-full60.mkv`, their scans `NAME-scan.npz` next to them.
