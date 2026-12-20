#!/usr/bin/env python3
"""会議室の換気ケースの結果をまとめる
使い方: python3 analyze.py <出力フォルダ> <作業フォルダ1> [<作業フォルダ2> ...]
出力: summary.csv, summary.json, viewer_data.json（再生ページ用の断面データ）, 図（png）
評価:
  公称換気時間 τn = 室容積 / 給気量
  空気齢 τ（給気口からの平均到達時間）, 室平均 <τ>, 換気効率 εa = τe / (2<τ>)   （τe：排気口の空気齢。完全混合で50%）
  局所換気指数 = τe / τ                                                    （完全混合で1）
  呼吸域（床上1.1〜1.2mの層）のCO2, 汚染除去の効率 εc = 排気のCO2差 / 呼吸域のCO2差（完全混合で1）
  CO2は外気との差を計算し、外気 420 ppm を足して表示
"""
import sys, os, re, json, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle
for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"

OUT_CO2 = 420.0
DX = 0.1
NX, NY, NZ = 60, 40, 26

def latest(case):
    ts = [d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d) and d != "0"]
    return os.path.join(case, max(ts, key=float))

def read_internal(path):
    txt = open(path).read()
    m = re.search(r"internalField\s+nonuniform\s+List<(\w+)>\s*\n?(\d+)\s*\(", txt)
    n = int(m.group(2)); body = txt[m.end():]
    if m.group(1) == "scalar":
        return np.array(body.split()[:n], float)
    vals = re.findall(r"\(([^()]+)\)", body[: n * 60 + 100])[:n]
    return np.array([v.split() for v in vals], float)

def read_patch(path, patch, kind="scalar"):
    txt = open(path).read()
    i = txt.index("boundaryField"); j = re.search(r"\n\s*" + patch + r"\s*\n\s*\{", txt[i:]).end() + i
    seg = txt[j:]
    m = re.search(r"value\s+(?:nonuniform\s+List<\w+>\s*\n?(\d+)\s*\(|uniform\s+([^;]+);)", seg)
    if m.group(2) is not None:
        return float(m.group(2)) if kind == "scalar" else None
    n = int(m.group(1)); body = seg[m.end():]
    return np.array(body.split()[:n], float)

def grid(case, t):
    C = read_internal(os.path.join(t, "C"))
    V = read_internal(os.path.join(t, "V"))
    idx = np.floor(C / DX + 1e-6).astype(int)
    return C, V, idx

def to3d(idx, vals):
    a = np.full((NX, NY, NZ) + vals.shape[1:], np.nan)
    a[idx[:, 0], idx[:, 1], idx[:, 2]] = vals
    return a

def analyze(case):
    meta = json.load(open(os.path.join(case, "case.json")))
    t = latest(case)
    tz = os.path.join(case, "0") if os.path.exists(os.path.join(case, "0", "C")) else t
    C = read_internal(os.path.join(tz, "C")); V = read_internal(os.path.join(tz, "V"))
    idx = np.floor(C / DX + 1e-6).astype(int)
    # 時間を追って解いた場合は、後半の時間平均（...Mean）を使う
    tr = os.path.exists(os.path.join(t, "co2Mean"))
    fa, fc, fT, fU = ("ageTMean", "co2Mean", "TMean", "UMean") if tr else ("age", "co2", "T", "U")
    age = read_internal(os.path.join(t, fa))
    co2 = read_internal(os.path.join(t, fc))
    T = read_internal(os.path.join(t, fT)) - 273.15
    U = read_internal(os.path.join(t, fU))
    age_fo = read_internal(os.path.join(t, "age")) if os.path.exists(os.path.join(t, "age")) else None
    Q = meta["Q"]; Vol = V.sum(); tn = Vol / Q
    mean_age = (age * V).sum() / Vol
    # 排気口（流量で重み付け）
    phi_e = read_patch(os.path.join(t, "phi"), "exhaust")
    age_e = read_patch(os.path.join(t, fa), "exhaust"); co2_e = read_patch(os.path.join(t, fc), "exhaust")
    T_e = read_patch(os.path.join(t, fT), "exhaust")
    w = np.abs(phi_e)
    age_e = float((age_e * w).sum() / w.sum()) if np.ndim(age_e) else age_e
    co2_e = float((co2_e * w).sum() / w.sum()) if np.ndim(co2_e) else co2_e
    T_e = float((T_e * w).sum() / w.sum()) - 273.15 if np.ndim(T_e) else T_e - 273.15
    mout = float(w.sum())
    # 呼吸域：床上1.1〜1.2mの層（k=11）。口の発生セルは除く
    mouth = np.zeros(len(C), bool)
    for b in meta["mouths"]:
        mouth |= (C[:, 0] > b[0]) & (C[:, 0] < b[3]) & (C[:, 1] > b[1]) & (C[:, 1] < b[4]) & (C[:, 2] > b[2]) & (C[:, 2] < b[5])
    bz = (idx[:, 2] == 11) & ~mouth
    age_bz = (age[bz] * V[bz]).sum() / V[bz].sum()
    co2_bz = (co2[bz] * V[bz]).sum() / V[bz].sum()
    co2_mean = (co2 * V).sum() / Vol
    # 席の前（顔から0.15〜0.25m前、床上1.15m）の空気齢とCO2
    A3 = to3d(idx, age); C3 = to3d(idx, co2); T3 = to3d(idx, T); U3 = to3d(idx, U)
    seats = []
    for b in meta["people"]:
        i0 = int(round(b[0] / DX)) + 1; i1 = int(round(b[3] / DX)) - 1   # 中央の2セル
        j = int(round(b[4] / DX)) + 1 if b[1] < 2 else int(round(b[1] / DX)) - 2
        seats.append(dict(x=(b[0] + b[3]) / 2, y=(b[1] + b[4]) / 2, age=float(np.nanmean(A3[i0:i1, j, 11])),
                          co2=float(np.nanmean(C3[i0:i1, j, 11]))))
    occ = (C[:, 2] < 1.8)
    spd = np.linalg.norm(U, axis=1)
    ank = (idx[:, 2] == 1); head = (idx[:, 2] == 11)
    res = dict(name=meta["name"], label=meta["label"], season=meta["season"], Ts=meta["Ts"], rad=meta["rad"],
               iters=os.path.basename(t), volume=Vol, tn_min=tn / 60, mean_age_min=mean_age / 60,
               exhaust_age_min=age_e / 60, air_change_eff=age_e / (2 * mean_age),   # 排気口の空気齢＝実際の換気時間で割る
               bz_age_min=age_bz / 60, bz_index=age_e / age_bz,
               co2_exhaust=OUT_CO2 + co2_e, co2_bz=OUT_CO2 + co2_bz, co2_mean=OUT_CO2 + co2_mean,
               co2_expected_exhaust=OUT_CO2 + meta["co2_gen_m3s"] / Q * 1e6,
               eps_c_bz=co2_e / co2_bz,
               seat_age_min=[s["age"] / 60 for s in seats], seat_co2=[OUT_CO2 + s["co2"] for s in seats],
               T_supply=meta["Ts"], T_exhaust=T_e, T_mean=float((T * V).sum() / Vol),
               T_ankle=float((T[ank] * V[ank]).sum() / V[ank].sum()), T_head=float((T[head] * V[head]).sum() / V[head].sum()),
               v_occ_max=float(spd[occ].max()), v_ankle_mean=float(spd[ank].mean()), v_head_mean=float(spd[head].mean()),
               mass_flow_out=mout, transient=tr,
               mean_age_fo_min=(float((age_fo * V).sum() / Vol / 60) if age_fo is not None else None))
    sections = dict(
        A3=A3, C3=C3, T3=T3, U3=U3)
    return res, meta, sections

def draw_people(ax, meta, plane):
    for b in meta["people"]:
        if plane == "xz":
            if b[1] < 2.05 < b[4]: ax.add_patch(Rectangle((b[0], b[2]), b[3] - b[0], b[5] - b[2], fc="0.4", ec="none"))
        else:
            ax.add_patch(Rectangle((b[0], b[1]), b[3] - b[0], b[4] - b[1], fc="0.4", ec="none"))

def openings(ax, meta, plane):
    def mark(kind, spec, col):
        if spec[0] == "ceil":
            x, y = spec[1], spec[2]
            if plane == "xz": ax.plot([x - 0.2, x + 0.2], [2.6, 2.6], color=col, lw=6, solid_capstyle="butt")
            else: ax.add_patch(Rectangle((x - 0.2, y - 0.2), 0.4, 0.4, fc="none", ec=col, lw=2.5))
        elif spec[0] == "low":
            if plane == "xz": ax.plot([6.0, 6.0], [0, 0.4], color=col, lw=6, solid_capstyle="butt")
            else: ax.plot([6.0, 6.0], [1.6, 2.4], color=col, lw=6, solid_capstyle="butt")
        else:
            if plane == "xz": ax.plot([6.0, 6.0], [0.1, 0.4], color=col, lw=6, solid_capstyle="butt")
            else: ax.plot([6.0, 6.0], [1.6, 2.4], color=col, lw=6, solid_capstyle="butt")
    mark("s", meta["supply"], "#1f77b4"); mark("e", meta["exhaust"], "#d62728")
    if meta["season"] == "heat":
        if plane == "xz": ax.plot([0, 0], [0.6, 2.4], color="#17becf", lw=6, solid_capstyle="butt")
        else: ax.plot([0, 0], [0.2, 3.8], color="#17becf", lw=6, solid_capstyle="butt")

def main():
    out = sys.argv[1]; cases = sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    results, metas, secs = [], [], []
    for c in cases:
        r, m, s = analyze(c); results.append(r); metas.append(m); secs.append(s)
        print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if not isinstance(v, list)}, ensure_ascii=False))
    json.dump(results, open(os.path.join(out, "summary.json"), "w"), ensure_ascii=False, indent=1)
    keys = ["name", "label", "tn_min", "mean_age_min", "exhaust_age_min", "air_change_eff", "bz_age_min", "bz_index",
            "co2_exhaust", "co2_expected_exhaust", "co2_bz", "eps_c_bz", "T_supply", "T_exhaust", "T_ankle", "T_head", "v_ankle_mean", "v_occ_max"]
    with open(os.path.join(out, "summary.csv"), "w") as f:
        f.write(",".join(keys) + "\n")
        for r in results:
            f.write(",".join(str(round(r[k], 3)) if isinstance(r[k], float) else str(r[k]) for k in keys) + "\n")
    n = len(cases)
    xs = (np.arange(NX) + 0.5) * DX; ys = (np.arange(NY) + 0.5) * DX; zs = (np.arange(NZ) + 0.5) * DX
    # 図1：縦断面（y=2.0、部屋の中心）の空気齢と流れ
    fig, axs = plt.subplots(n, 1, figsize=(8, 2.75 * n), constrained_layout=True)
    axs = np.atleast_1d(axs)
    for ax, r, m, s in zip(axs, results, metas, secs):
        a = np.nanmean(s["A3"][:, 19:21, :], axis=1) / 60
        u = np.nanmean(s["U3"][:, 19:21, :, :], axis=1)
        im = ax.pcolormesh(np.arange(NX + 1) * DX, np.arange(NZ + 1) * DX, a.T, cmap="viridis_r", vmin=0, vmax=25, shading="flat")
        sk = 3
        ax.quiver(xs[::sk], zs[::sk], u[::sk, ::sk, 0].T, u[::sk, ::sk, 2].T, color="w", scale=6, width=0.003)
        draw_people(ax, m, "xz"); openings(ax, m, "xz")
        ax.set_aspect("equal"); ax.set_xlim(0, 6); ax.set_ylim(0, 2.6)
        ax.set_title(f"{r['label']}　室平均の空気齢 {r['mean_age_min']:.1f}分・換気効率 {r['air_change_eff']*100:.0f}%", fontsize=10)
        ax.set_ylabel("高さ m")
    axs[-1].set_xlabel("部屋の長さ方向 m（青：給気口、赤：排気口）")
    fig.colorbar(im, ax=axs, shrink=0.6, label="空気齢 分（小さいほど新しい空気）")
    fig.savefig(os.path.join(out, "age_section.png"), dpi=130); plt.close(fig)
    # 図2：呼吸の高さ（床上1.15m）の平面のCO2
    fig, axs = plt.subplots(n, 1, figsize=(6.5, 4.0 * n), constrained_layout=True)
    axs = np.atleast_1d(axs)
    for ax, r, m, s in zip(axs, results, metas, secs):
        c = s["C3"][:, :, 11] + OUT_CO2
        im = ax.pcolormesh(np.arange(NX + 1) * DX, np.arange(NY + 1) * DX, c.T, cmap="YlOrRd", vmin=800, vmax=1400, shading="flat")
        draw_people(ax, m, "xy"); openings(ax, m, "xy")
        ax.set_aspect("equal"); ax.set_xlim(0, 6); ax.set_ylim(0, 4)
        ax.set_title(f"{r['label']}　呼吸域の平均 {r['co2_bz']:.0f} ppm", fontsize=10)
    fig.colorbar(im, ax=axs, shrink=0.6, label="CO2 ppm（外気420ppm）")
    fig.savefig(os.path.join(out, "co2_plan.png"), dpi=130); plt.close(fig)
    # 図3：数字の比べ
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
    labels = [r["label"].replace("：", "\n").replace("（", "\n（") for r in results]
    yy = np.arange(n)
    axs[0].barh(yy, [r["air_change_eff"] * 100 for r in results], color="#2a9d8f")
    axs[0].axvline(50, color="0.4", ls="--"); axs[0].set_xlabel("換気効率 %（完全混合で50%）")
    axs[1].barh(yy, [r["co2_bz"] for r in results], color="#e76f51")
    axs[1].axvline(1000, color="0.4", ls="--"); axs[1].set_xlabel("呼吸域のCO2 ppm（点線：1000ppm）"); axs[1].set_xlim(600, None)
    for ax in axs: ax.set_yticks(yy); ax.set_yticklabels(labels, fontsize=8); ax.invert_yaxis()
    axs[1].set_yticklabels([])
    fig.savefig(os.path.join(out, "compare.png"), dpi=130); plt.close(fig)
    # 再生ページ用のデータ
    vd = dict(nx=NX, ny=NY, nz=NZ, dx=DX, outdoorCO2=OUT_CO2, cases=[])
    def q(a, nd=1):
        return [None if not np.isfinite(v) else round(float(v), nd) for v in a.ravel(order="C")]
    for r, m, s in zip(results, metas, secs):
        ent = dict(name=r["name"], label=r["label"], season=r["season"], supply=m["supply"], exhaust=m["exhaust"],
                   people=m["people"], summary={k: v for k, v in r.items()})
        sl = {}
        for nm, (kind, pos) in {"xz_mid": ("xz", 19.5), "xz_seat": ("xz", 12), "xy_1.1": ("xy", 11), "xy_0.1": ("xy", 1), "xy_2.3": ("xy", 23)}.items():
            if kind == "xz":
                if pos == 19.5: f = lambda A: np.nanmean(A[:, 19:21], axis=1)
                else: f = lambda A, p=int(pos): A[:, p]
            else:
                f = lambda A, p=int(pos): A[:, :, p]
            sl[nm] = dict(age=q(f(s["A3"]) / 60), co2=q(f(s["C3"]) + OUT_CO2, 0), T=q(f(s["T3"])),
                          u=q(f(s["U3"][..., 0]), 2), v=q(f(s["U3"][..., 1]), 2), w=q(f(s["U3"][..., 2]), 2))
        ent["slices"] = sl
        vd["cases"].append(ent)
    json.dump(vd, open(os.path.join(out, "viewer_data.json"), "w"), ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    main()
