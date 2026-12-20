"""2次元の計算結果を時間ごとに読み、温度と流れの動画（mp4）と、時刻ごとの図を作る
使い方: python3 make_animation.py <作業フォルダ> <出力フォルダ> [ラベル]
（controlDict の writeInterval を細かく（例：10秒）して計算した結果を使う）
"""
import sys, os, re, subprocess, tempfile
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from scipy.interpolate import griddata

for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"

def read_field(path):
    txt = open(path).read()
    m = re.search(r"internalField\s+nonuniform\s+List<(\w+)>\s*\n?(\d+)\s*\(", txt)
    if m is None:   # uniform（t=0）
        v = re.search(r"internalField\s+uniform\s+(\(?[^;]+\)?);", txt).group(1)
        return v
    n = int(m.group(2)); body = txt[m.end():]
    if m.group(1) == "scalar":
        return np.array(body.split()[:n], float)
    vals = re.findall(r"\(([^()]+)\)", body)[:n]
    return np.array([v.split() for v in vals], float)

case, out = sys.argv[1], sys.argv[2]
label = sys.argv[3] if len(sys.argv) > 3 else "単板ガラス相当（窓6℃、暖房面45℃）"
os.makedirs(out, exist_ok=True)
times = sorted([d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d)], key=float)
last = times[-1]
C = read_field(os.path.join(case, last, "C")); x, y = C[:, 0], C[:, 1]
xi, yi = np.meshgrid(np.linspace(0, 6, 301), np.linspace(0, 2.7, 136))
xq, yq = np.meshgrid(np.linspace(0.1, 5.9, 30), np.linspace(0.08, 2.62, 14))
pts = np.c_[x, y]

def fields(t):
    T = read_field(os.path.join(case, t, "T")); U = read_field(os.path.join(case, t, "U"))
    if isinstance(T, str): T = np.full(len(x), float(T))
    if isinstance(U, str): U = np.zeros((len(x), 3))
    return T - 273.15, U

def draw(ax, t, T, U, cbar=False):
    Ti = griddata(pts, T, (xi, yi), method="linear")
    cs = ax.contourf(xi, yi, Ti, levels=np.arange(14, 22.01, 0.5), cmap="coolwarm", extend="both")
    uq = griddata(pts, U[:, 0], (xq, yq)); vq = griddata(pts, U[:, 1], (xq, yq))
    ax.quiver(xq, yq, uq, vq, scale=1.5, width=0.0025, color="k")
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6)
    ax.plot([6, 6], [0, 0.6], color="orangered", lw=6)
    ax.set_xlim(0, 6); ax.set_ylim(0, 2.7); ax.set_aspect("equal")
    s = float(t); ax.set_title(f"{int(s // 60)}分{int(round(s % 60)):02d}秒")
    return cs

# 1) 動画
tmp = tempfile.mkdtemp()
for i, t in enumerate(times):
    T, U = fields(t)
    fig, ax = plt.subplots(figsize=(8, 4.4))
    cs = draw(ax, t, T, U)
    ax.set_xlabel("窓からの距離 [m]"); ax.set_ylabel("高さ [m]")
    ax.set_title(f"{label}　経過 {ax.get_title()}", fontsize=11)
    fig.colorbar(cs, ax=ax, label="空気温度 [℃]", shrink=0.8)
    fig.text(0.01, 0.01, "青い線：窓　赤い線：暖房面　矢印：空気の流れ", fontsize=8)
    fig.savefig(os.path.join(tmp, f"f{i:04d}.png"), dpi=110); plt.close(fig)
mp4 = os.path.join(out, "cold_draft_time_evolution.mp4")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", os.environ.get("FPS", "8"), "-i", os.path.join(tmp, "f%04d.png"),
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
print("wrote", mp4, len(times), "frames")

# 2) 時刻ごとの図
want = [30, 60, 120, 300, 600, 900]
pick = [min(times, key=lambda t: abs(float(t) - w)) for w in want]
fig, axes = plt.subplots(3, 2, figsize=(10, 8.2), sharex=True, sharey=True)
for ax, t in zip(axes.flat, pick):
    T, U = fields(t); cs = draw(ax, t, T, U)
for ax in axes[-1]: ax.set_xlabel("窓からの距離 [m]")
for ax in axes[:, 0]: ax.set_ylabel("高さ [m]")
fig.suptitle(f"{label}：温度と流れの時間変化（19℃の静かな部屋から開始）")
fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.6)
png = os.path.join(out, "cold_draft_time_snapshots.png")
fig.savefig(png, dpi=140); print("wrote", png)
