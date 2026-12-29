# 复利罗盘（Compound Compass）跨机开发交接文档

> **仓库地址**：`https://github.com/ngucua02-arch/Investment-Analysis-Dev`  
> **当前阶段**：**V4.0 精简提质桌面 `.exe` 版已完成**（上线每日官方净值自动滚算与份额锚定、盘前估算归零与真实流水年化、严厉组合体检与缺失防守红牌、买卖联动「今日唯一操作单」、支付宝持有收益反算成本、全站大白话改造与 AI Markdown 富文本排版；10 项 pytest 全绿、PyWebView + PyInstaller 原生 `.exe` 冒烟与内置浏览器实机验收全过）。  
> **交接日期**：2026-12-29

---

## 1. 产品定位与核心目标

面向**基金小白 / 支付宝场外 ETF 投资者**（6 位公募场外 ETF 联接基金、指数基金、QDII，T+1 净值结算、每日 15:00 交易截止、持有 <7 天赎回 1.5% 惩罚费）的本地私有化分析、盯盘、全市场资金跟踪与复利定投工作台。

核心闭环：**自动滚算净值零维护 → 严厉体检排查科技重仓/缺失防守 → 一张「今日唯一操作单」明确卖什么、回笼钱去哪、买什么 → 18 行业热榜与蹲坑观察池找低位 → 大V观点验真防接盘**。

---

## 2. 另一台电脑 3 分钟无缝接手指南

### 前置依赖
- **Git**
- **uv**（拉取隔离 Python 3.12，避免本机 Python 3.14 科学计算包兼容问题）：`winget install astral-sh.uv`
- **Node.js 20+ / npm**

### 方式 A：Windows 一键初始化与打包桌面 `.exe`（推荐）
```powershell
git clone https://github.com/ngucua02-arch/Investment-Analysis-Dev.git
cd Investment-Analysis-Dev
# 1) 首次运行 setup.bat（建 Python 3.12 环境、装依赖、构建前端、跑 pytest）
.\setup.bat
# 2) 构建并冒烟验证原生桌面应用 dist\CompoundCompass\CompoundCompass.exe
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
# 3) 或使用网页模式本地启动 (http://127.0.0.1:8765)
.\start.bat
```

### 方式 B：开发模式（前后端热重载）
```powershell
# 终端 1：启动后端 API（8765 端口）
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --reload

# 终端 2：启动前端 Vite 开发服务器（5173 端口，/api 自动代理到 8765）
cd frontend
npm run dev
```

### 隐私与数据迁移说明
- 桌面 `.exe` 的个人数据库存放在 `%LOCALAPPDATA%\CompoundCompass\data\compass.db`（源码开发模式为 `data/compass.db`），均被 `.gitignore` 严格忽略，**绝不提交到 GitHub**。
- 换机迁移真实持仓与 API Key 时，手动拷贝上述 `compass.db` 文件即可；首次空库会自动加载 6 资产示范组合，支持一键清空。

---

## 3. 代码结构与关键文件索引

```text
Investment-Analysis-Dev/
├── desktop_app.py                    # PyWebView 原生桌面入口（含 --windowed stdout/stderr 修复与 --smoke-test）
├── build_exe.ps1                     # 前端构建 + 自动关旧进程 + DB 备份 + PyInstaller 打包 + EXE 冒烟测试
├── setup.bat / start.bat             # 新电脑环境初始化与本地服务启动脚本
├── pyproject.toml                    # Pytest 配置 (pythonpath = ["."])
├── README.md / HANDOFF.md            # 使用说明与本交接文档
├── backend/
│   ├── requirements.txt              # Python 3.12 依赖清单（含 pywebview / pyinstaller）
│   ├── app/
│   │   ├── main.py                   # FastAPI REST API、自动官方净值同步、盘前估算归零与静态托管
│   │   ├── db.py                     # SQLite WAL + BEGIN IMMEDIATE 事务（holdings 含 nav_price/nav_date/shares，transactions 含 cost/curr/shares_delta & tx_nav_date）
│   │   ├── catalog.py                # 支付宝联接映射库 + 6 大国家队宽基 + 18 行业 ETF 池 + 3 套风险画像 & 模板
│   │   └── services/
│   │       ├── market_data.py        # 腾讯行情/分时/750日K + 天天基金 2万+ 目录 + 官方每日净值 F10 lsjz + 中证沪深300 PE/ERP + 财联社快讯
│   │       ├── analytics.py          # 严厉健康诊断、今日唯一操作单、3年水温、盘中折算量比、债基独立轨、分批止盈、压力测试、18行业榜、ERP
│   │       └── ai_copilot.py         # 统一多模型 AI 接口 + 与总览结论严格对齐的规则版复盘/风控体检/大V观点验真
│   └── tests/
│       └── test_core.py              # 10 项核心单测与并发/记账/跨净值日回滚/V4 端到端回归测试
└── frontend/
    ├── vite.config.ts                # Vite + Tailwind CSS v4 + /api 代理
    └── src/
        ├── index.css                 # 双主题 Design Tokens（私行瓷白默认 + 墨石暗夜）与 @layer 分层样式
        ├── types.ts / api.ts         # 前后端强类型契约与 API 客户端
        ├── App.tsx                   # 6 个无重叠导航页、全局 refreshTick 联动、单处主题切换
        └── components/
            ├── MarkdownBox.tsx       # 轻量安全 Markdown 富文本组件（支持嵌套粗体/代码/列表/引用）
            ├── OverviewPage.tsx      # 总览罗盘（今日唯一操作单、红牌结构诊断、3档风险画像、-15%/-25%压力测试、买卖明细与图表）
            ├── WatchlistPage.tsx     # 实时盯盘（20s 自动同步行情+分时曲线、自选蹲坑观察池）
            ├── PlanPortfolioPage.tsx # 持仓与计划（持有金额+收益反算成本、官方净值同步、单只全景抽屉、严谨记账与回滚）
            ├── RadarPage.tsx         # 全场资金雷达（股票比国债划算度 ERP、18行业 ETF 热度榜、盘中折算国家队雷达、15日资金流）
            ├── NewsPage.tsx          # 实时利好/利空快讯流（关联持仓 + 蹲坑池、AI 富文本解读）
            └── AICopilotPage.tsx     # AI 副驾（大V/研报观点验真器、组合复盘、反方风控体检、多模型 API 配置）
```

---

## 4. 关键工程决策与质量棘轮（新机继续开发必读）

1. **国内财经数据源直连规范**：
   - 所有国内财经接口必须绕过 Windows 系统代理（`httpx.Client(trust_env=False)` / `_bypass_system_proxy()`），避免代理导致 SSL EOF。
   - 官方公募每日净值走 `https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}&pageIndex=1&pageSize=2`（4 小时 SQLite 缓存）；行情/分时/750 日 K 走腾讯直连；沪深300 PE/股息走中证直连。
2. **净值锚定、份额与回滚铁律（V3/V4 全部固化为 pytest 回归测试）**：
   - 所有持仓/交易/画像/净值同步写入统一走 `Database.write_tx()`（`BEGIN IMMEDIATE`）。
   - 首次官方净值同步保留用户已显式录入的 `shares > 0`，仅缺份额时按 `current_amount / nav_price` 反算；未锚定且原持仓无份额时，单笔买入不写入局部份额，等待首次净值按完整市值一次性锚定。
   - 交易按「显式 shares → 显式 nav → 持仓 nav_price」优先级更新份额；卖出按整数分严防超卖；同日回滚还原原市值，跨净值日回滚按 `remaining_shares * current_nav` 重算；禁止乱序、历史补录、旧版无增量或锚定前交易自动回滚持仓。
   - 盘前（09:30 前）、周末及非当日行情时，「今日参考估算」强制归零并显示上日参考，避免误报今日亏损；仅在全部在持基金都有真实交易流水时展示组合年化（XIRR）。
3. **Tailwind CSS v4 & PyInstaller 约束**：
   - 自定义样式保持在 `index.css` 的 `@layer base` / `@layer components` 内；`desktop_app.py` 保留 `os.devnull` 重定向与 `uvicorn.Config(..., log_config=None)`。

---

## 5. V4 当前验收基线（全部通过）

- **前端构建**：`cd frontend && npm run build`（`tsc -b && vite build`）0 错误。
- **后端测试**：`.venv\Scripts\python.exe -m pytest -v` **10/10 全绿**（含官方净值锚定与次日滚算、跨净值日/同日/锚定前/显式份额回滚、盘前归零、真实流水年化、重仓科技红牌诊断与防守补齐预算）。
- **独立 EXE 冒烟**：`build_exe.ps1` 构建并执行 `dist\CompoundCompass\CompoundCompass.exe --smoke-test` 输出 `BUILD_AND_EXE_SMOKE_PASS`。
- **实机浏览器验收**：总览罗盘（今日唯一操作单 + 红牌诊断 + 压力测试）、持仓与计划（持有收益反算成本 + 同步官方净值）、全场资金雷达（大白话 ERP）、AI 副驾与验真（Markdown 富文本零原始符号）全通，零 `/api/*` 报错与 JS 控制台错误。

---

## 6. 后续可选演进方向（V5 候选）

1. **支付宝持仓截图 OCR 一键导入**（接入多模态模型或本地 OCR，把首次录入压缩到 5 秒）。
2. **交易日 14:35 微信/飞书/邮件 Webhook 推送**（解决 PC 桌面端与手机支付宝下单的场景割裂）。
3. **历史定投策略回测沙盘**（对比普通定投 vs 3 年水温加权定投 vs 达标止盈再平衡）。
4. **前端 ECharts 按需分包与宽表列宽优化**（进一步减少桌面端横向滚动并缩小首屏体积）。

---

## 7. 给新电脑 AI 助手的快捷续接提示词

> 请先阅读仓库根目录的 `HANDOFF.md` 和 `README.md`，核对本地 Python 3.12（`uv` `.venv`）与 `frontend` 依赖，先运行 `pytest -v` 和 `npm run build` 确认 V4 基线 10/10 全绿，然后按 `HANDOFF.md` 第 6 节继续开发。
