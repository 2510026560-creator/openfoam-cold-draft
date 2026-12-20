"""ハニカムブラインドあり計算用の blockMeshDict を作る（2次元断面、奥行き6m×天井高2.7m）
ハニカムは窓から0.05m（x=0.05）、窓枠の内側に納まる。窓枠（上枠・下枠）は y=0.6 と y=2.4 の x=0〜0.05 の板で表す。
ハニカムの上端・下端と窓枠のあいだに 7.5mm の隙間（両側の隙間を2次元に置き換えたもの）。
使い方: python3 make_honeycomb_mesh.py <出力するblockMeshDictのパス>
"""
import sys
X = [0.0, 0.05, 6.0]
Y = [0.0, 0.6, 0.6075, 2.3925, 2.4, 2.7]
Z = [0.0, 0.1]
nx = [12, 190]
gx = ["((0.5 0.5 3) (0.5 0.5 0.3333))", "((0.05 0.25 12) (0.9 0.5 1) (0.05 0.25 0.05))"]
ny = [40, 3, 70, 3, 20]
gy = ["((0.3 0.35 6) (0.4 0.4 1) (0.3 0.25 0.1))", "1", "((0.1 0.2 10) (0.8 0.6 1) (0.1 0.2 0.1))", "1", "((0.5 0.6 6) (0.5 0.4 0.08))"]
def v(i, j, k): return k * len(X) * len(Y) + j * len(X) + i
L = ["FoamFile { version 2.0; format ascii; class dictionary; object blockMeshDict; }",
     "// make_honeycomb_mesh.py で作成", "scale 1;", "vertices", "("]
for k, z in enumerate(Z):
    for j, y in enumerate(Y):
        for i, x in enumerate(X):
            L.append(f"    ({x} {y} {z})")
L += [");", "blocks", "("]
for j in range(len(Y) - 1):
    for i in range(len(X) - 1):
        h = [v(i,j,0), v(i+1,j,0), v(i+1,j+1,0), v(i,j+1,0), v(i,j,1), v(i+1,j,1), v(i+1,j+1,1), v(i,j+1,1)]
        L.append(f"    hex ({' '.join(map(str,h))}) ({nx[i]} {ny[j]} 1) simpleGrading ({gx[i]} {gy[j]} 1)")
L += [");", "boundary", "("]
def fx(i, j): return f"({v(i,j,0)} {v(i,j,1)} {v(i,j+1,1)} {v(i,j+1,0)})"
def fy(i, j): return f"({v(i,j,0)} {v(i+1,j,0)} {v(i+1,j,1)} {v(i,j,1)})"
nyb = len(Y) - 1
pat = {
    "window":       [fx(0, j) for j in (1, 2, 3)],
    "exteriorWall": [fx(0, j) for j in (0, 4)],
    "heater":       [fx(2, 0)],
    "interiorWall": [fx(2, j) for j in (1, 2, 3, 4)],
    "floor":        [fy(i, 0) for i in (0, 1)],
    "ceiling":      [fy(i, nyb) for i in (0, 1)],
}
for name, faces in pat.items():
    L.append(f"    {name} {{ type wall; faces ({' '.join(faces)}); }}")
fb = []
for j in range(nyb):
    for i in range(len(X) - 1):
        fb.append(f"({v(i,j,0)} {v(i,j+1,0)} {v(i+1,j+1,0)} {v(i+1,j,0)})")
        fb.append(f"({v(i,j,1)} {v(i+1,j,1)} {v(i+1,j+1,1)} {v(i,j+1,1)})")
L.append(f"    frontAndBack {{ type empty; faces ({' '.join(fb)}); }}")
L += [");"]
open(sys.argv[1], "w").write("\n".join(L) + "\n")
