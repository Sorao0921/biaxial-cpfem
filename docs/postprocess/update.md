# 解析データの追加と再集計

プロジェクト直下で実行する。SuperDyna4 に d3plot を保持し、Mac の `outputs` は ResearchStorage 内の同名ディレクトリへのリンクとする。HDD を外す前に書き込みを終了する。

## 初回のみ

`results/pending_outputs` がある場合は、新しい予測や帯域計算を開始する前に次を実行する。HDD の既存ファイルと内容が違えば上書きせずに停止する。全ファイルのバイト照合後に一時保管分を削除する。

```bash
.venv/bin/python -m tools.database.migrate_outputs
```

## 新しい抽出CSVが届いたとき

1. `outputs/rho_1/rho_1_seed1/` 等の `coords/rawdata`、`angles/rawdata`、`shear_strains/rawdata` にケース別の抽出CSVを追加する。同じ階層の `eps_equivalent.csv` は先頭データ行が state01 の対応表。新規seedでは空間モデルと初期方位も用意する。
2. 対象の負荷比とseedを指定して端部除去・ID付与を実行する。以下は等二軸・seed1の例。
3. GOS・粒回転が必要なら、MATLABでMTEXを初期化し、`tools/postprocess/grain_orientation_metrics.m` の rho、seed、対象stateを合わせて実行する。
4. 必要な物理量・モデルを計算し、最後に集計とカタログを更新する。

```bash
.venv/bin/python -m tools.postprocess.post_main --rho 1 --seed 1 --step all
# ここで上記のMTEX処理を実行
.venv/bin/python -m tools.postprocess.calculate_taylor --rho 1 --seed 1
.venv/bin/python -m tools.postprocess.calculate_slip_activity --rho 1 --seed 1
.venv/bin/python -m tools.postprocess.analyze_graph_spectra --resume --skip-mode-coefficients
.venv/bin/python -m tools.database.update --catalog
```

既に2.5次データまで揃っている場合は最後のコマンドでよい。予測は必要なモデルの `tools/theme1`・`tools/theme2` のCLIを先に実行する。例として `.venv/bin/python -m tools.theme2.compare_initial_models --rho 1 --seed 1` を使用できる。モデルごとに実行済みのケース数は異なる。更新コマンドはモデルを学習・実行しない。

## 保存先と再計算の範囲

- HDD の `outputs/rho_*/rho_*_seed*/` に抽出値と端部除去、ID付与、粒別方位指標、Taylor factor、すべり活動を保存する。`outputs/predictions/` に予測分布・モデルごとの評価原票、`outputs/graph_spectra/` に粒別信号と再開用情報を保存する。
- Mac の `database/roughness/` に中央113×113点の最小二乗平面からの鉛直残差によるSa・Sq・Sz（µm）、相当ひずみ、帯域集計を保存する。帯域CSVは再開処理でも使用する。`database/crystallography/` は要素数が正の粒を等重みで平均し、母標準偏差を計算する。
- `database/mechanism/` と `database/prediction/` は集計済みの評価CSVをParquetに変換したもの。`database/catalog/` はSQLiteカタログ、`database/spatial_model/` は共通のメッシュ対応表。図表は `results/` に保存する。
- `tools.database.update` は標準sd（2、4、6、8、10°）についてファイル名・サイズ・更新時刻を比較する。未処理の生座標で中央領域を代用しない。帯域の過去集計は元の対象条件を維持する。計算式を変更した場合は `--force` を付ける。これは集計のみを再計算する。元CSVの差し替えでは上流の端部除去やMTEX、帯域計算の既存結果も別途再生成する。
- `.venv/bin/python tools/UI/run_dashboard.py` で起動し「集計データ」を選ぶ。HDDを外した状態では保存済み集計を利用できる。空間分布、再計算、カタログ更新にはHDDを接続する。
