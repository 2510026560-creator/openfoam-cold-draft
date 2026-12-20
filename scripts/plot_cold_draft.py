"""OpenFOAMの結果（時間平均）を読み込んで、図と数値を出すスクリプト
使い方: python3 plot_cold_draft.py <単板の作業フォルダ> <複層の作業フォルダ> <出力フォルダ>
"""
import re, sys, os, glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from scipy.interpolate import griddata

for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f)
        plt.rcParams["font.family"] = "IPAGothic"

def latest(case):
    ts = [d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d) and d != "0"]
    return os.path.join(case, max(ts, key=float))

def read_field(path):
    txt = open(path).read()
    m = re.search(r"internalField\s+nonuniform\s+List<(\w+)>\s*\n?(\d+)\s*\(", txt)
    n = int(m.group(2)); body = txt[m.end():]
    if m.group(1) == "scalar":
        return np.array(body.split()[:n], float)
    if m.group(1) == "vector":
        vals = re.findall(r"\(([^()]+)\)", body)[:n]
        return np.array([v.split() for v in vals], float)
    if m.group(1) == "symmTensor":
        vals = re.findall(r"\(([^()]+)\)", body)[:n]
        return np.array([v.split() for v in vals], float)

def load(case):
    d = latest(case)
    C = read_field(os.path.join(d, "C"))
    T = read_field(os.path.join(d, "TMean")) - 273.15
    U = read_field(os.path.join(d, "UMean"))
    R = read_field(os.path.join(d, "UPrime2Mean"))   # xx xy xz yy yz zz
    k = read_field(os.path.join(d, "kMean"))
    return dict(x=C[:, 0], y=C[:, 1], T=T, ux=U[:, 0], uy=U[:, 1], R=R, k=k)

def line(r, yq, xs):
    pts = np.c_[r["x"], r["y"]]
    T = griddata(pts, r["T"], np.c_[xs, np.full_like(xs, yq)], method="linear")
    ux = griddata(pts, r["ux"], np.c_[xs, np.full_like(xs, yq)], method="linear")
    uy = griddata(pts, r["uy"], np.c_[xs, np.full_like(xs, yq)], method="linear")
    k = griddata(pts, r["k"] + 0.5 * (r["R"][:, 0] + r["R"][:, 3]), np.c_[xs, np.full_like(xs, yq)], method="linear")
    return T, np.hypot(ux, uy), k

def vmax_near_floor(r, xs, ymax=0.3):
    """各xで、床から0.3mまでの風速の最大値（実験式のu_maxと比べる用）"""
    V = np.hypot(r["ux"], r["uy"]); out = []
    for x in xs:
        m = (abs(r["x"] - x) < 0.04) & (r["y"] < ymax)
        out.append(V[m].max() if m.any() else np.nan)
    return np.array(out)

def draft_rate(ta, v, tu=40.0):
    """ISO 7730 の不快感率 DR[%]（tu: 乱れの強さ%）"""
    v = np.maximum(v, 0.05)
    return np.clip((34 - ta) * (v - 0.05) ** 0.62 * (0.37 * v * tu + 3.14), 0, 100)

single, double, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
cases = {"単板ガラス相当（窓6℃）": load(single), "複層ガラス相当（窓14℃）": load(double)}
win = {"単板ガラス相当（窓6℃）": 6.0, "複層ガラス相当（窓14℃）": 14.0}

# 1) 断面図（窓から3mまで）
fig, axes = plt.subplots(2, 1, figsize=(6.2, 7.4), sharex=True)
xi, yi = np.meshgrid(np.linspace(0, 3, 301), np.linspace(0, 2.7, 271))
for ax, (name, r) in zip(axes, cases.items()):
    pts = np.c_[r["x"], r["y"]]
    Ti = griddata(pts, r["T"], (xi, yi), method="linear")
    cs = ax.contourf(xi, yi, Ti, levels=np.arange(14, 22.01, 0.5), cmap="coolwarm", extend="both")
    xq, yq = np.meshgrid(np.linspace(0.05, 2.95, 30), np.linspace(0.05, 2.65, 18))
    uq = griddata(pts, r["ux"], (xq, yq)); vq = griddata(pts, r["uy"], (xq, yq))
    ax.quiver(xq, yq, uq, vq, scale=1.2, width=0.003, color="k")
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6)
    ax.set_title(name); ax.set_ylabel("高さ [m]"); ax.set_aspect("equal")
    fig.colorbar(cs, ax=ax, label="空気温度 [℃]", shrink=0.9)
axes[-1].set_xlabel("窓からの距離 [m]（青い太線が窓）")
fig.tight_layout(); fig.savefig(os.path.join(out, "section_T_U.png"), dpi=150)

# 2) 床上0.1m（くるぶし）の風速と温度
xs = np.linspace(0.05, 5.5, 200)
fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 6.5), sharex=True)
summary = []
for name, r in cases.items():
    T01, V01, k01 = line(r, 0.1, xs)
    T11, _, _ = line(r, 1.1, xs)
    VM = vmax_near_floor(r, xs)
    a1.plot(xs, VM, lw=2, label=f"{name} 計算（床付近の最大）")
    a1.plot(xs, V01, lw=1, ls=":", color=a1.lines[-1].get_color(), label=f"{name} 計算（床上0.1m）")
    a2.plot(xs, T01, lw=2, label=f"{name} 床上0.1m")
    # 部屋の基準温度：窓から2〜4m、高さ1.1mの平均
    tr = float(np.nanmean(T11[(xs > 2) & (xs < 4)]))
    dT = tr - win[name]; Hw = 1.8
    um = np.where(xs < 0.4, 0.055, np.where(xs <= 2.0, 0.094 / (xs + 1.31), 0.028)) * np.sqrt(dT * Hw)
    a1.plot(xs, um, "--", color=a1.lines[-1].get_color(), lw=1, label=f"{name} 実験式(Heiselberg)")
    tu = np.where(V01 > 0.01, np.sqrt(2 * k01 / 3) / np.maximum(V01, 1e-6) * 100, 0)
    for xp in [0.5, 1.0, 2.0]:
        i = np.argmin(abs(xs - xp))
        summary.append((name, xp, VM[i], um[i], V01[i], T01[i], T11[i] - T01[i],
                        float(draft_rate(T01[i], V01[i], 40)), float(min(tu[i], 100)), tr))
a1.set_ylabel("床付近の風速 [m/s]"); a1.legend(fontsize=7); a1.set_ylim(0, None)
a2.set_ylabel("温度 [℃]"); a2.set_xlabel("窓からの距離 [m]"); a2.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(out, "floor_velocity_temperature.png"), dpi=150)

with open(os.path.join(out, "summary.csv"), "w") as f:
    f.write("case,x_m,vmax_floor_mps,vmax_Heiselberg_mps,v_0.1m_mps,T_0.1m_C,T_1.1m-T_0.1m_K,DR_Tu40_pct,Tu_calc_pct,T_room_1.1m_C\n")
    for s in summary:
        f.write("%s,%.1f,%.3f,%.3f,%.3f,%.2f,%.2f,%.1f,%.0f,%.2f\n" % s)
print(open(os.path.join(out, "summary.csv")).read())

# 3) 時間変化（収束の確認）
fig, ax = plt.subplots(figsize=(8, 3.2))
for name, case in [("単板", single), ("複層", double)]:
    p = glob.glob(os.path.join(case, "postProcessing/probes/*/U"))
    if not p: continue
    rows = []
    for ln in open(p[0]):
        if ln.startswith("#"): continue
        nums = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", ln)]
        rows.append(nums)
    a = np.array(rows)
    ax.plot(a[:, 0], np.hypot(a[:, 4], a[:, 5]), lw=0.8, label=f"{name} 窓から1.0m・床上0.1m")
ax.axvspan(900, 1800, color="0.9", zorder=0); ax.text(1250, 0.01, "平均した区間")
ax.set_xlabel("時間 [秒]"); ax.set_ylabel("風速 [m/s]"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(out, "probe_history.png"), dpi=150)

# 熱の釣り合い
for name, case in [("単板", single), ("複層", double)]:
    p = glob.glob(os.path.join(case, "postProcessing/heatFlux/*/wallHeatFlux.dat"))
    if not p: continue
    last = {}
    for ln in open(p[0]):
        if ln.startswith("#"): continue
        s = ln.split(); last[s[1]] = (float(s[0]), float(s[4]))
    print(name, "熱流[W/0.1m幅]", last)
