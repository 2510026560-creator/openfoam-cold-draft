#!/bin/bash
# 使い方: bash run2d.sh <作業フォルダ> <窓の表面温度[K]> <暖房機の面の温度[K]>
# 例:     bash run2d.sh run_single 279.15 318.15  (単板ガラス相当 6℃、暖房機45℃)
#         bash run2d.sh run_double 287.15 305.15  (複層ガラス相当 14℃、暖房機32℃)
# OpenFOAM v2412 の公式Dockerイメージ（opencfd/openfoam-run:2412）で動かします
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1; TWIN=$2; THEAT=$3
rm -rf "$WORK"; cp -r "$HERE/case2d" "$WORK"
sed -i "s/WINDOW_T/$TWIN/; s/HEATER_T/$THEAT/" "$WORK/0/T"
NP=${NP:-4}; sed -i "s/NPROC/$NP/" "$WORK/system/decomposeParDict"
docker run --rm -e NP=$NP -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash \
  opencfd/openfoam-run:2412 -lc '
  source /usr/lib/openfoam/openfoam2412/etc/bashrc
  blockMesh > log.blockMesh 2>&1
  checkMesh > log.checkMesh 2>&1
  decomposePar > log.decomposePar 2>&1
  # 動き出し（最初の2秒）は圧力の解き方をPCGにする
  # （GAMGだと静止状態からの最初の数ステップで、まれに浮動小数点エラーで止まったため）
  cp system/fvSolution system/fvSolution.gamg
  sed -i "s/solver GAMG; smoother DICGaussSeidel;/solver PCG; preconditioner DIC;/" system/fvSolution
  END=$(foamDictionary system/controlDict -entry endTime -value)
  WI=$(foamDictionary system/controlDict -entry writeInterval -value)
  foamDictionary system/controlDict -entry endTime -set 2 > /dev/null
  foamDictionary system/controlDict -entry writeInterval -set 2 > /dev/null
  mpirun --allow-run-as-root -np ${NP:-4} buoyantPimpleFoam -parallel > log.buoyantPimpleFoam.start 2>&1
  cp system/fvSolution.gamg system/fvSolution
  # 最初の2秒ぶんずれるので、終わりも2秒延ばして最後の時刻が書き出されるようにする
  foamDictionary system/controlDict -entry endTime -set $((END+2)) > /dev/null
  foamDictionary system/controlDict -entry writeInterval -set $WI > /dev/null
  mpirun --allow-run-as-root -np ${NP:-4} buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
  reconstructPar > log.reconstructPar 2>&1
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  rm -rf processor*
'
