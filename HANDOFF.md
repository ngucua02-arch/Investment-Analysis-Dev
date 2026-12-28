# 复利罗盘（Compound Compass）跨机开发交接文档

> **仓库地址**：`https://github.com/ngucua02-arch/Investment-Analysis-Dev`  
> **当前阶段**：V2.0 桌面 `.exe` 版已完成（含 P0 数据可信度重铸、P1 纯小白 UI 精修、PyWebView + PyInstaller 原生桌面封装、7 项回归测试与 `.exe` 冒烟验证全绿）。  
> **交接日期**：2026-12-28

---

## 1. 产品定位与核心目标

面向**基金小白 / 支付宝场外 ETF 投资者**（6 位公募场外 ETF 联接基金、指数基金、QDII，T+1 净值结算、每日 15:00 交易截止、持有 <7 天赎回 1.5% 惩罚费）的本地私有化分析、盯盘、风控与复利定投工作台。

核心理念：**买得便宜（估值温度）+ 拿得住（低相关多资产）+ 投得稳（估值加权定投 & 再平衡）+ 卖得出（过热与止盈提醒）+ 看懂大资金节奏（国家队宽基放量侦测）**。

---

## 2. 另一台电脑 3 分钟无缝接手指南

### 前置依赖
- **Git**
- **uv**（Python 包管理器，自动拉取隔离 Python 3.12，避免本机 Python 3.14 科学计算包兼容问题）：`winget install astral-sh.uv`
- **Node.js 20+ / npm**

### 方式 A：Windows 一键初始化与运行（最省事）
```powershell
git clone https://github.com/ngucua02-arch/Investment-Analysis-Dev.git
cd Investment-Analysis-Dev
# 1) 首次双击或运行 setup.bat（自动建 Python 3.12 环境、装前后端依赖、构建前端、跑 pytest）
.\setup.bat
# 2) 构建并生成原生 Windows 桌面应用 dist\CompoundCompass\CompoundCompass.exe
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1

# 3) 或使用浏览器开发/网页方式启动 (http://127.0.0.1:8765)
.\start.bat
```

### 方式 B：开发模式（前后端热重载）
```powershell
# 终端 1：启动后端 API（8765 端口，带热重载）
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765 --reload

# 终端 2：启动前端 Vite 开发服务器（5173 端口，/api 自动代理到 8765）
cd frontend
npm run dev
```

### 隐私与数据迁移说明
- 本地数据库 `data/compass.db`（包含你的个人支付宝持仓、交易流水与保存的大模型 API Key）**已被 `.gitignore` 严格忽略，不会提交到 GitHub**。
- 如果想把旧电脑录入的真实持仓和配置迁到新电脑，直接把旧电脑的 `data/compass.db` 手动拷贝到新电脑相同目录即可；否则新电脑首次打开会自动加载一套 6 资产示范组合，支持一键清空。

---

## 3. 代码结构与关键文件索引

```text
Investment-Analysis-Dev/
├── start.bat                         # 双击一键启动生产服务 (http://127.0.0.1:8765)
├── setup.bat                         # 新电脑一键初始化环境、构建与测试
├── pyproject.toml                    # Pytest 配置 (pythonpath = ["."])
├── README.md                         # 项目概览与使用指南
├── HANDOFF.md                        # 本交接文档
├── backend/
│   ├── requirements.txt              # Python 3.12 后端依赖清单
│   ├── app/
│   │   ├── main.py                   # FastAPI 全部 REST API 与 frontend/dist 静态托管
│   │   ├── db.py                     # SQLite Schema (holdings/transactions/settings/cache) 与示例组合种子
│   │   ├── catalog.py                # 支付宝全品类热门场外 ETF 联接映射库 + 6 大国家队宽基池 + 3 套经典配置模板
│   │   └── services/
│   │       ├── market_data.py        # 实时行情/分时/日K/重仓/资金流/快讯（腾讯主力 + 东财熔断降级 + SQLite 缓存）
│   │       ├── analytics.py          # XIRR、估值温度计、小白3盏灯、国家队雷达、智能定投/再平衡、相关性热力图、新闻打标
│   │       └── ai_copilot.py         # 统一 AI 接口（DeepSeek/OpenAI/Gemini/硅基流动/Ollama/自定义）与免费规则降级
│   └── tests/
│       └── test_core.py              # 5 项核心单测与离线 Mock 端到端 API 测试
└── frontend/
    ├── vite.config.ts                # Vite + Tailwind CSS v4 + /api 代理
    └── src/
        ├── index.css                 # 双主题 Design Tokens（私行瓷白 + 墨石暗夜）与 @layer 分层样式
        ├── types.ts                  # 前后端强类型契约
        ├── api.ts                    # API 客户端与金额/百分比/语义色工具函数
        ├── App.tsx                   # 响应式双主题工作台外壳、14:30 尾盘窗口状态条
        └── components/
            ├── EChartBox.tsx         # 响应式 ECharts 封装
            ├── OverviewPage.tsx      # 总览罗盘（KPI / 本期支付宝操作清单 / 分布图 / 温度图）
            ├── WatchlistPage.tsx     # 实时盯盘（20s 轮询 / 腾讯分钟分时图 / 异动与 QDII 提示）
            ├── RadarPage.tsx         # 主力/国家队宽基放量雷达 + 15 日超大单资金流 + 小白 3 盏灯矩阵
            ├── PlanPortfolioPage.tsx # 30 秒持仓录入 / 联想搜索 / 重仓穿透 / 流水记账 / 经典模板 / 6x6 相关性热力图
            ├── NewsPage.tsx          # 实时利好/利空快讯流 + 持仓关联降噪 + AI 一句话解读
            └── AICopilotPage.tsx     # AI 组合复盘 + 大额操作前反方风控体检 + 多模型 API 配置中心
```

---

## 4. 关键架构决策与踩坑备忘（新机继续开发必读）

1. **数据源踩坑与稳定方案（极其重要）**：
   - 实测东方财富 `push2his.eastmoney.com` 对并发拉取 6 只 ETF 历史 K 线会直接触发 IP 限流断连（`ak.fund_etf_hist_em` 和 `ef.stock.get_quote_history` 底层均走东财）。
   - **已解决**：`market_data.py` 已切换为 **腾讯前复权日 K 线 (`web.ifzq.gtimg.cn/appstock/app/fqkline/get`) + 腾讯实时行情 (`qt.gtimg.cn`) + 腾讯分钟分时 (`web.ifzq.gtimg.cn/appstock/app/minute/query`)** 作为第一主力源，零限流且秒级返回；东财接口已加熔断保护（触发限流后自动熔断 10 分钟，绝不阻塞页面）；所有历史 K 线共用统一 SQLite 缓存键 `etf_hist_v2:{code}`（6 小时有效期）。
   - `akshare 1.20.x` 新接口名注意：全球快讯用 `ak.stock_news_global_cls` / `ak.stock_news_global_em`，市场资金流用 `ak.stock_fund_flow_market_em`。
2. **Tailwind CSS v4 样式分层约束**：
   - 自定义类（`.input-field`、`.btn-primary`、`.surface-panel` 等）必须保留在 `@layer components` 内，基础重置放在 `@layer base` 内，否则会覆盖 Tailwind 工具类（如 `pl-9`）导致图标与输入框文字重叠。
3. **双主题规范**：
   - 通过 `document.documentElement.setAttribute('data-theme', ...)` 与 `.dark` class 双保险控制，CSS 变量集中定义在 `frontend/src/index.css`（私行瓷白默认 + 墨石暗夜切换，遵循中国市场低饱和红涨绿跌语义色与 `tabular-nums` 等宽数字）。
4. **Python 版本约束**：
   - 统一使用 `uv venv --python 3.12`，避免在 Python 3.14 上踩老科学计算依赖 wheel 缺失的坑。

---

## 5. 当前验收基线（V1.0 已全部通过）

- **前端构建**：`cd frontend && npm run build`（`tsc -b && vite build`）零报错通过。
- **后端测试**：`.venv\Scripts\python.exe -m pytest -v` 5/5 全部通过（覆盖 XIRR、估值温度与定投引擎、国家队雷达、新闻打标、14:30 交易窗口、API 端到端流程）。
- **实机验证**：内置浏览器完整跑通全部 6 个页面、真实行情/分时图/15 日超大单资金流/6×6 相关性热力图、规则版 AI 复盘、双主题视觉以及 390px 移动端适配，零 `/api/*` HTTP 错误。

---

## 6. 下一阶段（V2）推荐开发路线图

按投资复利价值优先级排序，在新电脑上可按需逐项推进：

1. **历史定投策略回测引擎（高优先级）**
   - 基于已缓存的近 3–5 年 ETF 历史数据，对比同一组合「一次性买入 vs 普通定期定投 vs 估值温度加权定投 vs 达标止盈再平衡」的累计收益曲线、年化收益与最大回撤，让用户对自己的计划更有长期拿得住的信心。
2. **支付宝账单 / CSV 一键导入与交易明细管理**
   - 支持批量导入历史定投/赎回 CSV 流水（及展示、编辑、删除单笔历史流水明细列表），进一步提升每只基金与组合 XIRR 精确度，并自动高亮**“持有未满 7 天（1.5% 赎回费预警）”**的批次份额。
3. **精准指数 PE / PB 历史分位融合**
   - 为 A 股核心宽基（沪深300、中证500、中证A500、红利低波、创业板等）叠加中证指数官方 PE/PB/股息率历史百分位，与价格位置分位加权融合，让估值温度计更贴近基本面。
4. **定时复盘与异动消息推送**
   - 借鉴 `daily_stock_analysis`，增加飞书 / 企业微信 / 邮件 Webhook 配置，在每个交易日 `14:35` 自动推送「尾盘决策简报」与大跌加仓/国家队放量护盘提醒。
5. **交互细节微调与前端按需分包**
   - 为 ECharts 做路由级/动态分包缩小首屏 JS 体积；进一步验证各类浏览器下顶栏主题切换与快捷键体验；增加自定义关注池（未持仓但想蹲黄金坑的 ETF 观察列表）。

---

## 7. 给新电脑 AI 助手的快捷续接提示词

在另一台电脑拉取仓库后，可直接把下面这段发给你的 AI 编程助手，10 秒进入状态：

> 请先阅读本仓库根目录的 `HANDOFF.md` 和 `README.md`，核对当前本地环境（Python 3.12 `uv` 虚拟环境与 `frontend` 依赖），先跑通 `pytest` 和 `npm run build` 确认基线全绿，然后我们按 `HANDOFF.md` 第 6 节的 V2 路线图继续推进开发。
