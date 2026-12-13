"""Grab frames from a capture card (any video capture device) via Media Foundation.

Usage: python grab_frame.py [out.jpg] [index] [count] [interval_s]

index: the capture device number (default 0). Webcams count too, so grab one probe frame first and check that it is
the game. Device numbers can change when the card is re-plugged. With count > 1 the device stays open (opening it can
take ~25 s) and frames are written as out-01.jpg, out-02.jpg, ... every interval_s seconds.
JPEG quality: env GRAB_JPEG_QUALITY (default 90).
"""
import os
import sys
import time

import cv2

out = sys.argv[1] if len(sys.argv) > 1 else "frame.jpg"
idx = int(sys.argv[2]) if len(sys.argv) > 2 else 0
count = int(sys.argv[3]) if len(sys.argv) > 3 else 1
interval = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0

cap = cv2.VideoCapture(idx, cv2.CAP_MSMF)
if not cap.isOpened():
    print(f"index {idx}: not opened")
    sys.exit(1)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)


def grab(settle_s):
    frame = None
    t0 = time.time()
    while time.time() - t0 < settle_s + 4:
        ok, f = cap.read()
        if ok and f is not None:
            frame = f
            if time.time() - t0 > settle_s:
                break
    return frame


stem, ext = os.path.splitext(out)
for i in range(count):
    frame = grab(1.0 if i == 0 else 0.0)
    if frame is None:
        print(f"index {idx}: opened but no frame")
        break
    path = out if count == 1 else f"{stem}-{i + 1:02d}{ext}"
    h, w = frame.shape[:2]
    cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, int(os.environ.get("GRAB_JPEG_QUALITY", "90"))])
    print(f"{time.strftime('%H:%M:%S')} saved {path} {w}x{h} mean={float(frame.mean()):.1f}", flush=True)
    if i + 1 < count:
        time.sleep(interval)
cap.release()
