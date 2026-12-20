#!/bin/bash
# Heiselberg (1994) の実験室（7m×3mの断面、端の壁全面が冷たい面）を再現する
# 使い方: bash run_heiselberg.sh <作業フォルダ> <冷たい面の温度[K]> <反対側の壁の温度[K]>
# 例:     bash run_heiselberg.sh heis_dt8 287.15 303.15   (冷たい面14℃、反対側30℃、温度差 約8K)
# OpenFOAM v2412 の公式Dockerイメージ（opencfd/openfoam-run:2412）で動かします
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1; TWIN=$2; THEAT=$3
rm -rf "$WORK"; cp -r "$HERE/case_heiselberg" "$WORK"
sed -i "s/COLD_T/$TWIN/; s/WARM_T/$THEAT/" "$WORK/0/T"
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
  foamDictionary system/controlDict -entry endTime -set $END > /dev/null
  foamDictionary system/controlDict -entry writeInterval -set $WI > /dev/null
  mpirun --allow-run-as-root -np ${NP:-4} buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
  reconstructPar > log.reconstructPar 2>&1
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  rm -rf processor*
'
