"""T ファイルの heater の熱流束 q を一定値に書き換える
使い方: python3 set_heater_q.py <Tファイル> <q[W/m²]>"""
import sys, re
p, q = sys.argv[1], sys.argv[2]
s = open(p).read()
i = s.index("boundaryField"); i = s.index("heater", i)
j = s.index("\n    }", i)
block = re.sub(r"q\s+table[^;]*;|q\s+constant\s+[^;]+;", f"q constant {q};", s[i:j], count=1, flags=re.S)
block = re.sub(r"qCoeffs\s*\{[^}]*\}", "", block, flags=re.S)
open(p, "w").write(s[:i] + block + s[j:])
