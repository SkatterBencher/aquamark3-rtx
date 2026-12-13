"""Read AquaMark3's on-screen frame counter (1920x1080 captures) by template matching.

train:  read_counter.py train STOCK_DIR            (fNNNN.jpg with known numbers) -> digits.npy + accuracy check
read:   read_counter.py read "pics/captures/runN-*.jpg" out.csv
The counter only goes up, so a Viterbi pass over the captures picks the best non-decreasing sequence."""
import csv, glob, os, sys
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
X0 = [1580 + 268 - 24.2 * k for k in range(4)]   # ones, tens, hundreds, thousands
Y0, H, W = 65, 24, 23
LAST = 5400

def cells(gray):
    out = []
    for x in X0:
        c = gray[Y0:Y0 + H, int(round(x)) - 1:int(round(x)) - 1 + W].astype(np.float32)
        c = c - cv2.GaussianBlur(c, (0, 0), 6)
        out.append((c - c.mean()) / (c.std() + 3.0))
    return np.array(out)

def scores(gray, tpl):                           # 4 x 11 (digits 0-9, blank)
    return np.einsum("chw,dhw->cd", cells(gray), tpl) / (H * W)

def table():
    n = np.arange(LAST)
    d = np.stack([(n // 10 ** k) % 10 for k in range(4)])
    for k in range(1, 4):
        d[k][n < 10 ** k] = 10
    return d

def number_scores(gray, tpl, d):
    s = scores(gray, tpl)
    return sum(s[k][d[k]] for k in range(4))

def train(folder):
    acc = np.zeros((11, H, W), np.float32); cnt = np.zeros(11)
    fs = sorted(glob.glob(os.path.join(folder, "f*.jpg")))
    d = table()
    for f in fs[::2]:
        n = int(os.path.basename(f)[1:5]); c = cells(cv2.imread(f, 0))
        for k in range(4):
            acc[d[k][n]] += c[k]; cnt[d[k][n]] += 1
    tpl = acc / np.maximum(cnt, 1)[:, None, None]
    tpl[10] = 0
    for i in range(10):
        tpl[i] = (tpl[i] - tpl[i].mean()) / tpl[i].std()
    np.save(os.path.join(HERE, "digits.npy"), tpl)
    err = []
    for f in fs[1::2]:                           # held-out half, each frame on its own
        n = int(os.path.basename(f)[1:5]); err.append(int(number_scores(cv2.imread(f, 0), tpl, d).argmax()) - n)
    err = np.array(err)
    print("held-out %d frames: exact %.1f%%, within 2: %.1f%%" % (len(err), 100 * (err == 0).mean(), 100 * (abs(err) <= 2).mean()))

def read(pattern, out):
    tpl = np.load(os.path.join(HERE, "digits.npy")); d = table()
    fs, S = [], []
    for f in sorted(glob.glob(pattern)):
        g = cv2.imread(f, 0)
        if g is None:
            continue
        s = number_scores(g, tpl, d)
        fs.append(f); S.append(s)
    S = np.array(S)
    good = np.where(S.max(1) > 2.2)[0]           # overlay visible
    # longest stretch of captures with the overlay (gaps up to 45 captures, e.g. white-outs)
    groups = np.split(good, np.where(np.diff(good) > 45)[0] + 1)
    g = max(groups, key=len); a, b = g[0], g[-1] + 1
    V = S[a:b]; J = 40                           # at most J game frames per capture
    best = V[0].copy(); back = []
    for t in range(1, len(V)):
        pad = np.concatenate([np.full(J, -1e9), best])
        win = np.lib.stride_tricks.sliding_window_view(pad, J + 1)
        j = win.argmax(1); back.append(j)
        best = win[np.arange(LAST), j] + V[t]
    n = int(best.argmax()); seq = [n]
    for j in reversed(back):
        n = n - J + int(j[n]); seq.append(n)
    seq = seq[::-1]
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["file", "frame", "score"])
        for f, n, v in zip(fs[a:b], seq, V):
            w.writerow([f.replace("\\", "/"), n, "%.2f" % v[n]])
    solo = V.argmax(1)
    print("%s..%s: %d captures, frames %d-%d, single-frame read agrees %.1f%%" % (
        os.path.basename(fs[a]), os.path.basename(fs[b - 1]), len(seq), seq[0], seq[-1], 100 * (solo == np.array(seq)).mean()))

if __name__ == "__main__":
    {"train": train, "read": read}[sys.argv[1]](*sys.argv[2:])
