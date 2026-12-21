# sci-pub-plotter

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)
![Version](https://img.shields.io/badge/Version-4.0.0-0F766E.svg)

将科研原始表格（CSV / TSV / `.xlsx`）转化为符合顶刊排版与统计规范的出版级配图（600 DPI PNG + 可编辑 TrueType 矢量 PDF / SVG），同步输出一致的统计检验报告（含效应量与 95% CI）、英文图注模板与版式合规快检。

## 前后效果对比

![默认 Matplotlib 与 sci-pub-plotter v4 前后对比](demo_outputs/demo_before_vs_after.png)

> 示例数据 `assets/demo_experiment.csv` 为合成演示数据（4 组，每组 n=14，含偏态与离群点），仅用于展示流程、诊断提示与版式效果，不代表真实湿实验结果。

### 趋势误差带模式（`--mode trend`）

<img src="demo_outputs/after_trend_pub.png" alt="多曲线趋势误差带示例" width="440">

## 核心升级与对比指标（目标：`nature_single`）

| 维度 | 默认 Matplotlib（Before） | sci-pub-plotter v4（After） |
| :--- | :--- | :--- |
| 分辨率 | 100 DPI（FAIL） | 600 DPI（PASS） |
| 物理尺寸 | 162.6 mm（偏离 89 mm，FAIL） | 89.0 mm × 68.0 mm（delta 0.02 mm，<= 0.5 mm 容差，PASS） |
| 矢量与字体 | 无 PDF（FAIL） | 严格校验嵌入 `/TrueType` + `/FontFile2` 且无 `/Type3` 的 PDF + SVG（PASS） |
| 统计推断 | 无 | 全图统一检验族（默认两尾 **Welch t**，支持 `--test mwu` / `--test permutation`）+ Holm-Bonferroni + **Hedges' g / rank-biserial 与 95% CI**（效应量 CI 为 1,500 次百分位 bootstrap） |
| 诊断与守卫 | 无 | Shapiro-Wilk / Levene 仅作描述性诊断提示（不作条件切换开关）；自动拦截零方差常数组、单组与 `n < 2`；`n < 3` 时给出可靠性警告 |
| 溯源与复核 | 无 | 绑定 `data_fingerprint` 与文件名；存在非正态/IQR 离群点时如实输出 `WARN` 人工复核提示，并附英文图注/方法学句子模板 |

## 目录结构

```text
sci-pub-plotter/
├── LICENSE                     # MIT 开源协议
├── .gitignore
├── README.md
├── SKILL.md                    # Agent Skill 规范与工作流说明
├── requirements.txt
├── references/
│   └── journal_specs.json      # 8 套期刊预设（含 max_height_mm 与官方指南 URL）与 3 套色盲友好配色
├── scripts/
│   ├── stat_selector.py        # 一致统计引擎、效应量/95% CI、退化守卫与英文图注模板
│   ├── pub_plotter.py          # 出版级绘图 CLI（group / trend 双模式，单链路输出绑定统计 JSON）
│   └── figure_auditor.py       # 版式与溯源合规快检（严格拦截 Type 3 字体、±0.5 mm 宽度、指纹校验）
├── assets/
│   ├── demo_experiment.csv     # 组间对比演示数据（合成数据）
│   ├── demo_trend.csv          # 趋势循环演示数据（合成数据）
│   └── run_demo_compare.py     # 一键复现对比图与快检报告
└── demo_outputs/               # 预生成的对比图、PDF/SVG、统计与快检 JSON
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 一键复现前后对比与快检

```bash
python assets/run_demo_compare.py
```

### 3. 命令行调用示例

组间对比（`--mode group`，支持 CSV / TSV / `.xlsx`；可选 `--test welch|mwu|permutation`、`--group-order`、`--color-map`、`--sheet`）：

```bash
python scripts/pub_plotter.py \
  --input assets/demo_experiment.csv \
  --mode group \
  --group-col Treatment \
  --value-col Strength_MPa \
  --ylabel "Compressive strength (MPa)" \
  --control Control \
  --test welch \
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

版式与溯源合规快检：

```bash
python scripts/figure_auditor.py \
  --png demo_outputs/my_group_fig.png \
  --pdf demo_outputs/my_group_fig.pdf \
  --stats demo_outputs/my_group_fig_stats.json \
  --journal nature_single
```

## 原创与辅助声明

本 Skill 为原创作品。编写过程中使用了 Gemini / DeepSeek 辅助生成，完成后已进行审核与测试。

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
