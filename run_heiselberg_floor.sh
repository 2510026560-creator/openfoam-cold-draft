#!/bin/bash
# run_heiselberg.sh の結果（床は断熱）を初期値にして、床を22℃に固定した条件で続きを計算する
# 使い方: bash run_heiselberg_floor.sh <run_heiselberg.shの作業フォルダ> <新しい作業フォルダ>
# 例:     bash run_heiselberg_floor.sh heis_dt8 heis_dt8_floor
# 床を最初から22℃にすると、冷気が温かい床に当たったところで計算が発散したため、この2段階にしている
set -e
SRC=$1; WORK=$2
LAST=$(ls "$SRC" | grep -E '^[0-9.]+$' | sort -g | tail -1)
rm -rf "$WORK"; mkdir "$WORK"
cp -r "$SRC/0" "$SRC/$LAST" "$SRC/constant" "$SRC/system" "$WORK/"
rm -f "$WORK/$LAST/"*Mean "$WORK/$LAST/"*Prime2Mean
python3 - "$WORK" "$LAST" <<'PY'
import re, sys
w, last = sys.argv[1], sys.argv[2]
for p in [f"{w}/{last}/T", f"{w}/0/T"]:
    s = open(p).read()
    s = re.sub(r'(floor\s*\{\s*type\s+)zeroGradient;', r'\1fixedValue; value uniform 295.15;', s, count=1)
    open(p, "w").write(s)
# 時間平均をやり直すため、前の平均の記録を消す
p = f"{w}/{last}/uniform/functionObjects/functionObjectProperties"
out, skip = [], False
for l in open(p).read().split("\n"):
    if l in ("    U", "    T", "    k"): skip = True; continue
    if skip:
        if l == "    }": skip = False
        continue
    out.append(l)
open(p, "w").write("\n".join(out))
PY
# 続きを約20分計算し、後半の約12分を平均する
sed -i 's/timeStart       900;/timeStart       2000;/; s/^endTime         1800;/endTime         2702;/; s/^maxCo           3;/maxCo           2;/' "$WORK/system/controlDict"
docker run --rm -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash opencfd/openfoam-run:2412 -lc '
source /usr/lib/openfoam/openfoam2412/etc/bashrc
decomposePar > log.decomposePar 2>&1
mpirun --allow-run-as-root -np 4 buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
reconstructPar -latestTime > log.reconstructPar 2>&1
postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
rm -rf processor*'
