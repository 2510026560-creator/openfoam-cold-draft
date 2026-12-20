"""暖房方式（奥の壁の暖房・床暖房・エアコン）を同じ熱量で比べる図と表を作る
使い方: python3 plot_heat.py <出力フォルダ> <出力名の頭> <ラベル>=<作業フォルダ>:<方式 wall|floor|ac> ...
例:     python3 plot_heat.py images heat "奥の壁の暖房=rad_single:wall" "床暖房=heat_floor:floor" "エアコン=heat_ac:ac"
共通の関数（読み込み、PMV、DR）は plot_rad.py のものをそのまま使う
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, "plot_rad.py"), encoding="utf-8").read().split("out, prefix = sys.argv")[0])


def patch_vals(path, patch, vector=False):
    txt = open(path).read(); i = txt.index("boundaryField"); j = txt.index(patch, i)
    seg = txt[j:]
    m = re.search(r"value\s+nonuniform\s+List<(?:scalar|vector)>\s*\n?(\d+)\s*\(", seg)
    n = int(m.group(1)); body = seg[m.end():]
    if vector:
        return np.array([v.split() for v in re.findall(r"\(([^()]+)\)", body)[:n]], float)
    return np.array(body.split()[:n], float)

def patch_area_mean(d, patch):
    # 面の数ではなく長さで重み付けした平均（壁際ほど格子が細かいので、単純平均だと壁際に偏る）
    T = patch_vals(os.path.join(d, "T"), patch); C = patch_vals(os.path.join(d, "C"), patch, vector=True)
    k = 0 if np.ptp(C[:, 0]) > np.ptp(C[:, 1]) else 1
    s = C[:, k]; o = np.argsort(s); s = s[o]; T = T[o]
    e = np.r_[2 * s[0] - (s[0] + s[1]) / 2, (s[1:] + s[:-1]) / 2, 2 * s[-1] - (s[-1] + s[-2]) / 2]
    w = np.diff(e); return float((T * w).sum() / w.sum())

out, prefix = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
cases = {}
for a in sys.argv[3:]:
    lab, rest = a.rsplit("=", 1); path, mode = rest.rsplit(":", 1)
    r = load(path); r["mode"] = mode
    d = latest(path)
    for p in ["floor", "ceiling", "interiorWall", "exteriorWall"]:
        r["S_" + p] = patch_area_mean(d, p) - 273.15
    r["Tw"] = patch_area_mean(d, "window") - 273.15
    cases[lab] = r

hs = [0.1, 0.6, 1.1, 1.7]
rows = ["case,x_m,Ta01_C,Ta11_C,Ta17_C,dT_1.1-0.1_K,Tmrt06_C,To06_C,PMV06,DR01_pct,vfloor_mps,room_C,window_C,floor_C,ceiling_C,window_loss_W_per_m"]
for name, r in cases.items():
    h = r["heat"]
    print(f"== {name} (t={r['time']}) 室温(中央1.1m)={at(r,'T',3.0,1.1):.2f}℃ 窓{r['Tw']:.1f} 床{r['S_floor']:.1f} 天井{r['S_ceiling']:.1f} 内壁{r['S_interiorWall']:.1f}")
    print("   熱 W/m: " + ", ".join(f"{k}={v:.1f}" for k, v in h.items()) + f"  合計={sum(h.values()):.1f}")
    for x in [0.5, 1.0, 3.0]:
        ta = {y: at(r, "T", x, y) for y in hs}
        tm = (at(r, "G", x, 0.6) / (4 * SIG)) ** 0.25 - 273.15; v06 = at(r, "V", x, 0.6)
        p = pmv(ta[0.6], tm, v06); d01 = dr(ta[0.1], at(r, "V", x, 0.1)); vf = vmax_floor(r, x)
        print(f"   x={x}: 0.1m {ta[0.1]:.1f} 1.1m {ta[1.1]:.1f} 1.7m {ta[1.7]:.1f} 上下差 {ta[1.1]-ta[0.1]:.1f}K 放射 {tm:.1f} 作用 {(ta[0.6]+tm)/2:.1f} PMV {p:+.2f} DR {d01:.0f}% 床付近最大 {vf:.2f}")
        rows.append(f"{name},{x},{ta[0.1]:.2f},{ta[1.1]:.2f},{ta[1.7]:.2f},{ta[1.1]-ta[0.1]:.2f},{tm:.2f},{(ta[0.6]+tm)/2:.2f},{p:.2f},{d01:.1f},{vf:.3f},{at(r,'T',3.0,1.1):.2f},{r['Tw']:.2f},{r['S_floor']:.2f},{r['S_ceiling']:.2f},{-h.get('window',0):.1f}")
open(os.path.join(out, f"{prefix}_summary.csv"), "w").write("\n".join(rows) + "\n")

def mark(ax, r):
    ax.plot([0, 0], [0.6, 2.4], color="deepskyblue", lw=6)
    if r["mode"] == "wall": ax.plot([6, 6], [0, 0.6], color="orangered", lw=6)
    if r["mode"] == "floor": ax.plot([0, 6], [0, 0], color="orangered", lw=6)
    if r["mode"] == "ac": ax.add_patch(plt.Rectangle((5.75, 2.25), 0.2, 0.1, color="orangered"))

# 図1：断面
fig, axes = plt.subplots(len(cases), 1, figsize=(8, 3.3 * len(cases)), sharex=True)
axes = np.atleast_1d(axes)
xi, yi = np.meshgrid(np.linspace(0, 6, 301), np.linspace(0, 2.7, 136))
xq, yq = np.meshgrid(np.linspace(0.1, 5.9, 30), np.linspace(0.08, 2.62, 14))
for ax, (name, r) in zip(axes, cases.items()):
    at(r, "T", 1, 1); at(r, "ux", 1, 1); at(r, "uy", 1, 1)
    cs = ax.contourf(xi, yi, r["_ip_T"](xi, yi), levels=np.arange(14, 26.01, 0.5), cmap="coolwarm", extend="both")
    ax.quiver(xq, yq, r["_ip_ux"](xq, yq), r["_ip_uy"](xq, yq), scale=1.5, width=0.0025)
    mark(ax, r); ax.set_aspect("equal"); ax.set_ylabel("高さ [m]")
    ax.set_title(f"{name}　部屋の中央 {at(r, 'T', 3.0, 1.1):.1f}℃　床の表面 {r['S_floor']:.1f}℃　窓の表面 {r['Tw']:.1f}℃", fontsize=10)
axes[-1].set_xlabel("窓からの距離 [m]")
fig.colorbar(cs, ax=axes, label="空気温度 [℃]", shrink=0.7)
fig.suptitle("同じ熱量（192 W/m）で暖房方式を比べる　外気温0℃、単板ガラス、放射あり（時間平均）　赤：暖房")
fig.savefig(os.path.join(out, f"{prefix}_section.png"), dpi=150); plt.close(fig)

# 図2：部屋の中央の上下の温度分布と、窓からの距離ごとのPMV・DR
fig, axs = plt.subplots(1, 3, figsize=(13, 4.5))
ys = np.linspace(0.05, 2.65, 53); xs = np.linspace(0.3, 3.0, 28)
for name, r in cases.items():
    axs[0].plot([at(r, "T", 3.0, y) for y in ys], ys, label=name)
    pm = []; drs = []
    for x in xs:
        ta = at(r, "T", x, 0.6); tm = (at(r, "G", x, 0.6) / (4 * SIG)) ** 0.25 - 273.15
        pm.append(pmv(ta, tm, at(r, "V", x, 0.6))); drs.append(dr(at(r, "T", x, 0.1), at(r, "V", x, 0.1)))
    axs[1].plot(xs, pm, label=name); axs[2].plot(xs, drs, label=name)
axs[0].set_title("部屋の中央（窓から3m）の上下の空気温度"); axs[0].set_xlabel("℃"); axs[0].set_ylabel("高さ [m]")
axs[1].set_title("PMV（床上0.6m）"); axs[1].axhspan(-0.5, 0.5, color="green", alpha=0.1, label="区分Bの範囲"); axs[1].set_xlabel("窓からの距離 [m]")
axs[2].set_title("足元の不快感率 DR（床上0.1m）"); axs[2].axhline(20, color="k", ls="--", lw=1, label="区分Bの目安 20%"); axs[2].set_xlabel("窓からの距離 [m]"); axs[2].set_ylabel("%")
for ax in axs: ax.grid(alpha=.3); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig(os.path.join(out, f"{prefix}_comfort.png"), dpi=150)
