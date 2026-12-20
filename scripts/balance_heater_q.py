"""t1〜t2秒に窓と外壁から逃げた熱（0.1m厚あたり）を平均し、釣り合う暖房面(0.6m×0.1m)の熱流束[W/m²]を出す
使い方: python3 balance_heater_q.py <作業フォルダ> <t1> <t2>"""
import sys, glob
case, t1, t2 = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
loss, n = {}, {}
for f in glob.glob(case + "/postProcessing/heatFlux/*/wallHeatFlux.dat"):
    for l in open(f):
        if l.startswith("#"): continue
        p = l.split(); t = float(p[0])
        if t1 <= t <= t2 and p[1] in ("window", "exteriorWall"):
            loss[p[1]] = loss.get(p[1], 0) + float(p[4]); n[p[1]] = n.get(p[1], 0) + 1
print(f"{-sum(loss[k] / n[k] for k in loss) / 0.06:.1f}")
