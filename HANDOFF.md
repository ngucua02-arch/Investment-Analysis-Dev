# 复利罗盘（Compound Compass）跨机开发交接文档

> **仓库地址**：`https://github.com/ngucua02-arch/Investment-Analysis-Dev`  
> **当前阶段**：**V3.0 桌面 `.exe` 版已完成交付**（完成 V2 全部 7 项 Bug 修复与 5 项界面去重、上线 4 大 V3 决策模块、通过 Codex 两轮审查与全部 8 项 P0 记账/并发边界修复、9 项 pytest 全绿、PyWebView + PyInstaller 原生 `.exe` 冒烟验证通过、内置浏览器 5 大核心页面实机验收全绿）。  
> **交接日期**：2026-12-28

---

## 1. 产品定位与核心目标

面向**基金小白 / 支付宝场外 ETF 投资者**（6 位公募场外 ETF 联接基金、指数基金、QDII，T+1 净值结算、每日 15:00 交易截止、持有 <7 天赎回 1.5% 惩罚费）的本地私有化分析、盯盘、全市场资金跟踪与复利定投工作台。

核心闭环：**看宏观与主线（ERP + 18 行业 ETF 放量榜 + 国家队雷达）→ 蹲低位（自选观察池 + 大V观点验真）→ 买得便宜（3年水温 + 债基压舱轨 + 行业上限护栏）→ 管得明白（单只持仓全景抽屉 + 严谨流水记账）→ 卖得出去（分批止盈 + 7天费率预警 + 压力测试）**。

---

## 2. 另一台电脑 3 分钟无缝接手指南

### 前置依赖
- **Git**
- **uv**（自动拉取隔离 Python 3.12，避免本机 Python 3.14 科学计算包兼容问题）：`winget install astral-sh.uv`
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
- 桌面 `.exe` 的个人数据库默认存放在 `%LOCALAPPDATA%\CompoundCompass\data\compass.db`（开发源码模式为 `data/compass.db`），均已被 `.gitignore` 严格忽略，**绝不提交到 GitHub**。
- 换机迁移真实持仓与 API Key 时，手动拷贝上述 `compass.db` 文件即可；首次空库会自动加载 6 资产示范组合，支持一键清空。

---

## 3. 代码结构与关键文件索引

```text
Investment-Analysis-Dev/
├── desktop_app.py                    # PyWebView 原生桌面入口（含 --windowed stdout/stderr 修复与 --smoke-test）
├── build_exe.ps1                     # 一键前端构建 + 防进程占用 + 数据库备份 + PyInstaller 打包 + EXE 冒烟测试
├── setup.bat / start.bat             # 新电脑环境初始化与本地服务启动脚本
├── pyproject.toml                    # Pytest 配置 (pythonpath = ["."])
├── README.md / HANDOFF.md            # 使用说明与本交接文档
├── backend/
│   ├── requirements.txt              # Python 3.12 依赖清单（含 pywebview / pyinstaller）
│   ├── app/
│   │   ├── main.py                   # FastAPI 全部 REST API 与 frontend/dist 静态托管
│   │   ├── db.py                     # SQLite WAL + BEGIN IMMEDIATE 事务（holdings/transactions/watchlist_targets/settings/cache）
│   │   ├── catalog.py                # 支付宝联接映射库 + 6 大国家队宽基 + 18 行业 ETF 池 + 3 套风险画像 & 模板
│   │   └── services/
│   │       ├── market_data.py        # 腾讯行情/分时/750日K + 天天基金 2万+ 目录 + 中证官方沪深300 PE/ERP + 财联社快讯（直连绕开代理）
│   │       ├── analytics.py          # XIRR、3年水温、盘中进度折算量比、债基独立轨、分批止盈清单、压力测试、18行业榜、ERP 温度计
│   │       └── ai_copilot.py         # 统一多模型 AI 接口 + 免费规则版复盘/反方体检/大V观点验真器
│   └── tests/
│       └── test_core.py              # 9 项核心单测与并发/记账/回滚/V3 端到端回归测试
└── frontend/
    ├── vite.config.ts                # Vite + Tailwind CSS v4 + /api 代理
    └── src/
        ├── index.css                 # 双主题 Design Tokens（私行瓷白默认 + 墨石暗夜）与 @layer 分层样式
        ├── types.ts / api.ts         # 前后端强类型契约与 API 客户端
        ├── App.tsx                   # 6 个无重叠导航页、全局 refreshTick 联动、单处主题切换
        └── components/
            ├── OverviewPage.tsx      # 总览罗盘（3档风险画像、-15%/-25%压力测试、买/卖操作清单、资产分布与温度图）
            ├── WatchlistPage.tsx     # 实时盯盘（20s 自动同步行情+分时曲线、自选蹲坑观察池）
            ├── PlanPortfolioPage.tsx # 持仓与计划（即时映射预览、单只持仓全景抽屉+3年曲线+流水精确撤销、历史补录隔离）
            ├── RadarPage.tsx         # 全场资金雷达（宏观 ERP 温度计、18行业 ETF 热度榜、盘中折算国家队雷达、15日资金流）
            ├── NewsPage.tsx          # 实时利好/利空快讯流（同时关联持仓 + 蹲坑观察池）
            └── AICopilotPage.tsx     # AI 副驾（大V/研报观点验真器、组合复盘、反方风控体检、多模型 API 配置）
```

---

## 4. 关键工程决策与避坑备忘（新机继续开发必读）

1. **国内财经数据源直连与避坑**：
   - Windows 本机开启代理会导致直连国内金融接口报 SSL EOF，所有国内源请求必须通过 `httpx.Client(trust_env=False)` 或 `_bypass_system_proxy()` (`NO_PROXY=*`) 绕过代理。
   - 腾讯直连主力源稳定无 IP 限流：`qt.gtimg.cn`（实时行情）、`web.ifzq.gtimg.cn/.../minute/query`（分时）、`web.ifzq.gtimg.cn/.../fqkline/get`（750 日前复权 K 线）；全量公募名录走 `fund.eastmoney.com/js/fundcode_search.js`（本地缓存 7 天）；沪深300 PE/股息走 `ak.index_value_csindex(symbol="000300")`。
   - 东财 `push2his` 并发极易触发限流，已降级为带 10 分钟熔断的备用源；北向资金实时净流入已于 2024 年 8 月由交易所永久停更，切勿再接入失效接口。
2. **记账与并发防错机制（V3 质量棘轮）**：
   - 所有持仓/交易/画像切换写入统一走 `Database.write_tx()`（`BEGIN IMMEDIATE`）防止双连接丢更新与重复回滚。
   - 卖出校验按整数分严格拦截超卖；部分卖出按比例扣减成本；`transactions` 表持久化 `synced_holding`、`cost_delta`、`curr_delta`，仅允许对「最新一笔同步交易」执行精确金额回滚，禁止历史补录与旧版无增量流水回滚修改持仓。
   - 切换风险画像/模板只更新 `target_weight` 与 `stop_profit_pct`，绝不整行覆写 `cost_amount` / `current_amount`；雷达快捷「加蹲坑」使用 `preserve_existing=True` 保留用户自定义阈值。
3. **Tailwind CSS v4 & PyInstaller 约束**：
   - `frontend/src/index.css` 中的基础重置与 `.input-field` 等自定义类必须保持在 `@layer base` / `@layer components` 内。
   - PyInstaller `--windowed` 下 `sys.stdout`/`sys.stderr` 为 `None`，`desktop_app.py` 必须保留 `os.devnull` 重定向与 `uvicorn.Config(..., log_config=None)`。

---

## 5. V3 当前验收基线（全部通过）

- **前端构建**：`cd frontend && npm run build`（`tsc -b && vite build`）0 错误通过。
- **后端测试**：`.venv\Scripts\python.exe -m pytest -v` **9/9 全绿**（覆盖 XIRR、未知基金不静默错映、行业投后上限、盘中折算量比、债基独立轨、分批止盈、ERP、部分/清仓/超卖/补录/乱序/旧流水/并发记账回滚、风险画像非覆盖、观察池保护与全 API 端到端）。
- **独立 EXE 冒烟**：`build_exe.ps1` 构建并执行 `dist\CompoundCompass\CompoundCompass.exe --smoke-test` 输出 `BUILD_AND_EXE_SMOKE_PASS`。
- **实机浏览器验收**：5 大页面（总览罗盘、实时盯盘与蹲坑池、持仓全景抽屉、全场资金雷达与 ERP、AI 观点验真器）+ 双主题全通，零 HTTP `>=400` 或 JS 控制台报错。

---

## 6. 下一阶段（V4）可选演进方向

1. **历史定投策略回测沙盘**：基于已缓存的 3 年 ETF 日 K，对比「普通定期定投 vs 估值温度加权定投 vs 达标止盈再平衡」的历史净值曲线与最大回撤。
2. **支付宝账单 / CSV 批量导入**：一键导入历史交割单自动补齐精确 XIRR 与 7 天赎回费批次明细。
3. **尾盘 14:35 定时简报推送**：接入飞书 / 企业微信 / 邮件 Webhook，定时提醒加仓、止盈或蹲坑池触发。
4. **前端 Markdown 渲染与按需分包**：将 AI 复盘/验真结果渲染为富文本排版，并将 ECharts 按需拆包优化首屏体积。

---

## 7. 给新电脑 AI 助手的快捷续接提示词

> 请先阅读仓库根目录的 `HANDOFF.md` 和 `README.md`，核对本地 Python 3.12（`uv` `.venv`）与 `frontend` 依赖，先运行 `pytest -v` 和 `npm run build` 确认 V3 基线 9/9 全绿，然后按 `HANDOFF.md` 第 6 节继续开发。
