#!/bin/bash
# 会議室の換気（定常）を1ケース計算する
# 使い方: bash run_case.sh <ケース名> <作業フォルダ>     例: bash run_case.sh A_far work/A_far
#   環境変数: NP（並列数, 既定4） ITERS（反復回数, 既定4000） TS（暖房の吹出し温度℃）
set -e -o pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=$1; WORK=$2
rm -rf "$WORK"; mkdir -p "$WORK"
python3 "$HERE/scripts/make_case.py" "$NAME" "$WORK"
NP=${NP:-4}
IMG=opencfd/openfoam-run:2412
foam() { docker run --rm -v "$(cd "$WORK" && pwd)":/case -w /case --entrypoint /bin/bash $IMG -lc "source /usr/lib/openfoam/openfoam2412/etc/bashrc; $1"; }
# 格子：箱の部屋から人の箱を抜き、給気口・排気口・窓の面を分ける
foam 'blockMesh > log.blockMesh 2>&1
  topoSet -dict system/topoSetDict.people > log.topoSet.people 2>&1
  subsetMesh -overwrite keep > log.subsetMesh 2>&1
  topoSet > log.topoSet 2>&1
  createPatch -overwrite > log.createPatch 2>&1
  checkMesh > log.checkMesh 2>&1
  grep -q "FATAL" log.* && exit 1
  rm -rf 0; cp -r 0.orig 0; postProcess -func writeCellCentres -time 0 > log.cellCentres0 2>&1'
if grep -q SUPPLY_U_LIST "$WORK/0/U"; then python3 "$HERE/scripts/set_diffuser_u.py" "$WORK"; fi
rm -f "$WORK"/0/C "$WORK"/0/Cx "$WORK"/0/Cy "$WORK"/0/Cz "$WORK"/0/V
if [ "$NP" = 1 ]; then
  RUN="buoyantSimpleFoam > log.buoyantSimpleFoam 2>&1"
else
  RUN="decomposePar -force > log.decomposePar 2>&1; mpirun --allow-run-as-root --bind-to none -np $NP buoyantSimpleFoam -parallel > log.buoyantSimpleFoam 2>&1; reconstructPar -latestTime > log.reconstructPar 2>&1; rm -rf processor*"
fi
ITERS=${ITERS:-4000}
if [ -f "$WORK/constant/radiationProperties.on" ]; then
  # 放射ありは2段階：500回目までは放射なしで流れを作り、そこから放射を入れて続ける
  sed -i "s/^endTime .*/endTime         500;/; s/^writeInterval .*/writeInterval   500;/" "$WORK/system/controlDict"
  foam "export FOAM_SIGFPE=false; $RUN"
  mv "$WORK/log.buoyantSimpleFoam" "$WORK/log.buoyantSimpleFoam.stage1"
  mv "$WORK/constant/radiationProperties.on" "$WORK/constant/radiationProperties"
  sed -i "s/qr none;/qr qr;/g" "$WORK/500/T"
  cp "$WORK/0.orig/IDefault" "$WORK/0.orig/qr" "$WORK/500/"
  sed -i "s/^endTime .*/endTime         $ITERS;/; s/^writeInterval .*/writeInterval   $ITERS;/" "$WORK/system/controlDict"
fi
foam "export FOAM_SIGFPE=false; $RUN
  postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1
  postProcess -func writeCellVolumes -latestTime > log.cellVolumes 2>&1"
