#!/bin/bash
# 暖房方式の比較（放射あり・外気温0℃・単板ガラス）
# 使い方: bash run_heat.sh <作業フォルダ> <方式 floor|ac> <熱量 W/m>
#   floor : 床全面に熱流束（熱量/6m）
#   ac    : 奥の壁の天井近くに壁掛けエアコン（熱＋下向き斜めの力）
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1; MODE=$2; Q=$3
NP=${NP:-2}
rm -rf "$WORK"; cp -r "$HERE/case_heat" "$WORK"
sed -i "s/WINDOW_H/17.6/; s/HEATER_Q/0/" "$WORK/0/T"
if [ "$MODE" = floor ]; then
  FQ=$(python3 -c "print(round($Q/6,3))"); sed -i "s/FLOOR_Q/$FQ/" "$WORK/0/T"
  rm -f "$WORK/system/fvOptions.ac"
else
  sed -i "s/FLOOR_Q/0/" "$WORK/0/T"
  read QD FX FY < <(python3 -c "import math;F=0.14/10;a=math.radians(50);print(round($Q/10,3),round(-F*math.cos(a),5),round(-F*math.sin(a),5))")
  sed "s/AC_QD/$QD/; s/AC_FX/$FX/; s/AC_FY/$FY/" "$WORK/system/fvOptions.ac" > "$WORK/system/fvOptions"
  rm -f "$WORK/system/fvOptions.ac"
fi
sed -i "s/NPROC/$NP/" "$WORK/system/decomposeParDict"
docker run --rm -e FOAM_SIGFPE=false -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash opencfd/openfoam-run:2412 -lc '
  source /usr/lib/openfoam/openfoam2412/etc/bashrc; export FOAM_SIGFPE=false
  blockMesh > log.blockMesh 2>&1
  [ -f system/fvOptions ] && topoSet > log.topoSet 2>&1
  decomposePar > log.decomposePar 2>&1
  mpirun --allow-run-as-root --bind-to none -np '$NP' buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
  reconstructPar > log.reconstructPar 2>&1
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  rm -rf processor*
'
