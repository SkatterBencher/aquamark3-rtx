"""Compare a Remix recording with a stock recording, both scanned by video60.py (scan + flicker).

compare_runs.py report REMIX STOCK            REMIX/STOCK = recording name without -full60.mkv, e.g. rec/run173 rec/run174-stock
    frame rate per chapter, brightness and colour per chapter (sampled pictures), flicker groups that stock doesn't have
compare_runs.py sheet REMIX STOCK out.jpg GAMEFRAME...   stock left, Remix right (env CROP=x0,y0,x1,y1, CELL=900)"""
import os, sys
import cv2
import numpy as np
from video60 import stream

CHAPTERS = [(0, 780, "Dynamic Occlusion Culling"), (780, 1230, "High Particle Count"), (1230, 1890, "Masked Environment Mapping"),
            (1890, 2330, "Large Scale Vegetation"), (2330, 3060, "Large Scale Terrain"), (3060, 3720, "Vertex And Pixel Lighting"),
            (3720, 4200, "3D Volumetric Fog"), (4200, 4640, "Complex Multimaterial"), (4640, 5400, "Massive Overdraw")]
LUM = np.array([0.0722, 0.7152, 0.2126], np.float32)       # BGR


def picture(base, z, g):
    k = abs(z["game"] - g).argmin()
    return int(z["game"][k]), next(stream(base + "-full60.mkv", z["index"][k] / 60.0, 1))


def stats(im):
    im = cv2.resize(im[100:980], (960, 440), interpolation=cv2.INTER_AREA)
    lin = (im.astype(np.float32) / 255) ** 2.2
    s = lin.reshape(-1, 3).sum(0)
    return np.median(lin @ LUM), s / s.sum()


def fps(z):
    g, i = z["game"], z["index"]
    out = []
    for a, b, name in CHAPTERS:
        m = (g >= a) & (g < b)
        if m.sum() > 2:
            gg, ii = g[m], i[m]
            out.append((name, 60.0 * (gg[-1] - gg[0]) / max(ii[-1] - ii[0], 1)))
    # slowest stretches: 60-frame windows
    order = np.argsort(g); g, i = g[order], i[order]
    slow = []
    for s in range(0, len(g) - 60, 30):
        slow.append((60.0 * (g[s + 60] - g[s]) / max(i[s + 60] - i[s], 1), int(g[s]), int(g[s + 60])))
    return out, sorted(slow)[:8]


def flicker_groups(fr, fs, thr=40.0):
    """Blocks blinking > thr in Remix with no blink > thr/2 in stock within 3 game frames and 2 blocks."""
    gr, br = fr["game"], fr["blink"].astype(np.float32)
    gs, bs = fs["game"], fs["blink"].astype(np.float32)
    for b in (br, bs):                                     # hide the overlay (frame counter, logo) like before
        b[:, :4, :] = 0
    hits = []
    for k in np.where(br.max((1, 2)) > thr)[0]:
        g = gr[k]
        near = np.where(abs(gs - g) <= 3)[0]
        ref = bs[near].max(0) if len(near) else np.zeros_like(br[k])
        ref = cv2.dilate(ref, np.ones((5, 5), np.uint8))
        m = (br[k] > thr) & (ref < thr / 2)
        if m.any():
            ys, xs = np.where(m)
            hits.append((int(g), float(br[k][m].max()), int(m.sum()), int(xs.mean()), int(ys.mean())))
    groups = []                                            # merge hits within 6 game frames
    for h in sorted(hits):
        if groups and h[0] - groups[-1][-1][0] <= 6:
            groups[-1].append(h)
        else:
            groups.append([h])
    rows = []
    for grp in groups:
        best = max(grp, key=lambda h: h[1] * h[2])
        rows.append((sum(h[1] * h[2] for h in grp), grp[0][0], grp[-1][0], best[0], best[1], best[2], best[3], best[4]))
    return sorted(rows, reverse=True), len(gr), len(gs)


def report(rb, sb):
    zr, zs = np.load(rb + "-scan.npz"), np.load(sb + "-scan.npz")
    print("game frames: remix %d-%d (%d pictures), stock %d-%d (%d)" % (zr["game"].min(), zr["game"].max(), len(zr["game"]), zs["game"].min(), zs["game"].max(), len(zs["game"])))
    for name, z in (("remix", zr), ("stock", zs)):
        ch, slow = fps(z)
        print("%s fps per chapter: %s" % (name, ", ".join("%s %.1f" % (n.split()[0] + n.split()[-1][0], f) for n, f in ch)))
        print("%s slowest 60-frame stretches: %s" % (name, ", ".join("%d-%d %.1f" % (a, b, f) for f, a, b in slow)))
    print("chapter  | median lin x100 stock / remix (EV) | RGB share stock / remix")
    for a, b, name in CHAPTERS:
        S, R = [], []
        for g in np.linspace(a + 20, min(b, 5150) - 20, 6).astype(int):
            S.append(stats(picture(sb, zs, g)[1])); R.append(stats(picture(rb, zr, g)[1]))
        ls, lr = np.median([s[0] for s in S]), np.median([r[0] for r in R])
        cs, cr = np.mean([s[1] for s in S], 0), np.mean([r[1] for r in R], 0)
        print("%-28s %6.2f / %6.2f (%+.1f) | %.2f/%.2f/%.2f / %.2f/%.2f/%.2f" % (name, 100 * ls, 100 * lr, np.log2((lr + 1e-5) / (ls + 1e-5)),
              cs[2], cs[1], cs[0], cr[2], cr[1], cr[0]))
    if os.path.exists(rb + "-flicker.npz") and os.path.exists(sb + "-flicker.npz"):
        rows, nr, ns = flicker_groups(np.load(rb + "-flicker.npz"), np.load(sb + "-flicker.npz"))
        print("flicker: %d groups not in stock (remix %d frames, stock %d)" % (len(rows), nr, ns))
        for r in rows[:40]:
            print("  %4d-%4d worst %4d: %3.0f levels, %3d blocks, at block (%d,%d) score %.0f" % (r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[0]))


def sheet(rb, sb, out, want):
    zr, zs = np.load(rb + "-scan.npz"), np.load(sb + "-scan.npz")
    cell = int(os.environ.get("CELL", "900")); cr = [int(v) for v in os.environ.get("CROP", "0,0,1920,1080").split(",")]
    rows = []
    for w in want:
        pair = []
        for base, z, tag in ((sb, zs, "stock"), (rb, zr, "remix")):
            g, f = picture(base, z, w)
            f = f[cr[1]:cr[3], cr[0]:cr[2]]
            f = cv2.resize(f, (cell, round(cell * f.shape[0] / f.shape[1])), interpolation=cv2.INTER_AREA)
            cv2.putText(f, "%s %d" % (tag, g), (cell // 3, 26), 0, 0.8, (0, 255, 255), 2); pair.append(f)
        rows.append(np.hstack(pair))
    cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    if sys.argv[1] == "report":
        report(sys.argv[2], sys.argv[3])
    else:
        sheet(sys.argv[2], sys.argv[3], sys.argv[4], list(map(int, sys.argv[5:])))
