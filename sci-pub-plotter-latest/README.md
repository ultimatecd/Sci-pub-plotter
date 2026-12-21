# sci-pub-plotter

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)
![Audit](https://img.shields.io/badge/Figure%20Audit-5%2F5%20PASS-2F855A.svg)

将科研原始表格（CSV / TSV / Excel）或粗糙默认图表转化为符合顶刊排版与统计规范的出版级配图（600 DPI PNG + 可编辑 TrueType 矢量 PDF / SVG），并自动完成统计方法检验与成图合规审计。

## 前后效果对比

![默认 Matplotlib 与 sci-pub-plotter 前后对比](demo_outputs/demo_before_vs_after.png)

> 示例数据 `assets/demo_experiment.csv` 为合成演示数据（4 组，每组 n=14，含非正态偏态组），仅用于展示流程与统计分支效果，不代表真实湿实验结果。

### 趋势误差带模式（`--mode trend`）

<img src="demo_outputs/after_trend_pub.png" alt="多曲线趋势误差带示例" width="440">

## 对比指标一览（目标：`nature_single`）

| 审计维度 | 默认 Matplotlib（Before） | sci-pub-plotter（After） |
| :--- | :--- | :--- |
| 综合审计状态 | FAIL（3 FAIL） | PASS（5/5 PASS） |
| 分辨率 | 100 DPI | 600 DPI |
| 物理宽度 | 162.6 mm（偏离 89 mm） | 89.0 mm（误差 0.0 mm） |
| 分布呈现 | 仅柱状均值 ± 误差棒，遮蔽原始点与异常值 | 箱线图 + 原始散点抖动 + 均值菱形 |
| 统计检验 | 无自动前提核验 | Shapiro-Wilk + Levene + Holm-Bonferroni（自动分流 `Student t` / `Welch t` / `Mann-Whitney U`） |
| 矢量输出 | 无 | 嵌入可编辑 TrueType（Type 42）字体的 PDF + SVG |

## 目录结构

```text
sci-pub-plotter/
├── LICENSE                     # MIT 开源协议
├── .gitignore
├── README.md
├── SKILL.md                    # Skill 规范与工作流说明
├── requirements.txt
├── references/
│   └── journal_specs.json      # 8 套期刊预设与 3 套色盲友好配色（v2.1.0）
├── scripts/
│   ├── stat_selector.py        # 统计前提核查与自动检验（含 IQR 异常值提示）
│   ├── pub_plotter.py          # 出版级绘图 CLI（group / trend 双模式）
│   └── figure_auditor.py       # 成图自动化审计（DPI / 物理宽度 / 裁切 / 字体 / 统计溯源）
├── assets/
│   ├── demo_experiment.csv     # 组间对比演示数据（56 行，合成数据）
│   ├── demo_trend.csv          # 趋势循环演示数据（105 行，合成数据）
│   └── run_demo_compare.py     # 一键复现对比图与审计报告
└── demo_outputs/               # 预生成的对比图、PDF/SVG、统计与审计 JSON
```

## 支持的期刊预设

`references/journal_specs.json` 内置以下 8 个预设键名：`nature_single`、`nature_double`、`science_single`、`science_double`、`cell_single`、`ieee_single`、`ieee_double`、`acs_single`，配合色盲友好配色（默认 `okabe_ito`，另含 `tol_muted`、`npg_clean`）。

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

核心依赖：`numpy>=1.21`、`pandas>=1.3`、`scipy>=1.7`、`matplotlib>=3.5`、`pillow>=9.0`、`openpyxl>=3.0`（用于 `.xlsx` 读取）。

### 2. 一键复现对比演示与审计

```bash
python assets/run_demo_compare.py
```

运行后将在 `demo_outputs/` 生成前后对比海报 `demo_before_vs_after.png`、出版级组间对比图 `after_nature_pub.{png,pdf,svg}`、趋势图 `after_trend_pub.{png,pdf,svg}`、统计报告与审计报告 `audit_comparison.json`。

### 3. 命令行调用示例

组间对比（`--mode group`，支持 CSV / TSV / Excel；Excel 可加 `--sheet 工作表名`）：

```bash
python scripts/pub_plotter.py \
  --input assets/demo_experiment.csv \
  --mode group \
  --group-col Treatment \
  --value-col Strength_MPa \
  --ylabel "Compressive strength (MPa)" \
  --control Control \
  --journal nature_single \
  --out-prefix demo_outputs/my_group_fig
```

多曲线趋势误差带（`--mode trend`）：

```bash
python scripts/pub_plotter.py \
  --input assets/demo_trend.csv \
  --mode trend \
  --x-col Cycle \
  --group-col Method \
  --value-col Retention_Pct \
  --xlabel "Cycle number" \
  --ylabel "Capacity retention (%)" \
  --journal ieee_single \
  --out-prefix demo_outputs/my_trend_fig
```

成图合规审计：

```bash
python scripts/figure_auditor.py \
  --png demo_outputs/my_group_fig.png \
  --pdf demo_outputs/my_group_fig.pdf \
  --stats demo_outputs/my_group_fig_stats.json \
  --journal nature_single
```

## 原创说明与局限性

* **原创与参考规范**：脚本与模板为原创编写，配色方案参考 Okabe & Ito 色盲友好色板，版式参数参考各期刊公开作者投稿指南。
* **统计与数据说明**：检测到 IQR 异常值时仅做标记与提醒，**不会静默删除任何数据点**；请务必结合实验记录人工复核。当前示例 CSV 为合成数据。
* **适用局限**：目前预设覆盖常规组间对比与多曲线趋势误差带两类高频场景，复杂多子图拼接、热图/生存曲线及双变量回归需在导出矢量 PDF/SVG 后按需扩展。

## 开源协议

本项目基于 [MIT License](LICENSE.md) 开源。
