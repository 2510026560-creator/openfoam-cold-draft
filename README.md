# OpenFOAM で窓際のコールドドラフトを計算する

冬の冷たい窓から下りてくる冷気（コールドドラフト）を、OpenFOAM で計算したケース一式です。建築設備の設計者が、窓の性能、カーテンやブラインド、暖房方式で窓際の冷気と体感がどう変わるかを確かめるために作りました。設定ファイルは Claude（Anthropic の AI）と相談しながら作り、条件の決め方と結果の確認は自分で行っています。

## 前提

| 項目 | 内容 |
|---|---|
| OpenFOAM | v2412（Docker イメージ `opencfd/openfoam-run:2412`） |
| 実行環境 | Docker が動く環境（Linux で確認。Mac でも Docker Desktop で動く想定） |
| 後処理 | Python 3（numpy、scipy、matplotlib）。動画は ffmpeg |
| ソルバー | buoyantPimpleFoam（浮力あり、非定常）、乱流モデル k-ω SST |

各 `run*.sh` は、ひな形のフォルダを作業フォルダにコピーし、Docker の中で OpenFOAM を動かします。作業フォルダ（計算結果）はこのリポジトリには入れていません。

## ケースの一覧

| ケース | 内容 | 実行 | 図・集計 |
|---|---|---|---|
| `case2d` | 2次元。窓の表面温度を固定（単板6℃・複層14℃） | `run2d.sh` | `scripts/plot_cold_draft.py` |
| `case3d` | 3次元。snappyHexMesh で部屋のメッシュを作る | `run3d.sh` | `scripts/plot_3d.py` |
| `case_heiselberg` | Heiselberg (1994) の実験室（7m×3m、端の壁全面が冷たい面）の再現 | `run_heiselberg.sh` → `run_heiselberg_floor.sh` | `scripts/plot_heiselberg.py` |
| `case_rad` | 外気温0℃・熱貫流率から窓の温度を計算、放射あり（単板・複層） | `run_rad.sh` | `scripts/plot_rad.py` |
| `case_curtain` | カーテン3通り（窓と同じ丈、床まで、床まで＋上をふさぐ） | `run_shade_once.sh` | `scripts/plot_rad.py` |
| `case_honeycomb` | ハニカムブラインド（窓枠の内側、上下に隙間） | `run_shade_once.sh` | `scripts/plot_rad.py` |
| `case_heat` | 床暖房とエアコンを同じ熱量で比べる | `run_heat.sh` | `scripts/plot_heat.py` |
| `meeting-room/` | 会議室の換気（給気口・排気口の位置と空気齢・CO2）。別の部屋なので、フォルダの中に一式をまとめています | `meeting-room/run_case.sh` → `run_transient.sh` | `meeting-room/scripts/analyze.py` |

時間ごとの推移の動画は `scripts/make_animation.py`、単板と複層を並べた動画は `scripts/make_compare_animation.py` で作っています。

## 実行の例

```bash
# 2次元・窓の表面温度固定（単板6℃、暖房面45℃）
bash run2d.sh run_single 279.15 318.15

# 外気温0℃・放射あり（単板：窓の等価熱伝達率17.6、暖房面の熱流束320 W/m²）
bash run_rad.sh rad_single 17.6 320

# カーテン（窓と同じ丈：床上0.5〜2.5m、暖房面の熱流束299.3 W/m²）
MAXCO=3 bash run_shade_once.sh case_curtain curtain_A 17.6 299.3 0.5 2.5

# ハニカムブラインド
END=480 TSTART=300 MAXCO=8 bash run_shade_once.sh case_honeycomb honeycomb 17.6 222

# 床暖房とエアコン（どちらも192 W/m）
NP=2 bash run_heat.sh heat_floor floor 192
NP=2 bash run_heat.sh heat_ac ac 192

# 図と集計
python3 scripts/plot_rad.py images rad "単板ガラス（U=6.0）=rad_single" "複層ガラス（U=2.9）=rad_double"
python3 scripts/plot_heat.py images heat "奥の壁の暖房=rad_single:wall" "床暖房=heat_floor:floor" "エアコン=heat_ac:ac"
```

それぞれのスクリプトの先頭に、引数の意味と例を書いています。

## 主な条件

| 項目 | 値 |
|---|---|
| 部屋 | 奥行き6m、天井高2.7mの断面（3次元は奥行き方向にも広げたもの） |
| 窓 | 床上0.6〜2.4m |
| 窓の熱 | 熱貫流率 U から、室内側の表面熱伝達抵抗 0.11 m²K/W を引いた残りを外側の熱伝達率として与える：h = 1/(1/U − 0.11)。単板 U=6.0 → 17.6、複層 U=2.9 → 4.26 W/m²K |
| 外気温 | 0℃（`case_rad` 以降） |
| 放射 | fvDOM（2次元で16方向）、壁の放射率0.9、ガラス0.84 |
| 暖房 | 窓と反対側の奥の壁の床上0〜0.6m（`case_heat` は床またはエアコン） |
| 快適性 | ISO 7730 の PMV（着衣1.0clo、代謝1.2met、相対湿度40%）と DR（乱れの強さ40%） |

窓の熱貫流率は、板硝子協会の資料にある値（単板ガラス FL3：6.0、一般的な複層ガラス FL3+A12+FL3：2.9 W/m²K）を使いました。どちらもガラス部分の値で、枠は含みません。室内側の表面熱伝達抵抗 0.11 m²K/W は、建築研究所の「壁の熱貫流率の算出方法について」にある値です。外壁の 0.5 W/m²K は、断熱した外壁を想定した仮の値です。

カーテンは `createBaffles` で厚さのない板にし、`thermalBaffle1D` で板を通る熱を1次元で計算しています（厚さ2mm、熱伝導率0.06 W/mK、空気は通さない）。ハニカムは熱抵抗0.2 m²K/W と仮定し、窓の両側の隙間（0.5〜1cm）を、2次元で描けるよう上下7.5mmの隙間に置き換えています。

エアコンは吹出し口を作らず、奥の壁の天井近くの小さな領域に、熱と下向き50°の力を `fvOptions` で与える近似です。

## 結果の例

![](images/rad_comfort.png)

![](images/shade_comfort.png)

![](images/heat_section.png)

集計は `images/*_summary.csv` にあります。

## 正直なメモ（結果を使うときの注意）

- 2次元の計算が中心です。横方向の広がりや、ハニカムの横の隙間はそのままでは表せません
- カーテン・ハニカムでは、時間刻みが小さく計算が遅かったため、ケースによって計算の長さと平均の区間が違います（窓と同じ丈 0〜1000秒、床まで 0〜600秒、ハニカム 0〜480秒）
- 「床まで＋上をふさぐ」カーテンは、カーテンの窓側と部屋側の熱流が釣り合っていません。数字は参考値です
- 床暖房は床の下へ逃げる熱を入れていません（床は断熱扱い）。床や壁の熱容量も入れていないので、暖まるまでの時間の違いは出ません
- エアコンのケースは、計算の終わりでも入る熱（192 W/m）が逃げる熱（184 W/m）より少し多く、わずかに暖まり続けていました
- 計算が途中で発散しないよう、`FOAM_SIGFPE=false` を使ったケースや、計算中に圧力の解き方とクーラン数を切り替えたケースがあります。ログの NaN は確認しています
- Heiselberg (1994) との比較は、測定点そのものではなく、論文の実験式との比較です

## 参考

- 板硝子協会「各種板ガラスの熱貫流率・熱貫流抵抗」（表A）：https://glass-wonderland.jp/cms/wp-content/uploads/2019/05/g06-010.pdf
- 建築研究所「壁の熱貫流率の算出方法について」：https://www.kenken.go.jp/becc/documents/building/calc_WallHeatTransmission_v2.pdf
- OpenFOAM（OpenCFD）：https://www.openfoam.com/
- ISO 7730:2005 Ergonomics of the thermal environment
- P. Heiselberg (1994) Draught risk from cold vertical surfaces, Building and Environment 29(3)
- Churchill, S. W. and Chu, H. H. S. (1975) Correlating equations for laminar and turbulent free convection from a vertical plate

## ライセンス

MIT License（LICENSE を参照）。OpenFOAM 本体は GPL v3 で、このリポジトリには含まれていません。
