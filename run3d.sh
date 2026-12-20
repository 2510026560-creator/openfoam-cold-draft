#!/bin/bash
# 3次元（snappyHexMeshでメッシュを作る）版
# 使い方: bash run3d.sh <作業フォルダ> <窓の表面温度[K]> <暖房機の面の温度[K]>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$1; TWIN=$2; THEAT=$3
rm -rf "$WORK"; cp -r "$HERE/case3d" "$WORK"
sed -i "s/WINDOW_T/$TWIN/; s/HEATER_T/$THEAT/" "$WORK/0/T"
NP=${NP:-4}; sed -i "s/NPROC/$NP/" "$WORK/system/decomposeParDict"
python3 "$HERE/scripts/make_room_stl.py" "$WORK/constant/triSurface"
docker run --rm -e NP=$NP -e MESH_ONLY=${MESH_ONLY:-0} -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash \
  opencfd/openfoam-run:2412 -lc '
  source /usr/lib/openfoam/openfoam2412/etc/bashrc
  set -e
  blockMesh > log.blockMesh 2>&1
  surfaceFeatureExtract > log.surfaceFeatureExtract 2>&1
  snappyHexMesh -overwrite > log.snappyHexMesh 2>&1
  checkMesh > log.checkMesh 2>&1 || true
  if [ "${MESH_ONLY:-0}" = "1" ]; then exit 0; fi
  decomposePar > log.decomposePar 2>&1
  # 記事の結果は、GAMGのまま t=0 から回し、FOAM_SIGFPE=false で浮動小数点エラーの検出を外した設定で出した。
  # （2次元版と同じ「最初の2秒だけPCG」の方法は、3次元では t=2.2秒で止まった）
  # 外した分、ログの残差とNaNの有無は目で確認している。
  export FOAM_SIGFPE=false
  mpirun --allow-run-as-root -x FOAM_SIGFPE -np ${NP:-4} buoyantPimpleFoam -parallel > log.buoyantPimpleFoam 2>&1
  reconstructPar > log.reconstructPar 2>&1
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  rm -rf processor*
'
