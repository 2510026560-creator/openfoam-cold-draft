"""カーテンあり計算用の blockMeshDict を作る（2次元断面、奥行き6m×天井高2.7m）
カーテンは窓から0.10mの位置（x=0.10）。そこに格子の線が来るよう x を 0〜0.1 と 0.1〜6 に分ける。
y は 0, 0.02(床との隙間), 0.5, 0.6(窓の下端), 2.4(窓の上端), 2.5(カーテンレール), 2.7(天井) で分ける。
使い方: python3 make_curtain_mesh.py <出力するblockMeshDictのパス>
"""
import sys
X = [0.0, 0.1, 6.0]
Y = [0.0, 0.02, 0.5, 0.6, 2.4, 2.5, 2.7]
Z = [0.0, 0.1]
nx = [16, 190]
gx = ["((0.5 0.5 4) (0.5 0.5 0.25))", "((0.05 0.25 12) (0.9 0.5 1) (0.05 0.25 0.05))"]
ny = [6, 30, 8, 60, 6, 14]
gy = ["4", "3", "1", "1", "1", "0.15"]
def v(i, j, k): return k * len(X) * len(Y) + j * len(X) + i
L = ["FoamFile { version 2.0; format ascii; class dictionary; object blockMeshDict; }",
     "// make_curtain_mesh.py で作成。カーテン位置 x=0.10 に格子の線がある", "scale 1;", "vertices", "("]
for k, z in enumerate(Z):
    for j, y in enumerate(Y):
        for i, x in enumerate(X):
            L.append(f"    ({x} {y} {z})   // {v(i,j,k)}")
L += [");", "blocks", "("]
for j in range(len(Y) - 1):
    for i in range(len(X) - 1):
        h = [v(i,j,0), v(i+1,j,0), v(i+1,j+1,0), v(i,j+1,0), v(i,j,1), v(i+1,j,1), v(i+1,j+1,1), v(i,j+1,1)]
        L.append(f"    hex ({' '.join(map(str,h))}) ({nx[i]} {ny[j]} 1) simpleGrading ({gx[i]} {gy[j]} 1)")
L += [");", "boundary", "("]
def fx(i, j):  # x = X[i] の面（ブロック j）
    return f"({v(i,j,0)} {v(i,j,1)} {v(i,j+1,1)} {v(i,j+1,0)})"
def fy(i, j):  # y = Y[j] の面（ブロック i）
    return f"({v(i,j,0)} {v(i+1,j,0)} {v(i+1,j,1)} {v(i,j,1)})"
pat = {
    "window":       [fx(0, 3)],
    "exteriorWall": [fx(0, j) for j in (0, 1, 2, 4, 5)],
    "heater":       [fx(2, j) for j in (0, 1, 2)],
    "interiorWall": [fx(2, j) for j in (3, 4, 5)],
    "floor":        [fy(i, 0) for i in (0, 1)],
    "ceiling":      [fy(i, 6) for i in (0, 1)],
}
for name, faces in pat.items():
    L.append(f"    {name} {{ type wall; faces ({' '.join(faces)}); }}")
fb = []
for j in range(len(Y) - 1):
    for i in range(len(X) - 1):
        fb.append(f"({v(i,j,0)} {v(i,j+1,0)} {v(i+1,j+1,0)} {v(i+1,j,0)})")
        fb.append(f"({v(i,j,1)} {v(i+1,j,1)} {v(i+1,j+1,1)} {v(i,j+1,1)})")
L.append(f"    frontAndBack {{ type empty; faces ({' '.join(fb)}); }}")
L += [");"]
open(sys.argv[1], "w").write("\n".join(L) + "\n")
