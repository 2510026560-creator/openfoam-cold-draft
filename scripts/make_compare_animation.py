"""単板と複層の時間変化を上下に並べた動画（mp4）と、時刻ごとの比較図を作る
使い方: python3 make_compare_animation.py <単板の作業フォルダ> <複層の作業フォルダ> <出力フォルダ>
（どちらも同じ時刻で書き出した結果を使う。例：30秒ごと）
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
    if m is None:
        return None
    n = int(m.group(2)); body = txt[m.end():]
    if m.group(1) == "scalar":
        return np.array(body.split()[:n], float)
    vals = re.findall(r"\(([^()]+)\)", body)[:n]
    return np.array([v.split() for v in vals], float)

single, double, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
cases = [("単板ガラス相当（窓6℃、暖房面45℃）", single), ("複層ガラス相当（窓14℃、暖房面32℃）", double)]
times = sorted([d for d in os.listdir(single) if re.fullmatch(r"[0-9.]+", d)], key=float)
times = [t for t in times if os.path.isdir(os.path.join(double, t))]
lastS = max(times, key=float)
C = read_field(os.path.join(single, lastS, "C")); x, y = C[:, 0], C[:, 1]; pts = np.c_[x, y]
xi, yi = np.meshgrid(np.linspace(0, 6, 301), np.linspace(0, 2.7, 136))
xq, yq = np.meshgrid(np.linspace(0.1, 5.9, 30), np.linspace(0.08, 2.62, 14))

def fields(case, t):
    T = read_field(os.path.join(case, t, "T")); U = read_field(os.path.join(case, t, "U"))
    if T is None: T = np.full(len(x), 292.15)
    if U is None: U = np.zeros((len(x), 3))
    return T - 273.15, U

def floor_T(T):
    m = (abs(y - 0.1) < 0.02) & (x > 0.3) & (x < 5.7)
    return T[m].mean()

def draw(ax, case, t, title):
    T, U = fields(case, t)
    Ti = griddata(pts, T, (xi, yi), method="linear")
    cs = ax.contourf(xi, yi, Ti, levels=np.arange(14, 22.01, 0.5), cmap="coolwarm", extend="both")
    uq = griddata(pts, U[:, 0], (xq, yq)); vq = griddata(pts, U[:, 1], (xq, yq))
    ax.quiver(xq, yq, uq, vq, scale=1.5, width=0.0025, color="k")
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6)
    ax.plot([6, 6], [0, 0.6], color="orangered", lw=6)
    ax.set_xlim(0, 6); ax.set_ylim(0, 2.7); ax.set_aspect("equal")
    ax.set_title(f"{title}　床上0.1mの平均 {floor_T(T):.1f}℃", fontsize=10)
    return cs

def tlabel(t):
    s = float(t); return f"{int(s // 60)}分{int(round(s % 60)):02d}秒"

# 1) 上下に並べた動画
tmp = tempfile.mkdtemp()
for i, t in enumerate(times):
    fig, axes = plt.subplots(2, 1, figsize=(7.6, 7.0), sharex=True)
    for ax, (name, case) in zip(axes, cases):
        cs = draw(ax, case, t, name); ax.set_ylabel("高さ [m]")
    axes[-1].set_xlabel("窓からの距離 [m]")
    fig.suptitle(f"経過 {tlabel(t)}（19℃の静かな部屋から開始）", fontsize=13)
    fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.7)
    fig.text(0.01, 0.01, "青い線：窓　赤い線：暖房面　矢印：空気の流れ", fontsize=8)
    fig.savefig(os.path.join(tmp, f"f{i:04d}.png"), dpi=110); plt.close(fig)
mp4 = os.path.join(out, "cold_draft_single_vs_double.mp4")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", os.environ.get("FPS", "3"), "-i", os.path.join(tmp, "f%04d.png"),
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", mp4], check=True)
print("wrote", mp4, len(times), "frames")

# 2) 時刻ごとの比較図（左：単板、右：複層）
want = [60, 300, 900]
pick = [min(times, key=lambda t: abs(float(t) - w)) for w in want]
fig, axes = plt.subplots(len(pick), 2, figsize=(11, 2.6 * len(pick) + 1.2), sharex=True, sharey=True)
for r, t in enumerate(pick):
    for c, (name, case) in enumerate(cases):
        cs = draw(axes[r, c], case, t, f"{name.split('（')[0]}　{tlabel(t)}")
for ax in axes[-1]: ax.set_xlabel("窓からの距離 [m]")
for ax in axes[:, 0]: ax.set_ylabel("高さ [m]")
fig.suptitle("単板と複層の比較：温度と流れの時間変化（19℃の静かな部屋から開始）")
fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.6)
png = os.path.join(out, "cold_draft_single_vs_double_snapshots.png")
fig.savefig(png, dpi=140); print("wrote", png)

# 3) 床上0.1mの平均温度の時間変化（数値）
with open(os.path.join(out, "floor_temperature_history.csv"), "w") as f:
    f.write("time_s,single_floor01_C,double_floor01_C\n")
    for t in times:
        f.write(f"{float(t):.0f},{floor_T(fields(single, t)[0]):.2f},{floor_T(fields(double, t)[0]):.2f}\n")
print(open(os.path.join(out, "floor_temperature_history.csv")).read())
