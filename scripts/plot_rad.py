"""放射あり・外気温0℃・室温約20℃の計算（単板と複層）を比べるスクリプト
使い方: python3 plot_rad.py <出力フォルダ> <出力名の頭> <ラベル1>=<作業フォルダ1> [<ラベル2>=<作業フォルダ2> ...]
例:     python3 plot_rad.py images rad "単板ガラス（U=6.0）=rad_single" "複層ガラス（U=2.9）=rad_double"
評価：窓から0.5/1.0/2.0m、床上0.1/0.6/1.1/1.7m（ISO 7726の座位・立位の高さ）
  作用温度 To = (空気温度 + 平均放射温度)/2   （風速0.2m/s未満の簡易式）
  平均放射温度 Tmrt = (G/(4σ))^(1/4)          （G：放射の入射量、小さな球が受ける放射から）
  DR：ISO 7730、床上0.1mの空気温度と風速（乱れの強さ 40%）、PMV：ISO 7730（着衣1.0clo、代謝1.2met、相対湿度40%）
"""
import sys, os, re, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from scipy.interpolate import griddata

for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"
SIG = 5.670374e-8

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

def patch_mean(path, patch):
    txt = open(path).read()
    i = txt.index("boundaryField"); j = txt.index(patch, i)
    m = re.search(r"value\s+(?:nonuniform\s+List<scalar>\s*\n?(\d+)\s*\(([^)]*)\)|uniform\s+([0-9.eE+-]+))", txt[j:])
    if m.group(3): return float(m.group(3))
    return np.array(m.group(2).split(), float).mean()

def heat(case):
    rows = {}
    for f in sorted(__import__("glob").glob(os.path.join(case, "postProcessing/heatFlux/*/wallHeatFlux.dat"))):
        for l in open(f):
            if l.startswith("#"): continue
            p = l.split()
            rows[p[1]] = float(p[4]) * 10   # 0.1m厚 → 奥行き1mあたり
    return rows

def pmv(ta, tr, v, rh=40, met=1.2, clo=1.0):
    pa = rh * 10 * math.exp(16.6536 - 4030.183 / (ta + 235))
    icl = 0.155 * clo; m = met * 58.15; w = 0; mw = m - w
    fcl = 1.05 + 0.645 * icl if icl > 0.078 else 1 + 1.29 * icl
    hcf = 12.1 * math.sqrt(max(v, 0.0)); taa = ta + 273; tra = tr + 273
    tcla = taa + (35.5 - ta) / (3.5 * icl + 0.1)
    p1 = icl * fcl; p2 = p1 * 3.96; p3 = p1 * 100; p4 = p1 * taa
    p5 = 308.7 - 0.028 * mw + p2 * (tra / 100) ** 4
    xn = tcla / 100; xf = xn
    for _ in range(150):
        xf = (xf + xn) / 2
        hcn = 2.38 * abs(100 * xf - taa) ** 0.25
        hc = max(hcf, hcn)
        xn = (p5 + p4 * hc - p2 * xf ** 4) / (100 + p3 * hc)
        if abs(xn - xf) < 1.5e-4: break
    tcl = 100 * xn - 273
    hl1 = 3.05e-3 * (5733 - 6.99 * mw - pa); hl2 = 0.42 * (mw - 58.15) if mw > 58.15 else 0
    hl3 = 1.7e-5 * m * (5867 - pa); hl4 = 0.0014 * m * (34 - ta)
    hl5 = 3.96 * fcl * (xn ** 4 - (tra / 100) ** 4); hl6 = fcl * hc * (tcl - ta)
    ts = 0.303 * math.exp(-0.036 * m) + 0.028
    return ts * (mw - hl1 - hl2 - hl3 - hl4 - hl5 - hl6)

def dr(ta, v, tu=40.0):
    v = max(v, 0.05)
    return max(0.0, min(100.0, (34 - ta) * (v - 0.05) ** 0.62 * (0.37 * v * tu + 3.14)))

def load(case):
    d = latest(case)
    C = read_field(os.path.join(d, "C"))
    r = dict(x=C[:, 0], y=C[:, 1], T=read_field(os.path.join(d, "TMean")) - 273.15)
    U = read_field(os.path.join(d, "UMean")); r["ux"], r["uy"] = U[:, 0], U[:, 1]; r["V"] = np.hypot(U[:, 0], U[:, 1])
    r["G"] = read_field(os.path.join(d, "GMean")); r["Tw"] = patch_mean(os.path.join(d, "T"), "window") - 273.15
    r["Th"] = patch_mean(os.path.join(d, "T"), "heater") - 273.15; r["time"] = os.path.basename(d); r["heat"] = heat(case)
    ts = os.path.join(case, "system", "topoSetDict")   # カーテンの範囲
    r["curtain"] = None
    if os.path.exists(ts):
        m = re.search(r"box \((0\.0999|0\.0499) ([0-9.]+) -1\) \((?:0\.1001|0\.0501) ([0-9.]+) 1\)", open(ts).read())
        if m: r["curtain"] = (float(m.group(2)), float(m.group(3))); r["curtain_x"] = float(m.group(1)) + 0.0001
    return r

from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay
def at(r, key, x, y):
    # 三角形分割は1ケースにつき1回だけ作って使い回す（毎回作ると遅いため）
    if "_tri" not in r: r["_tri"] = Delaunay(np.c_[r["x"], r["y"]])
    k = "_ip_" + key
    if k not in r: r[k] = LinearNDInterpolator(r["_tri"], r[key])
    return float(r[k](x, y))

def vmax_floor(r, x):
    m = (abs(r["x"] - x) < 0.04) & (r["y"] < 0.3); return r["V"][m].max()

out, prefix = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
cases = {}
for a in sys.argv[3:]:
    lab, path = a.rsplit("=", 1); cases[lab] = load(path)
xs_eval = [0.5, 1.0, 2.0]; hs = [0.1, 0.6, 1.1, 1.7]
lines = ["case,x_m,height_m,Ta_C,Tmrt_C,To_C,v_mps"]
summary = []
for name, r in cases.items():
    tr = at(r, "T", 3.0, 1.1); h = r["heat"]
    print(f"== {name} (t={r['time']})  室温(中央1.1m)={tr:.2f}℃  窓の表面={r['Tw']:.2f}℃  暖房面={r['Th']:.1f}℃")
    print("   熱 W/m: " + ", ".join(f"{k}={v:.1f}" for k, v in h.items()) + f"  合計={sum(h.values()):.1f}")
    for x in xs_eval:
        vals = {}
        for y in hs:
            ta = at(r, "T", x, y); g = at(r, "G", x, y); tm = (g / (4 * SIG)) ** 0.25 - 273.15; v = at(r, "V", x, y)
            vals[y] = (ta, tm, (ta + tm) / 2, v); lines.append(f"{name},{x},{y},{ta:.2f},{tm:.2f},{(ta+tm)/2:.2f},{v:.3f}")
        vf = vmax_floor(r, x); ta01 = vals[0.1][0]
        p = pmv(vals[0.6][0], vals[0.6][1], vals[0.6][3])
        s = dict(name=name, x=x, To06=vals[0.6][2], Ta01=ta01, dT=vals[1.1][0] - ta01, vfloor=vf, DR=dr(ta01, vals[0.1][3]), PMV=p, Tmrt06=vals[0.6][1])
        summary.append(s)
        print(f"   x={x}: 足元0.1m {ta01:.1f}℃ {vals[0.1][3]:.2f}m/s / 床付近の最大風速 {vf:.2f}m/s / DR(0.1m) {s['DR']:.0f}% / 上下差 {s['dT']:.1f}K / 0.6mの放射温度 {vals[0.6][1]:.1f}℃ 作用温度 {vals[0.6][2]:.1f}℃ / PMV {p:+.2f}")
open(os.path.join(out, f"{prefix}_points.csv"), "w").write("\n".join(lines) + "\n")
with open(os.path.join(out, f"{prefix}_summary.csv"), "w") as f:
    f.write("case,x_m,Ta01_C,vfloor_mps,DR_pct,dT_1.1-0.1_K,Tmrt06_C,To06_C,PMV06,room_C,window_loss_W_per_m,heater_W_per_m\n")
    for s in summary:
        r = cases[s['name']]; h = r["heat"]
        f.write(f"{s['name']},{s['x']},{s['Ta01']:.2f},{s['vfloor']:.3f},{s['DR']:.1f},{s['dT']:.2f},{s['Tmrt06']:.2f},{s['To06']:.2f},{s['PMV']:.2f},{at(r, 'T', 3.0, 1.1):.2f},{-h.get('window', 0):.1f},{h.get('heater', 0):.1f}\n")

# 図1：断面の温度と流れ
fig, axes = plt.subplots(len(cases), 1, figsize=(8, 3.3 * len(cases)), sharex=True)
axes = np.atleast_1d(axes)
xi, yi = np.meshgrid(np.linspace(0, 6, 301), np.linspace(0, 2.7, 136))
xq, yq = np.meshgrid(np.linspace(0.1, 5.9, 30), np.linspace(0.08, 2.62, 14))
for ax, (name, r) in zip(axes, cases.items()):
    pts = np.c_[r["x"], r["y"]]
    at(r, "T", 1, 1); at(r, "ux", 1, 1); at(r, "uy", 1, 1)
    cs = ax.contourf(xi, yi, r["_ip_T"](xi, yi), levels=np.arange(14, 24.01, 0.5), cmap="coolwarm", extend="both")
    ax.quiver(xq, yq, r["_ip_ux"](xq, yq), r["_ip_uy"](xq, yq), scale=1.5, width=0.0025)
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6); ax.plot([6, 6], [0, 0.6], color="orangered", lw=6)
    if r["curtain"]: ax.plot([r["curtain_x"]] * 2, r["curtain"], color="seagreen", lw=3)
    ax.set_aspect("equal"); ax.set_ylabel("高さ [m]")
    ax.set_title(f"{name}　窓の表面 {r['Tw']:.1f}℃　部屋の中央 {at(r, 'T', 3.0, 1.1):.1f}℃", fontsize=10)
axes[-1].set_xlabel("窓からの距離 [m]")
fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.7)
fig.suptitle("外気温0℃、放射あり（時間平均）　青：窓　緑：カーテン・ハニカム　赤：暖房面" if any(r["curtain"] for r in cases.values()) else "外気温0℃、放射あり（時間平均）")
fig.savefig(os.path.join(out, f"{prefix}_section.png"), dpi=150); plt.close(fig)

# 図2：窓からの距離ごとの指標
xs = np.linspace(0.3, 3.0, 28)
fig, axs = plt.subplots(2, 2, figsize=(10, 7))
for name, r in cases.items():
    To = []; drs = []; pm = []; vf = []
    for x in xs:
        ta = at(r, "T", x, 0.6); tm = (at(r, "G", x, 0.6) / (4 * SIG)) ** 0.25 - 273.15; v = at(r, "V", x, 0.6)
        To.append((ta + tm) / 2); pm.append(pmv(ta, tm, v))
        f = vmax_floor(r, x); vf.append(f); drs.append(dr(at(r, "T", x, 0.1), at(r, "V", x, 0.1)))
    axs[0, 0].plot(xs, To, label=name); axs[0, 1].plot(xs, pm, label=name)
    axs[1, 0].plot(xs, vf, label=name); axs[1, 1].plot(xs, drs, label=name)
axs[0, 0].set_title("作用温度（床上0.6m、座った人の高さ）"); axs[0, 0].set_ylabel("℃")
axs[0, 1].set_title("PMV（床上0.6m、1.0clo・1.2met）"); axs[0, 1].axhspan(-0.5, 0.5, color="green", alpha=0.1, label="区分Bの範囲")
axs[1, 0].set_title("床付近（0.3m以下）の最大風速"); axs[1, 0].set_ylabel("m/s")
axs[1, 1].set_title("足元の不快感率 DR（床上0.1m）"); axs[1, 1].set_ylabel("%"); axs[1, 1].axhline(20, color="k", ls="--", lw=1, label="区分Bの目安 20%")
for ax in axs.flat: ax.set_xlabel("窓からの距離 [m]"); ax.grid(alpha=.3); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(out, f"{prefix}_comfort.png"), dpi=150)

# 図3：窓まわりの拡大（窓から1.2mまで、ケースを横に並べる）
fig, axes = plt.subplots(1, len(cases), figsize=(2.6 * len(cases) + 1.2, 5.6), sharey=True)
axes = np.atleast_1d(axes)
xi2, yi2 = np.meshgrid(np.linspace(0, 1.2, 241), np.linspace(0, 2.7, 271))
xq2, yq2 = np.meshgrid(np.linspace(0.03, 1.17, 12), np.linspace(0.05, 2.65, 26))
for ax, (name, r) in zip(axes, cases.items()):
    at(r, "T", 1, 1); at(r, "ux", 1, 1); at(r, "uy", 1, 1)
    cs = ax.contourf(xi2, yi2, r["_ip_T"](xi2, yi2), levels=np.arange(4, 24.01, 1), cmap="coolwarm", extend="both")
    ax.quiver(xq2, yq2, r["_ip_ux"](xq2, yq2), r["_ip_uy"](xq2, yq2), scale=2.0, width=0.006)
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6)
    if r["curtain"]: ax.plot([r["curtain_x"]] * 2, r["curtain"], color="seagreen", lw=3)
    ax.set_xlim(0, 1.2); ax.set_ylim(0, 2.7); ax.set_aspect("equal"); ax.set_title(name, fontsize=10); ax.set_xlabel("窓から [m]")
axes[0].set_ylabel("高さ [m]")
fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.7)
fig.savefig(os.path.join(out, f"{prefix}_zoom.png"), dpi=150)
