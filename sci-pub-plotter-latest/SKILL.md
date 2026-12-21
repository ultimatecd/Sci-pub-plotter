---
name: sci-pub-plotter
version: 0.1.0
description: 将科研原始实验数据(CSV/Excel/TSV)转化为符合顶刊规范(Nature/Science/Cell/IEEE/ACS)的出版级Python图表，并自动完成统计前提检验、色盲友好配色、双格式矢量导出与图表合规体检。当用户提出科研绘图、论文配图、统计显著性标注、期刊栏宽排版、重构默认Matplotlib/Excel丑图或核查图表是否符合投稿规范时触发。
---

# Sci Pub Plotter (科研顶刊出图与自动体检流水线)

将原始科研数据经过「统计前提自动诊断 -> 期刊级确定性出图 -> 物理/视觉自动体检 -> 人工边界复核」四步可验证流水线，输出可直接投稿的高分辨率位图(600 DPI PNG)与字体可编辑矢量图(PDF/SVG)。

## 适用场景与触发条件

- 用户上传 CSV/Excel/TSV 实验数据，需要直接生成符合 Nature、Science、Cell、IEEE 或 ACS 排版标准的论文配图。
- 用户已有粗糙的 Matplotlib/Seaborn/Excel 默认图(如纯柱状图、100 DPI 模糊图、jet 彩虹色阶图)，希望重构并输出前后对比证据。
- 用户需要在图上规范标注显著性星号与校正后 p 值，且希望避免盲目套用 t-test 导致的统计违规。
- 用户需要用自动化脚本检查已有图表是否满足目标期刊的物理栏宽(mm)、DPI、边缘裁切与 TrueType 字体嵌入规范。

## 目录结构与组件说明

- `references/journal_specs.json`: 内置 8 种常见顶刊栏宽预设(Nature/Science/Cell/IEEE/ACS 单双栏精确毫米尺寸、字号层级、线宽)与 3 套色盲友好色板(Okabe-Ito、Paul Tol Muted、NPG Clean)。
- `scripts/stat_selector.py`: 统计前提自动诊断引擎。逐组执行 Shapiro-Wilk 正态性检验、Levene 方差齐性检验及 IQR 离群值标记(严禁静默删点)，自动在 Student t / Welch t / Mann-Whitney U 间切换，并执行 Holm-Bonferroni 多重比较校正。
- `scripts/pub_plotter.py`: 确定性 CLI 绘图引擎。支持分组分布对比(`--mode group`，箱线+原始散点+均值菱形+防重叠显著性支架)与连续趋势误差带(`--mode trend`，均值 +/- SD/SEM 阴影带)，同步导出 600 DPI PNG、TrueType 可编辑字体 PDF(`pdf.fonttype=42`)与 SVG。
- `scripts/figure_auditor.py`: 图表自动「体检器」。量化核查物理宽度(mm)、DPI、边缘像素防裁切、PDF TrueType 字体嵌入与统计日志溯源，输出 PASS/WARN/FAIL 报告。
- `assets/demo_experiment.csv` & `assets/run_demo_compare.py`: 内置含偏态/离群值的测试数据集与一键前后对比基准脚本，用于安装后的零门槛验证。

## 运行环境与依赖

- Python >= 3.8
- 必备包: `numpy`, `pandas`, `scipy`, `matplotlib`, `pillow`

## 标准执行步骤

### Step 1: 盘点输入与快速确认规格

先确认数据路径、分组列(`--group-col`)、数值列(`--value-col`)及带物理单位的坐标轴标签(`--ylabel`)。若用户未指定期刊或色板，默认使用 `nature_single`(89 mm) 与 `okabe_ito` 色板，并在结果中注明，避免反复追问。

### Step 2: 运行统计前提诊断 (禁止硬编码 p 值)

调用 `scripts/stat_selector.py` 检查分布与方差前提，保存 JSON 审计日志:

```bash
python scripts/stat_selector.py   --input your_data.csv   --group-col Treatment   --value-col Strength_MPa   --control Control   --output-json stat_report.json
```

阅读终端输出的 `[!] Manual Review Notes`，重点确认是否存在非正态分组或 IQR 离群点。

### Step 3: 调用确定性引擎生成出版级图表

根据数据结构选择 `group`(分组实验对比)或 `trend`(时间/循环/剂量曲线):

```bash
# 分组对比图 (Nature 单栏 89 mm)
python scripts/pub_plotter.py   --input your_data.csv   --mode group   --group-col Treatment   --value-col Strength_MPa   --ylabel "Compressive strength (MPa)"   --control Control   --journal nature_single   --palette okabe_ito   --panel-label a   --out-prefix fig1_strength
```

```bash
# 趋势误差带图 (IEEE 单栏 88.9 mm)
python scripts/pub_plotter.py   --input your_trend.csv   --mode trend   --x-col Cycle   --group-col Method   --value-col Retention_Pct   --xlabel "Cycle number"   --ylabel "Capacity retention (%)"   --err-type sd   --journal ieee_single   --out-prefix fig2_cycling
```

### Step 4: 执行图表自动体检并完成人工复核

运行 `scripts/figure_auditor.py` 对生成的图件进行验货:

```bash
python scripts/figure_auditor.py   --png fig1_strength.png   --pdf fig1_strength.pdf   --stats fig1_strength_stats.json   --journal nature_single
```

仅当体检结果为 `PASS`(或所有 `WARN` 已明确核查)时交付最终图件，并向用户列出人工复核要点:

- **离群值复核**: 脚本保留所有 IQR 离群点并打印数值；用户须对照实验记录判断是仪器异常还是真实科学现象，切忌静默删除。
- **独立性前提复核**: `stat_selector.py` 默认样本间相互独立；若为配对/重复测量数据(同一受试者前后测)，须人工改用配对 t 检验或 Wilcoxon 符号秩检验。
- **文字重叠复核**: 当组数超过 6 组或标签极长时，需打开导出的 PDF 检查 X 轴标签倾斜与图例遮挡情况，必要时切换为 `nature_double`(183 mm) 或调整 `--height-mm`。

## 常见避坑 (Gotchas)

- **云端 Linux 缺少 Arial 字体**: `journal_specs.json` 已配置 `["Arial", "Helvetica", "DejaVu Sans"]` 兜底链，确保在无商业字体的云端节点不报错；若需中文标签，在 `rcParams` 中补充 `Noto Sans CJK SC` 或 `SimHei`。
- **Illustrator 打开 PDF 乱码**: 必须保持 `pdf.fonttype = 42` 嵌入 TrueType 字体，否则默认 Type 3 字体在后期拼图时无法直接编辑。
- **小样本柱状图遮蔽分布**: 严禁在 n < 30 时仅用「柱子+误差棒」代替原始分布，本 Skill 默认使用箱线+原始散点+均值菱形透明展示全部数据点。

## 原创声明、引用来源与局限

- **原创部分**: 统计假设自动路由与 Holm-Bonferroni 校正脚本(`stat_selector.py`)、统一期刊参数驱动绘图引擎(`pub_plotter.py`)、基于像素边界与 PDF 二进制字库检查的图表体检器(`figure_auditor.py`)及端到端对比基准流程。
- **公开规范引用**: 期刊栏宽与分辨率规范参考 Nature Portfolio、Science (AAAS)、Cell Press、IEEE Author Center 及 ACS Publications 公开投稿指南；默认色盲安全色板源自 Okabe & Ito (2008) Color Universal Design。
- **适用局限**: 专注二维统计与实验曲线出图；不适用于三维体渲染、GIS 地理投影、超大规模单细胞/点云(>50 万点需先降采样)以及配对/混合效应模型统计推断。
