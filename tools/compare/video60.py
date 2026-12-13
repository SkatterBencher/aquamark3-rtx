"""Frame-by-frame scan of a full 1080p60 recording.

video60.py scan VIDEO OUT.npz      game frame, blink map, step map and mean colour per distinct game picture
video60.py flicker VIDEO OUT.npz flicker.npz   second pass: one picture per game frame, motion-compensated blink map (optical flow), so moving objects don't count
video60.py frames VIDEO OUT.npz out.jpg GAMEFRAME...   pictures at given game frames (env CROP=x0,y0,x1,y1 CELL=640 COLS=3)

Blink  = change that reverses in the next picture: max(0, min(|b-a|, |b-c|) - |c-a|) for three consecutive pictures a, b, c (per 32 px block).
Step   = plain difference |b-a| between consecutive pictures (per 32 px block).
Repeated pictures (game below 60 fps) are skipped, so a, b, c are always different game pictures."""
import os, subprocess, sys
import cv2
import numpy as np
from read_counter import HERE, LAST, number_scores, table

W, H, B = 1920, 1080, 32
GW, GH = W // 2, H // 2                           # work at half size, 16 px blocks = 32 px in the picture

def stream(path, start=0.0, count=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.4f" % max(start - 0.4 / 60, 0), "-i", path] + (["-frames:v", str(count)] if count else []) + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=W * H * 3)
    while True:
        d = p.stdout.read(W * H * 3)
        if len(d) < W * H * 3:
            break
        yield np.frombuffer(d, np.uint8).reshape(H, W, 3)
    p.kill()

def blocks(x):                                    # GH x GW float -> mean per 16 px block
    h, w = GH // 16, GW // 16
    return x[:h * 16, :w * 16].reshape(h, 16, w, 16).mean((1, 3))

def counter(S):
    good = np.where(S.max(1) > 2.2)[0]
    g = max(np.split(good, np.where(np.diff(good) > 180)[0] + 1), key=len); a, b = g[0], g[-1] + 1
    V = S[a:b].astype(np.float32); J = 12; best = V[0].copy(); back = np.empty((len(V) - 1, LAST), np.uint8)
    for t in range(1, len(V)):
        win = np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full(J, -1e9, np.float32), best]), J + 1)
        j = win.argmax(1); back[t - 1] = j; best = win[np.arange(LAST), j] + V[t]
    n = int(best.argmax()); seq = [n]
    for j in back[::-1]:
        n = n - J + int(j[n]); seq.append(n)
    return a, np.array(seq[::-1])

def scan(video, out):
    tpl = np.load(os.path.join(HERE, "digits.npy")); d = table()
    S, idx, blink, sign, diff, mean = [], [], [], [], [], []
    hist = []                                     # last distinct pictures: (video index, float32 colour at half size)
    for i, f in enumerate(stream(video)):
        g = cv2.cvtColor(f[60:96, :], cv2.COLOR_BGR2GRAY); full = np.zeros((96, W), np.uint8); full[60:96] = g
        S.append(number_scores(full, tpl, d).astype(np.float16))
        s = cv2.resize(f, (GW, GH), interpolation=cv2.INTER_AREA)
        if hist and cv2.absdiff(s, hist[-1][1])[60:500, :760].mean() < 0.12:
            continue                              # same game picture again
        hist.append((i, s)); hist = hist[-3:]
        if len(hist) < 3:
            continue
        a, b, c = (h[1].astype(np.int16) for h in hist)
        ab, cb, ca = np.abs(b - a).max(-1), np.abs(b - c).max(-1), np.abs(c - a).max(-1)
        bl = np.maximum(0, np.minimum(ab, cb) - ca).astype(np.float32)
        idx.append(hist[1][0]); blink.append(blocks(bl).astype(np.float16)); sign.append(blocks((2 * b - a - c).mean(-1).astype(np.float32)).astype(np.float16))
        diff.append(blocks(ab.astype(np.float32)).astype(np.float16)); mean.append(b.mean((0, 1)))
        if i % 1000 == 0:
            print(i, len(idx), flush=True)
    a, seq = counter(np.array(S)); idx = np.array(idx)
    ok = (idx >= a) & (idx < a + len(seq))
    np.savez_compressed(out, index=idx[ok], game=seq[idx[ok] - a], blink=np.array(blink)[ok], sign=np.array(sign)[ok], diff=np.array(diff)[ok], mean=np.array(mean)[ok])
    print("pictures %d, distinct in the bench %d, game frames %d-%d" % (len(S), ok.sum(), seq[0], seq[-1]))

def flicker(video, npz, out):
    z = np.load(npz); game, index = z["game"], z["index"]
    last = {int(g): int(i) for g, i in zip(game, index)}          # last video picture of every game frame (best quality)
    want = {i: g for g, i in last.items()}; stop = max(want)
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d:flags=area" % (GW, GH), "-frames:v", str(stop + 1), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=GW * GH * 3)
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    gx, gy = np.meshgrid(np.arange(GW, dtype=np.float32), np.arange(GH, dtype=np.float32))
    def warp(src, flow):                                          # src resampled to the target picture
        f = cv2.resize(flow, (GW, GH)) * 2
        return cv2.remap(src, gx + f[..., 0], gy + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    hist, G, BL, SG = [], [], [], []; i = -1
    while True:
        d = p.stdout.read(GW * GH * 3); i += 1
        if len(d) < GW * GH * 3:
            break
        if i not in want:
            continue
        f = np.frombuffer(d, np.uint8).reshape(GH, GW, 3); s = cv2.cvtColor(cv2.resize(f, (GW // 2, GH // 2), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        hist.append((want[i], f, s)); hist = hist[-3:]
        if len(hist) < 3:
            continue
        (_, a, sa), (g, b, sb), (_, c, sc) = hist
        aw, cw = warp(a, dis.calc(sb, sa, None)), warp(c, dis.calc(sb, sc, None))
        # a small blur forgives flow errors of a pixel or two
        A, Bb, Cc = (cv2.GaussianBlur(x, (0, 0), 1.5).astype(np.int16) for x in (aw, b, cw))
        r = np.maximum(0, np.minimum(np.abs(Bb - A).max(-1), np.abs(Bb - Cc).max(-1)) - np.abs(A - Cc).max(-1)).astype(np.float32)
        G.append(g); BL.append(blocks(r).astype(np.float16)); SG.append(blocks((2 * Bb - A - Cc).mean(-1).astype(np.float32)).astype(np.float16))
        if len(G) % 1000 == 0:
            print(len(G), flush=True)
    np.savez_compressed(out, game=np.array(G), blink=np.array(BL), sign=np.array(SG)); print("done", len(G))

def frames(video, npz, out, want):
    z = np.load(npz); cr = [int(v) for v in os.environ.get("CROP", "0,0,1920,1080").split(",")]; cell = int(os.environ.get("CELL", "640")); cols = int(os.environ.get("COLS", "3")); c = []
    for w in want:
        k = abs(z["game"] - w).argmin(); f = next(stream(video, z["index"][k] / 60.0, 1))[cr[1]:cr[3], cr[0]:cr[2]]
        f = cv2.resize(f, (cell, round(cell * f.shape[0] / f.shape[1])), interpolation=cv2.INTER_AREA)
        cv2.putText(f, "%d" % z["game"][k], (cell // 3, 22), 0, 0.7, (0, 255, 255), 2); c.append(f)
    while len(c) % cols:
        c.append(np.zeros_like(c[0]))
    cv2.imwrite(out, np.vstack([np.hstack(c[i:i + cols]) for i in range(0, len(c), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 88])

if __name__ == "__main__":
    if sys.argv[1] == "scan":
        scan(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "flicker":
        flicker(*sys.argv[2:5])
    else:
        frames(sys.argv[2], sys.argv[3], sys.argv[4], list(map(int, sys.argv[5:])))
