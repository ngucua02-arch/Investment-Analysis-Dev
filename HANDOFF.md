# 复利罗盘（Compound Compass）跨机开发交接文档

> **仓库地址**：`https://github.com/ngucua02-arch/Investment-Analysis-Dev`  
> **当前阶段**：**V5.0 精准成本与科学回本桌面 `.exe` 版已完成并推送**（左上角 `v5.0` 徽章、支付宝截图本机 OCR 识别、持有份额+持仓成本价精准录入/编辑、亏损回本诊所与交互补仓测算器、近 3 年无未来函数策略回测三曲线、交易日 14:35 手机 Webhook 定时推送、1440px 宽表不裁切优化；11 项 pytest 全绿、PyWebView + PyInstaller 原生 `.exe` 冒烟与内置浏览器实机验收全过）。  
> **交接日期**：2026-12-29

---

## 1. 另一台电脑 3 分钟无缝接手指南

```powershell
git clone https://github.com/ngucua02-arch/Investment-Analysis-Dev.git
cd Investment-Analysis-Dev
# 1) 首次初始化 Python 3.12 (uv) 环境、前后端依赖、构建与 pytest
.\setup.bat
# 2) 构建并冒烟验证原生桌面应用 dist\CompoundCompass\CompoundCompass.exe
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
# 3) 或使用网页模式本地启动 (http://127.0.0.1:8765)
.\start.bat
```

- 个人数据库存放在 `%LOCALAPPDATA%\CompoundCompass\data\compass.db`（开发源码模式为 `data/compass.db`），均被 `.gitignore` 严格忽略；换机迁移只需手动拷贝该文件。

---

## 2. 核心代码索引（V5.0）

```text
Investment-Analysis-Dev/
├── CHANGELOG_AND_VERSION_GUIDE.md    # V1-V5 完整版本演进与小白实战说明书
├── README.md / HANDOFF.md            # 项目概览与本跨机交接文档
├── desktop_app.py / build_exe.ps1    # PyWebView 原生桌面入口与自动化打包+冒烟脚本
├── backend/
│   ├── app/
│   │   ├── main.py                   # FastAPI REST API (APP_VERSION="5.0.0")、净值同步、OCR、回测、14:35 定时推送调度器
│   │   ├── db.py                     # SQLite WAL + BEGIN IMMEDIATE 事务（holdings 含 shares/cost_nav/nav_price/nav_date；notify_config 含 version 防并发覆写）
│   │   ├── catalog.py                # 支付宝联接映射库 + 6 大国家队宽基 + 18 行业 ETF 池 + 3 档风险画像
│   │   └── services/
│   │       ├── market_data.py        # 腾讯行情/分时/750日K + 天天基金 2万+ 目录 + 官方每日净值 lsjz + 中证沪深300 PE/ERP + 财联社快讯
│   │       ├── analytics.py          # 严厉健康诊断、今日唯一操作单、亏损回本引擎、3年无未来函数回测（单位净值回撤）、3年水温、止盈清单、18行业榜
│   │       ├── screenshot_ocr.py     # Windows 原生中文 OCR + 支付宝截图解析与「金额÷净值」份额自愈
│   │       ├── notifier.py           # 飞书/企微/钉钉/Server酱/Bark/自定义 Webhook 推送与渠道业务返回码校验
│   │       └── ai_copilot.py         # 统一多模型 AI 接口 + 规则版复盘/反方体检/大V观点验真
│   └── tests/
│       └── test_core.py              # 11 项全量核心与 V3/V4/V5 并发/记账/回滚/OCR/回测/推送回归测试
└── frontend/src/
    ├── App.tsx                       # 左上角 v5.0 版本标牌、6 页签导航、全局 refreshTick
    └── components/
        ├── MarkdownBox.tsx           # 轻量安全递归 Markdown 富文本渲染组件
        ├── OverviewPage.tsx          # 总览罗盘（今日唯一操作单、红牌诊断、亏损回本诊所、压力测试、买卖清单）
        ├── WatchlistPage.tsx         # 实时盯盘（20s 同步分时 + 自选蹲坑观察池）
        ├── PlanPortfolioPage.tsx     # 持仓与计划（截图 OCR、份额+成本价 3 档录入与编辑、补仓测算器、3 年回测三曲线、1440px 紧凑宽表）
        ├── RadarPage.tsx             # 全场资金雷达（股票比国债划算度 ERP、18 行业热榜、国家队雷达）
        ├── NewsPage.tsx              # 利好/利空快讯 + AI 富文本解读
        └── AICopilotPage.tsx         # AI 副驾与验真 + 多模型配置 + 14:35 手机 Webhook 定时推送（含版本防误发保护）
```

---

## 3. V5.0 质量棘轮与验收基线

- **前端构建**：`cd frontend && npm run build`（`tsc -b && vite build`）0 错误。
- **后端测试**：`.venv\Scripts\python.exe -m pytest -v` **11/11 全绿**（覆盖 V2–V5 全部 Codex 审查 P0 边界：成对金额校验、零估值阻断与恢复、跨净值日/同日/锚定前/显式份额回滚、OCR 精确成本保留、Webhook `version` 原子防并发覆写与手动推送 409 防误发、单位净值口径回测回撤）。
- **独立 EXE 冒烟**：`build_exe.ps1` 构建并执行 `dist\CompoundCompass\CompoundCompass.exe --smoke-test` 输出 `BUILD_AND_EXE_SMOKE_PASS`。
- **实机浏览器验收**：左上角 `v5.0` 徽章、截图 OCR 按钮与份额+成本价录入/编辑、亏损回本测算、3 年回测三曲线、14:35 手机推送面板与 1440px 宽表无横向裁切全部实机通过。

---

## 4. 给新电脑 AI 助手的快捷续接提示词

> 请先阅读 `HANDOFF.md`、`README.md` 和 `CHANGELOG_AND_VERSION_GUIDE.md`，核对本地 Python 3.12（`uv` `.venv`）与 `frontend` 依赖，先运行 `pytest -v` 和 `npm run build` 确认 V5.0 基线 11/11 全绿，再按用户新需求继续推进。
