# 結晶塑性解析と表面あれ予測

[解析・評価の定義](docs/README.md) · [研究要旨](docs/abstract/) · [旧計画・要件](docs/archive/)

プロジェクト直下で実行する。初回は `uv sync --frozen` で環境を作る。

## 結果を見る

```bash
uv run python -m tools.UI.run_dashboard
```

Diamondの統合UI（表面の目視分類、極点図、GR/GOS履歴、Taylor因子、ND方向検証）はMac単体で `uv run python -m tools.UI.run_diamond` から起動できる。Polycrystalの空間分布・再計算と全体カタログ更新にはResearchStorageを接続する。
GR/GOSは角度CSVとモデルの要素ID/粒IDを照合し、全要素または上面要素を選択して計算する（State 01が全ゼロまたは欠損なら初期方位を参照）。データの準備状況は `tools.UI.run_readiness_dashboard` にモジュール名を替える。

## データの配置

`inputs/`・`models/`・`outputs/` の直下はそれぞれ `polycrystal_models/` と `diamond_models/` に分ける。[パス設定](src/config/pipeline_paths.py)を参照。

| 保存先 | 内容 |
|---|---|
| `inputs/` | `keywords/`、初期方位 `orientation/`、材料カード `partsmat/` |
| `models/` | LS-DYNA入力デッキ。解析後のd3plotはSuperDyna4に保管 |
| `outputs/diamond_models/`（Mac） | Microの抽出CSV。追加分もここに展開し、目視分類画面から整理する |
| `outputs/polycrystal_models`（HDDへのリンク） | 多結晶の抽出CSV、state別の節点・要素・粒データ、予測分布 |
| `database/`（Mac） | UI用集計、カタログ、メッシュ対応表 |
| `results/` | 図表・レポート |

## 多結晶の抽出CSVを追加する

例は等二軸・seed 1。保存先は `outputs/polycrystal_models/rho_1/rho_1_seed1/`。
座標・方位・すべりをそれぞれ `coords/rawdata/`、`angles/rawdata/`、`shear_strains/rawdata/` にケース別に置く。
同階層の `eps_equivalent.csv` は先頭データ行がstate01。新規seedでは初期方位と空間モデルも用意する。

```bash
uv run python -m tools.postprocess.post_main --rho 1 --seed 1 --step all
uv run python -m tools.database.update --catalog
```

- 座標だけなら `--step edge`、方位・すべりへのID付与だけなら `--step ids` を使う。
- GOSやTaylor因子などが必要なら、集計前に[追加計算](docs/README.md)を行う。
- 後処理済みなら2行目だけでよい。`--force` は集計だけを再計算する。元CSVを差し替えた場合は該当する後処理もやり直す。
- `results/pending_outputs/` が残っている場合は、新規の予測・帯域計算前に `uv run python -m tools.database.migrate_outputs` でHDDへ移す。照合後に一時保管分が削除される。

## モデル作成と抽出

**多結晶**では初期方位CSVを準備し、[merge_all.py](tools/preprocess/merge_all.py) の `RHO`・`SEED` を対象に合わせる。

```bash
uv run python -m tools.preprocess.partset --seed 1
uv run python -m tools.preprocess.make_partsmat --seed 1
uv run python -m tools.preprocess.merge_all
uv run python -m tools.mapping.export_spatial_model --seed 1
```

**Diamond**で既存の方位CSV・キーワードを使う場合は次を実行する。方位生成にはMATLABとMTEXが必要。

```bash
uv run python -m tools.preprocess.run_diamond_preprocess --steps materials merge --no-prepare-keywords --reuse-existing
```

SuperDyna4では下表のフォルダの中身を配置先へコピーし、LS-PrePostのパスとUMATの履歴番号を確認する。

| スクリプト | 配置先から見たd3plot |
|---|---|
| [多結晶](tools/superdyna4/polycrystal_extractprocess/) | `{case}/run/d3plot` |
| [Diamond](tools/superdyna4/diamond_extractprocess/) | `seed_N/deg_D/{texture}/run/d3plot`（配置先は `rho_*` 直下） |

必要な項目だけ `python extract_surface_coords.py`、`python extract_angles.py`、`python extract_shear_strain.py` で抽出する。

Diamondでは座標のみ上面節点、Euler角・累積せん断ひずみは全ソリッド要素を抽出する。旧版の上面限定CSVは再実行時に自動で再抽出し、成功時に置換する。再圧縮は `zip_csv_python.bat` または `zip_csv.bat` を使用する（既存ZIPとの照合により旧ZIPを更新）。
