"""Cut frame-matched pairs (original | ours) out of two full recordings scanned by video60.py.

pair_frames.py ORIGINAL OURS OUT_DIR GAMEFRAME...
    ORIGINAL / OURS = recording name without -full60.mkv, next to its -scan.npz (e.g. rec/run174-stock rec/run196)
    writes OUT_DIR/original-FFFF.jpg and OUT_DIR/rtx-FFFF.jpg (1600x900) and OUT_DIR/preview.jpg (both side by side)
Needs ffmpeg on the PATH."""
import os, sys
import cv2
import numpy as np
from video60 import stream


def main(original, ours, out, frames):
    os.makedirs(out, exist_ok=True)
    for tag, base in (("original", original), ("rtx", ours)):
        z = np.load(base + "-scan.npz")
        for g in frames:
            k = abs(z["game"] - g).argmin()
            f = next(stream(base + "-full60.mkv", z["index"][k] / 60.0, 1))
            f = cv2.resize(f, (1600, 900), interpolation=cv2.INTER_AREA)
            cv2.imwrite(os.path.join(out, "%s-%04d.jpg" % (tag, g)), f, [cv2.IMWRITE_JPEG_QUALITY, 85])
    rows = []
    for g in frames:
        a, b = (cv2.resize(cv2.imread(os.path.join(out, "%s-%04d.jpg" % (t, g))), (480, 270)) for t in ("original", "rtx"))
        cv2.putText(a, str(g), (8, 26), 0, 0.8, (0, 255, 255), 2)
        rows.append(np.hstack([a, b]))
    cv2.imwrite(os.path.join(out, "preview.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])
    print("ok", len(frames))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4:]])
