"""窓のくぼみ（窓台つき）がある部屋の形を、snappyHexMesh 用のSTLにするスクリプト
x: 窓からの奥行き、y: 部屋の幅、z: 高さ
部屋 5.0m×3.6m×2.7m、窓 幅2.0m×高さ1.8m（床上0.6m〜2.4m）、窓のくぼみ0.12m
使い方: python3 make_room_stl.py <出力フォルダ>
"""
import sys, os
D, W, H = 5.0, 3.6, 2.7          # 奥行き、幅、高さ
y0, y1, z0, z1 = 0.8, 2.8, 0.6, 2.4   # 窓の範囲
R = 0.12                          # くぼみの深さ（ガラスは x=-0.12）
HH = 0.6                          # 暖房機の面の高さ

def quad(a, b, c, d):
    # 4点（外から見て反時計回りではなく、部屋の内側を向く法線にそろえる）
    return [(a, b, c), (a, c, d)]

def write(path, name, tris):
    with open(path, "a") as f:
        f.write(f"solid {name}\n")
        for t in tris:
            f.write("  facet normal 0 0 0\n    outer loop\n")
            for p in t:
                f.write("      vertex %g %g %g\n" % p)
            f.write("    endloop\n  endfacet\n")
        f.write(f"endsolid {name}\n")

out = sys.argv[1]; os.makedirs(out, exist_ok=True)
path = os.path.join(out, "room.stl")
if os.path.exists(path): os.remove(path)
P = lambda x, y, z: (float(x), float(y), float(z))
# 床・天井・奥の壁・左右の壁
write(path, "floor",   quad(P(0,0,0), P(D,0,0), P(D,W,0), P(0,W,0)))
write(path, "ceiling", quad(P(0,0,H), P(0,W,H), P(D,W,H), P(D,0,H)))
write(path, "heater", quad(P(D,0,0), P(D,0,HH), P(D,W,HH), P(D,W,0)))        # 奥の壁の床上0〜0.6m：暖房機の面
write(path, "interiorWall", quad(P(D,0,HH), P(D,0,H), P(D,W,H), P(D,W,HH)))
write(path, "sideWalls", quad(P(0,0,0), P(0,0,H), P(D,0,H), P(D,0,0)) +
                         quad(P(0,W,0), P(D,W,0), P(D,W,H), P(0,W,H)))
# 窓側の外壁（窓の穴を残して4つの長方形）とくぼみの側面・窓台・上枠
ext = []
ext += quad(P(0,0,0), P(0,W,0), P(0,W,z0), P(0,0,z0))      # 窓の下
ext += quad(P(0,0,z1), P(0,W,z1), P(0,W,H), P(0,0,H))      # 窓の上
ext += quad(P(0,0,z0), P(0,y0,z0), P(0,y0,z1), P(0,0,z1))  # 窓の左
ext += quad(P(0,y1,z0), P(0,W,z0), P(0,W,z1), P(0,y1,z1))  # 窓の右
ext += quad(P(-R,y0,z0), P(-R,y1,z0), P(0,y1,z0), P(0,y0,z0))   # 窓台
ext += quad(P(-R,y0,z1), P(0,y0,z1), P(0,y1,z1), P(-R,y1,z1))   # 上枠
ext += quad(P(-R,y0,z0), P(0,y0,z0), P(0,y0,z1), P(-R,y0,z1))   # 左の枠
ext += quad(P(-R,y1,z0), P(-R,y1,z1), P(0,y1,z1), P(0,y1,z0))   # 右の枠
write(path, "exteriorWall", ext)
write(path, "window", quad(P(-R,y0,z0), P(-R,y0,z1), P(-R,y1,z1), P(-R,y1,z0)))
print("wrote", path)
