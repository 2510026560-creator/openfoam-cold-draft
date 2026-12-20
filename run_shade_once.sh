#!/bin/bash
# カーテン・ハニカムありの計算（放射あり・外気温0℃・2次元、1コア）。途中で止めずに0〜1000秒を1回で計算する
# 使い方: bash run_shade_once.sh <ひな形(case_curtain|case_honeycomb)> <作業フォルダ> <窓の等価熱伝達率h> <暖房の熱流束[W/m²]> [カーテン下端 上端]
#   暖房の熱流束は、先に同じケースを400秒まで回して250〜400秒の窓・外壁からの熱損失と釣り合わせた値（scripts/balance_heater_q.py）
#   （400秒で一度止めて書き換えてから再開すると、再開直後に発散したため、最初からその値で回す）
# 0〜20秒は圧力をPCG・クーラン数1、20秒からGAMG・クーラン数 MAXCO（既定5）に計算中に切り替える。
# 終わりの時刻 END（既定1000秒）、平均の開始 TSTART（既定600秒）
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
TPL=$1; WORK=$2; H=$3; Q=$4; Y0=${5:-}; Y1=${6:-}; MAXCO=${MAXCO:-5}; END=${END:-1000}; TSTART=${TSTART:-600}
rm -rf "$WORK"; cp -r "$HERE/$TPL" "$WORK"
[ -n "$Y0" ] && sed -i "s/CURT_Y0/$Y0/; s/CURT_Y1/$Y1/" "$WORK/system/topoSetDict"
sed -i "s/WINDOW_H/$H/; s/HEATER_Q/$Q/" "$WORK/0/T"
CD="$WORK/system/controlDict"
sed -i "s/timeStart       900;/timeStart       $TSTART;/; s/^endTime .*/endTime         $END;/; s/^writeInterval .*/writeInterval   $((END/2));/; s/^maxCo .*/maxCo           1;/" "$CD"
ABS=$(cd "$WORK" && pwd)
# GAMGの粗い格子で時々出る浮動小数点エラーで止まらないよう FOAM_SIGFPE=false（ログの残差とNaNは確認する）
docker run --rm -e FOAM_SIGFPE=false -v "$ABS":/case -w /case --entrypoint /bin/bash opencfd/openfoam-run:2412 -lc 'source /usr/lib/openfoam/openfoam2412/etc/bashrc; export FOAM_SIGFPE=false
blockMesh > log.blockMesh 2>&1; topoSet > log.topoSet 2>&1; createBaffles -overwrite > log.createBaffles 2>&1; checkMesh > log.checkMesh 2>&1 || true
buoyantPimpleFoam > log.run 2>&1; postProcess -func writeCellCentres -latestTime > log.cellCentres 2>&1' &
PID=$!
while kill -0 $PID 2>/dev/null; do
  t=$(grep -E "^Time =" "$ABS/log.run" 2>/dev/null | tail -1 | awk '{print $3}')
  if [ -n "$t" ] && python3 -c "import sys; sys.exit(0 if float('$t')>20 else 1)"; then
    sed -i 's/p_rgh { solver PCG; preconditioner DIC;/p_rgh { solver GAMG; smoother DICGaussSeidel;/' "$ABS/system/fvSolution"
    sed -i "s/^maxCo .*/maxCo           $MAXCO;/" "$CD"
    break
  fi
  sleep 10
done
wait $PID
