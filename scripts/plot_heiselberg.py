"""Heiselberg (1994) の実験室を再現した計算を、論文の実験式と比べるスクリプト
使い方: python3 plot_heiselberg.py <出力フォルダ> <作業フォルダ1> [<作業フォルダ2> ...]
論文: P. Heiselberg, "Draught Risk from Cold Vertical Surfaces", Building and Environment 29(3), 1994
  実験室 7m×6m×3m、端の壁(6m×3m=18m²)が冷たい面。基準温度 tr は部屋中央の床上1.1m。
  u_max = 0.055√(hΔt)            (x < 0.4m)
        = 0.094√(hΔt)/(x+1.31)   (0.4 ≤ x ≤ 2.0m)
        = 0.028√(hΔt)            (x > 2.0m)
  t_f   = t_r − (0.3 − 0.034x)Δt
  測定範囲: 床上 0.01〜0.5m、壁から 0.2〜6.0m
"""
import sys, os, re, glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from scipy.interpolate import griddata
sys.path.insert(0, os.path.dirname(__file__))

for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"

def latest(case):
    ts = [d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d) and d != "0"]
    return os.path.join(case, max(ts, key=float))

def read_field(path):
    txt = open(path).read()
    m = re.search(r"internalField\s+nonuniform\s+List<(\w+)>\s*\n?(\d+)\s*\(", txt)
    n = int(m.group(2)); body = txt[m.end():]
    if m.group(1) == "scalar":
        return np.array(body.split()[:n], float)
    vals = re.findall(r"\(([^()]+)\)", body)[:n]
    return np.array([v.split() for v in vals], float)

def cold_T(case):
    txt = open(os.path.join(case, "0", "T")).read()
    return float(re.search(r"coldWall\s*\{[^}]*value\s+uniform\s+([0-9.]+)", txt).group(1)) - 273.15

H = 3.0
def heis_u(x, dt):
    s = np.sqrt(H * dt)
    return np.where(x < 0.4, 0.055 * s, np.where(x <= 2.0, 0.094 * s / (x + 1.31), 0.028 * s))

out = sys.argv[1]; cases = sys.argv[2:]
os.makedirs(out, exist_ok=True)
xs = np.array([0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0])
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2))
rows = []
for case in cases:
    d = latest(case)
    C = read_field(os.path.join(d, "C")); T = read_field(os.path.join(d, "TMean")) - 273.15
    U = read_field(os.path.join(d, "UMean")); V = np.hypot(U[:, 0], U[:, 1])
    x, y = C[:, 0], C[:, 1]
    tr = float(griddata(np.c_[x, y], T, [(3.5, 1.1)])[0])
    ts = cold_T(case); dt = tr - ts
    gr = 9.81 / (tr + 273.15) * dt * H**3 / (1.5e-5) ** 2
    um, tf = [], []
    for xq in xs:
        m = (abs(x - xq) < 0.04) & (y >= 0.01) & (y <= 0.5)
        um.append(V[m].max()); tf.append(T[m].min())
    um, tf = np.array(um), np.array(tf)
    fl = "floor" in os.path.basename(case.rstrip("/"))
    lab = f"計算（床{'22℃' if fl else '断熱'}）Δt={dt:.1f}K"
    st = dict(ls="-" if fl else ":", marker="o" if dt > 5 else "s", color="tab:blue" if fl else "tab:gray", mfc="tab:blue" if fl else "white")
    a1.plot(xs, um / np.sqrt(H * dt), label=lab, **st)
    a2.plot(xs, (tr - tf) / dt, label=lab, **st)
    for xq, u, t in zip(xs, um, tf):
        rows.append((os.path.basename(case.rstrip("/")), dt, tr, xq, u, float(heis_u(np.array(xq), dt)), t, tr - (0.3 - 0.034 * xq) * dt))
    print(f"{case}: tr={tr:.2f} ts={ts:.2f} dt={dt:.2f} Gr={gr:.2e} time={os.path.basename(d)}")
    for xq in [0.5, 1.0, 2.0, 4.0]:
        i = list(xs).index(xq)
        print(f"  x={xq}: umax={um[i]:.3f} heis={float(heis_u(np.array(xq), dt)):.3f} ratio={um[i]/float(heis_u(np.array(xq), dt)):.2f}"
              f"  tf={tf[i]:.2f} heis_tf={tr-(0.3-0.034*xq)*dt:.2f}")
xx = np.linspace(0.2, 6, 300)
a1.plot(xx, heis_u(xx, 1.0) / np.sqrt(H), "k--", lw=2, label="Heiselbergの実験式")
a1.set_xlabel("冷たい面からの距離 x [m]"); a1.set_ylabel("床付近の最大風速 / √(hΔt)")
a1.set_title("床付近（0.5m以下）の最大風速"); a1.set_ylim(0, 0.08); a1.grid(alpha=.3); a1.legend(fontsize=8)
a2.plot(xx, 0.3 - 0.034 * xx, "k--", lw=2, label="Heiselbergの実験式")
a2.set_xlabel("冷たい面からの距離 x [m]"); a2.set_ylabel("(t_r − 床付近の最低温度) / Δt")
a2.set_title("床付近の温度の下がり方"); a2.set_ylim(0, 0.5); a2.grid(alpha=.3); a2.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(out, "heiselberg_validation.png"), dpi=150)
with open(os.path.join(out, "heiselberg_validation.csv"), "w") as f:
    f.write("case,dt_K,tr_C,x_m,umax_calc,umax_heiselberg,tf_calc_C,tf_heiselberg_C\n")
    for r in rows:
        f.write("%s,%.2f,%.2f,%.2f,%.4f,%.4f,%.2f,%.2f\n" % r)
