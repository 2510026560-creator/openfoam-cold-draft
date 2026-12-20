"""3次元（snappyHexMesh）版の断面を図にするスクリプト
使い方: python3 plot_3d.py <3次元の作業フォルダ> <出力フォルダ>
"""
import os, re, sys, glob
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib import font_manager
f = "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf"
if os.path.exists(f):
    font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = "IPAGothic"

def read_vtk(path):
    tok = open(path).read().split()
    i = tok.index("POINTS"); n = int(tok[i + 1])
    pts = np.array(tok[i + 3:i + 3 + 3 * n], float).reshape(n, 3)
    j = tok.index("POLYGONS"); npoly = int(tok[j + 1])
    k = j + 3; polys = []
    if tok[k] == "OFFSETS":          # VTK 5.1 形式
        k += 2; offs = []
        while tok[k] != "CONNECTIVITY":
            offs.append(int(tok[k])); k += 1
        k += 2; conn = []
        while k < len(tok) and re.fullmatch(r"-?\d+", tok[k]):
            conn.append(int(tok[k])); k += 1
        polys = [conn[offs[a]:offs[a + 1]] for a in range(len(offs) - 1)]
    else:
        for _ in range(npoly):
            m = int(tok[k]); polys.append([int(v) for v in tok[k + 1:k + 1 + m]]); k += 1 + m
    fields = {}
    for name in ["TMean", "UMean", "T", "U"]:
        for idx, t in enumerate(tok):
            if t == name and idx > 0 and tok[idx + 1] in ("1", "3") and tok[idx - 1] != "SCALARS":
                nc = int(tok[idx + 1]); cnt = int(tok[idx + 2])
                fields[name] = np.array(tok[idx + 4:idx + 4 + nc * cnt], float).reshape(cnt, nc)
                break
            if t == "SCALARS" and tok[idx + 1] == name:
                cnt = len(polys); s = idx + 3
                if tok[s] == "1": s += 1
                if tok[s] == "LOOKUP_TABLE": s += 2
                fields[name] = np.array(tok[s:s + cnt], float).reshape(cnt, 1); break
            if t == "VECTORS" and tok[idx + 1] == name:
                cnt = len(polys); s = idx + 3
                fields[name] = np.array(tok[s:s + 3 * cnt], float).reshape(cnt, 3); break
    return pts, polys, fields

case, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
d = sorted(glob.glob(os.path.join(case, "postProcessing/slices/*")), key=lambda p: float(os.path.basename(p)))[-1]
print("slice time:", d)

def surf(name):
    c = glob.glob(os.path.join(d, name + "*.vtk"))
    return read_vtk(c[0])

# 縦断面（窓の中央、y=1.8m）：メッシュと温度
pts, polys, F = surf("sectionY")
T = F["TMean"][:, 0] - 273.15
verts = [pts[p][:, [0, 2]] for p in polys]
fig, axes = plt.subplots(2, 1, figsize=(9, 7))
pc = PolyCollection(verts, facecolor="none", edgecolor="k", linewidths=0.15)
axes[0].add_collection(pc); axes[0].set_xlim(-0.2, 2.0); axes[0].set_ylim(0, 2.7)
axes[0].set_aspect("equal"); axes[0].set_title("snappyHexMeshで作ったメッシュ（窓の中央の縦断面、窓から2mまで）")
pc2 = PolyCollection(verts, array=T, cmap="coolwarm", edgecolor="face", linewidths=0.3)
pc2.set_clim(14, 22)
axes[1].add_collection(pc2); axes[1].set_xlim(-0.2, 5.0); axes[1].set_ylim(0, 2.7)
axes[1].set_aspect("equal"); axes[1].set_title("時間平均の空気温度（同じ断面）")
fig.colorbar(pc2, ax=axes[1], label="空気温度 [℃]", shrink=0.8)
for ax in axes:
    ax.set_xlabel("窓からの距離 [m]"); ax.set_ylabel("高さ [m]")
fig.tight_layout(); fig.savefig(os.path.join(out, "3d_mesh_and_T_section.png"), dpi=170)

# 床上0.1mの水平面：風速の分布
pts, polys, F = surf("floor01")
U = F["UMean"]; V = np.hypot(U[:, 0], U[:, 1])
verts = [pts[p][:, [0, 1]] for p in polys]
fig, ax = plt.subplots(figsize=(8, 5))
pc = PolyCollection(verts, array=V, cmap="viridis", edgecolor="face", linewidths=0.3); pc.set_clim(0, 0.3)
ax.add_collection(pc); ax.set_xlim(-0.15, 5.0); ax.set_ylim(0, 3.6); ax.set_aspect("equal")
ax.plot([0, 0], [0.8, 2.8], color="deepskyblue", lw=5)
fig.colorbar(pc, ax=ax, label="床上0.1mの風速 [m/s]")
ax.set_xlabel("窓からの距離 [m]"); ax.set_ylabel("部屋の幅方向 [m]（青い線が窓）")
ax.set_title("床上0.1mの風速（時間平均、上から見た図）")
fig.tight_layout(); fig.savefig(os.path.join(out, "3d_floor_velocity_plan.png"), dpi=150)

# 窓の中央線上（y=1.8）の床上0.1mの値
cen = np.array([np.mean(pts[p], axis=0) for p in polys])
Tf = F["TMean"][:, 0] - 273.15
sel = abs(cen[:, 1] - 1.8) < 0.05
order = np.argsort(cen[sel, 0])
xs, vs, ts = cen[sel, 0][order], V[sel][order], Tf[sel][order]
for xp in [0.5, 1.0, 2.0]:
    i = np.argmin(abs(xs - xp)); print(f"3D y=1.8 x={xp}: v={vs[i]:.3f} m/s T={ts[i]:.2f} C")
p2, polys2, F2 = surf("height11")
c2 = np.array([np.mean(p2[p], axis=0) for p in polys2]); T2 = F2["TMean"][:, 0] - 273.15
m = (c2[:, 0] > 2) & (c2[:, 0] < 4)
print("3D room ref T (1.1m, x 2-4m): %.2f C" % T2[m].mean())
np.savetxt(os.path.join(out, "3d_centerline_floor.csv"), np.c_[xs, vs, ts], delimiter=",",
           header="x_m,v_0.1m_mps,T_0.1m_C", comments="", fmt="%.3f")
