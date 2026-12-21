---
name: sci-pub-plotter
description: 将科研原始数据表格(CSV/TSV/XLSX)转化为符合顶刊规范(Nature/Science/Cell/IEEE/ACS)的出版级Python图表(600 DPI PNG + TrueType可编辑矢量PDF/SVG)，输出一致的统计检验(Welch t / Mann-Whitney U / 置换检验 + Holm-Bonferroni + 效应量与95% CI)、英文图注模板与版式合规快检。当用户提供原始数据或绘图代码需要生成论文配图、统计显著性标注、期刊栏宽排版，或需要对已有成品图件做版式合规快检时触发（注：重构已有丑图需提供原始数据或生成脚本）。
---

# Sci Pub Plotter（科研顶刊出图与版式合规快检流水线）

将科研原始数据经过「确定性期刊出图 + 一致统计分析 -> 版式与溯源合规快检 -> 人工边界复核」三步可验证流水线，输出可直接投稿的 600 DPI PNG、TrueType 可编辑矢量 PDF/SVG、绑定数据指纹的统计报告及可直接粘贴进论文的英文 Figure Legend / Methods 模板。

## 适用边界与触发说明

- **出图与重构**：用户提供 CSV / TSV / `.xlsx` 原始数据（或生成代码），需要按 Nature / Science / Cell / IEEE / ACS 栏宽与色盲友好色板出图、标注统计显著性并导出矢量文件。
- **已有成品图快检**：若用户仅上传已有成品 PNG/PDF 而无原始数据，本 Skill 仅执行 `figure_auditor.py` 版式合规快检，不凭空伪造原始数据重绘。
- **不支持的场景**：旧版 `.xls`（需先转为 `.xlsx` 或 `.csv`）、三维体渲染、GIS 地理投影、超大规模单细胞/点云（>50 万点需先降采样），以及配对/重复测量/混合效应模型（需人工改用对应模型）。

## 目录结构

- `references/journal_specs.json`: 内置 8 套顶刊栏宽与最大高度预设（含官方指南 URL 与核对日期）及 3 套色盲友好色板（`okabe_ito`、`tol_muted`、`npg_clean`）。
- `scripts/pub_plotter.py`: 确定性绘图与单链路统计引擎。支持分组分布对比（`--mode group`）与多曲线趋势误差带（`--mode trend`），一次运行同步输出 PNG/PDF/SVG 与绑定 `data_fingerprint` 的 `*_stats.json`（含英文图注与方法学句子模板）。
- `scripts/stat_selector.py`: 独立统计引擎与诊断模块（也可由 `pub_plotter.py` 内部调用）。全图统一采用同一种检验族（默认两尾 Welch t 检验，可通过 `--test welch|mwu|permutation` 显式切换）+ Holm-Bonferroni 校正；输出 Hedges' g 或 rank-biserial 效应量与 95% CI（效应量 CI 为 1,500 次百分位 bootstrap）；将 Shapiro-Wilk 与 Levene 作为描述性诊断提示而非条件切换开关；拦截单组、`n < 2` 与零方差常数组，`n < 3` 时给出可靠性警告；`--group-order` 传入数据中不存在的组会报错，漏列数据中的组会给出警告。
- `scripts/figure_auditor.py`: 版式与溯源合规快检脚本（见下方「能查与不能查」清单）。
- `assets/demo_experiment.csv` & `assets/demo_trend.csv`: 合成演示数据（用于验证流程，不代表真实湿实验结果）。

## 路径解析规范（重要）

执行命令时，**禁止假设当前工作目录等于 Skill 目录**。始终将 `<SKILL_DIR>` 解析为本 `SKILL.md` 所在的绝对目录，用户数据与输出路径保留在用户当前工作区：

```bash
SKILL_DIR="/path/to/sci-pub-plotter"
```

## 标准执行步骤

### Step 1: 确认输入参数与统计口径

**风格偏好确认（仅首次对话）**：若用户未明确指定期刊规格或配色，先用一句话向用户确认风格偏好——提供目标期刊（Nature / Science / Cell / IEEE / ACS 单双栏）与色板（`okabe_ito` / `tol_muted` / `npg_clean`）选项，并说明如无特殊要求将直接采用默认 `nature_single` + `okabe_ito`。用户已指定期刊或色板、或明确表示直接出图时不再追问，直接执行；用户未回复或表示无特殊要求时，按默认值继续。

确认输入文件路径（CSV / TSV / `.xlsx`，Excel 可指定 `--sheet`）、分组列（`--group-col`）、数值列（`--value-col`）、带物理单位的坐标轴标签（`--ylabel`）。若用户未指定（或确认采用默认）：
- 默认期刊：`nature_single`（89.0 mm），默认色板：`okabe_ito`。
- 默认统计检验：`--test welch`（对异方差稳健，所有成对比较保持统一零假设）。若数据为明显偏态/序数分布或用户要求非参数/重采样，显式传 `--test mwu` 或 `--test permutation`。
- 跨子图复用相同分组时，使用 `--group-order` 与 `--color-map` 锁定组序和配色，防止颜色漂移。

### Step 2: 单链路出图与统计报告生成

```bash
# 分组对比图（一次产出 PNG / PDF / SVG 与绑定指纹的 *_stats.json）
python "$SKILL_DIR/scripts/pub_plotter.py" \
  --input your_data.csv \
  --mode group \
  --group-col Treatment \
  --value-col Strength_MPa \
  --ylabel "Compressive strength (MPa)" \
  --control Control \
  --test welch \
  --journal nature_single \
  --palette okabe_ito \
  --panel-label a \
  --out-prefix fig1_strength
```

```bash
# 多曲线趋势误差带图（自动数值化排序 X 轴，并输出描述性 *_stats.json）
python "$SKILL_DIR/scripts/pub_plotter.py" \
  --input your_trend.csv \
  --mode trend \
  --x-col Cycle \
  --group-col Method \
  --value-col Retention_Pct \
  --xlabel "Cycle number" \
  --ylabel "Capacity retention (%)" \
  --err-type sd \
  --journal ieee_single \
  --panel-label b \
  --out-prefix fig2_cycling
```

### Step 3: 版式合规快检与人工复核

```bash
python "$SKILL_DIR/scripts/figure_auditor.py" \
  --png fig1_strength.png \
  --pdf fig1_strength.pdf \
  --stats fig1_strength_stats.json \
  --journal nature_single
```

**版式合规快检的能力边界**：
- **能自动核查**：PNG 分辨率（>= 600 DPI）、物理宽度（`+/- 0.5 mm` 容差）与最大高度上限、2 px 外缘裁切、PDF 字体对象（严禁 `/Type3`，要求嵌入 `/TrueType` + `/FontFile2`）、以及 `*_stats.json` 的 `data_fingerprint`、目标文件名绑定与退化数据守卫。
- **不能替代人工**：内部多组标签重叠（如 >6 组）、图例遮挡数据点、色盲/灰度打印观感、离群值是否属仪器故障，以及样本是否满足独立性前提（配对/重复测量需人工更换模型）。

若 `*_stats.json` 中存在 `warnings`（如 Shapiro-Wilk 非正态提示或 IQR 离群点），快检将如实标记 `WARN` 提醒人工复核，**不会静默掩盖**。交付图件时，直接从 `*_stats.json` 的 `legend_template` 和 `methods_template` 提取英文图注与方法学句子一并提供给用户。

## 原创与辅助声明

本 Skill 为原创作品。编写过程中使用了 Gemini / DeepSeek 辅助生成，完成后已进行审核与测试。
