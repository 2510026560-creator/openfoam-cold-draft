#!/bin/bash
# 定常計算の結果から、会議の60分を時間を追って計算する
# 使い方: bash run_transient.sh <定常の作業フォルダ> <新しい作業フォルダ>   環境変数 NP, END, SNAP, AVG0
set -e -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$1; WORK=$2; NP=${NP:-1}
python3 "$HERE/scripts/make_transient.py" "$SRC" "$WORK"
sed -i "s/numberOfSubdomains .*/numberOfSubdomains $NP;/" "$WORK/system/decomposeParDict"
if [ "$NP" = 1 ]; then RUN="buoyantPimpleFoam > log.buoyantPimpleFoam 2>&1"
else RUN="decomposePar -force > log.decomposePar 2>&1; mpirun --allow-run-as-root --bind-to none -np $NP buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1; reconstructPar > log.reconstructPar 2>&1; rm -rf processor*"; fi
docker run --rm -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash opencfd/openfoam-run:2412 -lc "
  source /usr/lib/openfoam/openfoam2412/etc/bashrc; export FOAM_SIGFPE=false
  $RUN
  postProcess -func writeCellCentres -time 0 > log.cellCentres 2>&1
  postProcess -func writeCellVolumes -time 0 > log.cellVolumes 2>&1"
