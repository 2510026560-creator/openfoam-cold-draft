#!/bin/bash
# 放射あり・外気温0℃・熱貫流率から窓の温度を計算する版（2次元）
# 使い方: bash run_rad.sh <作業フォルダ> <窓の等価熱伝達率h[W/m²K]> <暖房面の熱流束[W/m²]>
# 例:     bash run_rad.sh rad_single 17.6 320   (単板 U=6.0)
#         bash run_rad.sh rad_double 4.26 175   (複層 U=2.9)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1; H=$2; Q=$3
rm -rf "$WORK"; cp -r "$HERE/case_rad" "$WORK"
sed -i "s/WINDOW_H/$H/; s/HEATER_Q/$Q/" "$WORK/0/T"
NP=${NP:-4}; sed -i "s/NPROC/$NP/" "$WORK/system/decomposeParDict"
docker run --rm -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash opencfd/openfoam-run:2412 -lc '
  source /usr/lib/openfoam/openfoam2412/etc/bashrc
  blockMesh > log.blockMesh 2>&1
  decomposePar > log.decomposePar 2>&1
  mpirun --allow-run-as-root -np '$NP' buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
  reconstructPar > log.reconstructPar 2>&1
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  rm -rf processor*
'
