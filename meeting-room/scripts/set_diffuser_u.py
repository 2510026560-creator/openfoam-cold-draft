#!/usr/bin/env python3
"""天井の4方向吹出し口（0.4m角）を「運動量の近似」で与える：
面ごとに、真下向きの速さ = 風量/面積、水平方向（吹出し口の中心から外向き）の速さ UH を与える。
UH は、実際の吹出し口の首の風速 約2.5 m/s 相当の運動量（ρ Q V0）になるように 2.5 m/s とした。
使い方: python3 set_diffuser_u.py <作業フォルダ>   （0/C に面の中心が書き出してあること）
"""
import sys, re, json, math
work = sys.argv[1]
meta = json.load(open(f"{work}/case.json"))
_, xc, yc = meta["supply"]
UH = 2.5
txt = open(f"{work}/0/C").read()
m = re.search(r"supply\s*\{[^}]*?value\s+nonuniform\s+List<vector>\s*(\d+)\s*\((.*?)\)\s*;", txt, re.S)
n = int(m.group(1))
pts = re.findall(r"\(([-\d.eE+]+) ([-\d.eE+]+) ([-\d.eE+]+)\)", m.group(2))
assert len(pts) == n, (len(pts), n)
area = n * 0.1 * 0.1
wdown = meta["Q"] / area
vals = []
for x, y, z in pts:
    dx, dy = float(x) - xc, float(y) - yc
    r = math.hypot(dx, dy)
    vals.append("(%.4f %.4f %.4f)" % (UH * dx / r, UH * dy / r, -wdown))
lst = "nonuniform List<vector> %d (%s)" % (n, " ".join(vals))
u = open(f"{work}/0/U").read().replace("SUPPLY_U_LIST", lst)
open(f"{work}/0/U", "w").write(u)
print("supply faces", n, "down", round(wdown, 3), "m/s")
