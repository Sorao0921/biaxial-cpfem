# 多結晶の解析・評価

[実行手順に戻る](../README.md)

## 追加計算

端部除去・ID付与後、必要な項目を計算してから集計を更新する。例は等二軸・seed 1。

| 目的 | 実行方法 |
|---|---|
| GOS・粒回転 | MATLABでMTEXを初期化し、[grain_orientation_metrics.m](../tools/postprocess/grain_orientation_metrics.m) のrho・seed・stateを指定して実行 |
| Taylor因子 | `uv run python -m tools.postprocess.calculate_taylor --rho 1 --seed 1` |
| すべり活動 | `uv run python -m tools.postprocess.calculate_slip_activity --rho 1 --seed 1` |
| 高さの帯域分析（全対象） | `uv run python -m tools.postprocess.analyze_graph_spectra --resume --skip-mode-coefficients` |
| 物理量の寄与 | `uv run python -m tools.theme1.estimate_contributions` |
| 谷の起点予測 | `uv run python -m tools.theme2.compare_valley_onset --rho 1 --seed 1 --texture brass --sd 2` |

## 入力と集計

- 初期方位はBunge角3列（rad）、ヘッダーなし、1行1粒。行順はpart IDに対応する。標準の方位分散は2・4・6・8・10°。
- 現行の抽出設定はHV103〜114が12系の累積絶対すべり、HV115が総量、HV201〜203が方位。絶対値から符号は復元できない。解析に使ったUMATと履歴出力設定を照合する。
- Sa・Sq・Szは中央113×113点の最小二乗平面からの鉛直残差を使い、µmで表示する。粒別方位指標は要素数が正の粒を等重みで集計し、母標準偏差を使う。

## 谷・山の起点評価

[予測](../src/theme2/valley_onset.py)には初期方位・初期メッシュ・指定負荷を使う。CPFEMのstate02は比較基準であり、起点の発生時刻は特定できない。

| 比較 | 調べる効果 |
|---|---|
| `self_nd` → `nd_contrast` | 自粒の板厚方向の収縮傾向に周囲との差Dを加える効果 |
| `nd_contrast` → `d_q` | 粒界でのテンソル不適合Qによる拘束の効果 |
| `equilibrium_diagonal` → `equilibrium` | 3次元平衡計算に固有せん断を含める効果 |

state02比較の既定値は指定相当ひずみ0.01、m＝0.05、ばらつき保持率0.75、ポアソン比0.3。D＋QはQ拘束1、表面伝達結合0。

1. [実測起点](../src/theme2/valley_bottom.py)は傾斜除去・平滑化した高さ場から検出する。局所的な落ち込みがRMSの0.5倍を超える谷で、最深部の突出度が高さ全幅の5%を超える候補を採る。解析範囲端の候補は除外する。
2. 予測では粒ごとの局所的な低さが予測場自身のRMSの0.5倍を超えた粒を選ぶ。実測起点を含む粒が一つでも選ばれれば捕捉とし、粒界上でも1回だけ数える。
3. **起点捕捉率**は捕捉数÷全起点数、**予測面積率**は選択粒の初期露出面積÷評価可能粒の初期露出面積。**捕捉効率**は捕捉率÷面積率。分母がゼロなら未定義とする。粒分類のF1とは区別する。

[D＋Qの追跡](../src/dashboard/dq_origins.py)では指定相当ひずみ0.00901で予測領域を固定する。state02〜12を追い、過去の全起点から初期代表粒径の半分より離れた起点を追加する。山は高さの符号を反転して評価する。
