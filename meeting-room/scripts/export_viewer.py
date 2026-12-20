#!/usr/bin/env python3
"""再生ページ用のデータを作る
使い方: python3 export_viewer.py <analyze.pyの出力フォルダ> <ページのフォルダ> <作業フォルダ1> [...]
data.json: analyze.py の viewer_data.json に、席のCO2の時間変化（hist）を足したもの
anim.json: 4分ごとの瞬間の断面（縦断面の中央と、呼吸の高さの平面）の空気齢・CO2・温度
"""
import sys, os, re, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from analyze import read_internal, DX, NX, NY, NZ, OUT_CO2

out, page, cases = sys.argv[1], sys.argv[2], sys.argv[3:]
vd = json.load(open(os.path.join(out, "viewer_data.json")))
STEP = int(os.environ.get("ASTEP", 240))
anim = dict(t=None, cases=[])
for ent, case in zip(vd["cases"], cases):
    # 席のCO2（8席の平均）
    p = os.path.join(case, "postProcessing/seats/0/co2")
    t, seat = [], []
    for l in open(p):
        if l.startswith("#"): continue
        v = l.split(); t.append(float(v[0])); seat.append(OUT_CO2 + float(np.mean([float(x) for x in v[1:]])))
    ent["summary"]["seat_co2_end"] = seat[-1]   # 顔のすぐ前（自分の息の影響が大きい）。図には使わない
    # 呼吸の高さ（床上1.1〜1.2mの層、口のセルを除く）の平均CO2の時間変化：2分ごとの書き出しから
    C0 = read_internal(os.path.join(case, "0", "C")); V0 = read_internal(os.path.join(case, "0", "V"))
    lay = np.floor(C0[:, 2] / DX + 1e-6).astype(int) == 11
    meta = json.load(open(os.path.join(case, "case.json")))
    for b in meta["mouths"]:
        lay &= ~((C0[:, 0] > b[0]) & (C0[:, 0] < b[3]) & (C0[:, 1] > b[1]) & (C0[:, 1] < b[4]) & (C0[:, 2] > b[2]) & (C0[:, 2] < b[5]))
    ht, hb = [], []
    for d in sorted([d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d) and os.path.exists(os.path.join(case, d, "co2"))], key=float):
        txt = open(os.path.join(case, d, "co2")).read()
        m = re.search(r"internalField\s+uniform\s+([-0-9.eE+]+)\s*;", txt)
        cv = np.full(len(C0), float(m.group(1))) if m else read_internal(os.path.join(case, d, "co2"))
        ht.append(round(float(d))); hb.append(round(OUT_CO2 + float((cv[lay] * V0[lay]).sum() / V0[lay].sum())))
    ent["hist"] = dict(t=ht, seat=hb)
    ent["summary"]["bz_co2_end"] = hb[-1]
    # 瞬間の断面
    C = read_internal(os.path.join(case, "0", "C")); idx = np.floor(C / DX + 1e-6).astype(int)
    times = sorted([d for d in os.listdir(case) if re.fullmatch(r"[0-9.]+", d)], key=float)
    times = [d for d in times if abs(float(d) / STEP - round(float(d) / STEP)) < 1e-6 and os.path.exists(os.path.join(case, d, "co2"))]
    fr = {"xz_mid": {"age": [], "co2": [], "T": []}, "xy_1.1": {"age": [], "co2": [], "T": []}}
    tt = []
    for d in times:
        tt.append(float(d))
        for f, nm, conv, nd in [("ageT", "age", lambda a: a / 60, 1), ("co2", "co2", lambda a: a + OUT_CO2, 0), ("T", "T", lambda a: a - 273.15, 1)]:
            txt = open(os.path.join(case, d, f)).read()
            m = re.search(r"internalField\s+uniform\s+([-0-9.eE+]+)\s*;", txt)
            vals = np.full(len(C), float(m.group(1))) if m else read_internal(os.path.join(case, d, f))
            a3 = np.full((NX, NY, NZ), np.nan); a3[idx[:, 0], idx[:, 1], idx[:, 2]] = conv(vals)
            for sl, arr in [("xz_mid", np.nanmean(a3[:, 19:21, :], axis=1)), ("xy_1.1", a3[:, :, 11])]:
                fr[sl][nm].append([None if not np.isfinite(v) else round(float(v), nd) for v in arr.ravel()])
    anim["t"] = tt
    anim["cases"].append(dict(name=ent["name"], frames=fr))
json.dump(vd, open(os.path.join(page, "data.json"), "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(anim, open(os.path.join(page, "anim.json"), "w"), ensure_ascii=False, separators=(",", ":"))
print("frames", len(anim["t"]), os.path.getsize(os.path.join(page, "data.json")), os.path.getsize(os.path.join(page, "anim.json")))

# 図：席のCO2の時間変化
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
for f in ["/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"]:
    if os.path.exists(f):
        font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"
fig, ax = plt.subplots(figsize=(8, 4.2), constrained_layout=True)
cols = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e"]
for k, ent in enumerate(vd["cases"]):
    ax.plot(np.array(ent["hist"]["t"]) / 60, ent["hist"]["seat"], color=cols[k % 5], lw=2, marker="o", ms=3, label=ent["label"])
ax.axhline(1000, color="0.4", ls="--", lw=1)
ax.set_xlabel("会議が始まってからの時間 分"); ax.set_ylabel("呼吸の高さ（床上1.1〜1.2m）の平均CO2 ppm")
ax.set_xlim(0, max(ent["hist"]["t"][-1] for ent in vd["cases"]) / 60); ax.grid(alpha=.3); ax.legend(fontsize=8, loc="lower right")
fig.savefig(os.path.join(out, "co2_history.png"), dpi=130)
