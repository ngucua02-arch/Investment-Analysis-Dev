"""Unified AI Copilot supporting DeepSeek, OpenAI-compatible APIs, Gemini, and local Ollama."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "protocol": "openai",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "protocol": "openai",
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-2.5-flash",
        "protocol": "gemini",
    },
    "siliconflow": {
        "label": "硅基流动 SiliconFlow",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "deepseek-ai/DeepSeek-V3",
        "protocol": "openai",
    },
    "ollama": {
        "label": "本地 Ollama (免Key)",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5:7b",
        "protocol": "openai",
    },
    "custom": {
        "label": "自定义 OpenAI 兼容接口",
        "base_url": "",
        "default_model": "",
        "protocol": "openai",
    },
}


class AICopilotService:
    def _is_configured(self, config: dict[str, Any]) -> bool:
        provider = str(config.get("provider", "deepseek")).lower()
        api_key = str(config.get("api_key", "")).strip()
        base_url = str(config.get("base_url", "")).strip()
        if provider == "ollama":
            return bool(base_url)
        return bool(api_key and base_url)

    def _call_llm(
        self,
        config: dict[str, Any],
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.35,
    ) -> str:
        provider = str(config.get("provider", "deepseek")).lower()
        base_url = str(config.get("base_url", "")).rstrip("/")
        model = str(config.get("model", "")).strip()
        api_key = str(config.get("api_key", "")).strip()

        if not model:
            model = PROVIDER_PRESETS.get(provider, {}).get("default_model", "deepseek-chat")

        if provider == "gemini":
            url = f"{base_url}/models/{model}:generateContent?key={api_key}"
            body = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": temperature},
            }
            resp = httpx.post(url, json=body, timeout=45)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                raise RuntimeError("Gemini 返回为空")
            parts = candidates[0].get("content", {}).get("parts", [])
            return "\n".join(p.get("text", "") for p in parts).strip()

        # OpenAI-compatible protocol (DeepSeek / OpenAI / SiliconFlow / Ollama / Custom)
        url = f"{base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        elif provider == "ollama":
            headers["Authorization"] = "Bearer ollama"

        body = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        resp = httpx.post(url, headers=headers, json=body, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise RuntimeError("模型返回为空")
        return str(choices[0].get("message", {}).get("content", "")).strip()

    def test_connection(self, config: dict[str, Any]) -> dict[str, Any]:
        if not self._is_configured(config):
            return {"ok": False, "message": "请先填写有效的 API Base URL 与 API Key（本地 Ollama 除外）。"}
        try:
            reply = self._call_llm(
                config,
                "你是一位严谨的金融助手，请用不超过12个字回复确认连通。",
                "测试连接，请回复：连接成功",
                temperature=0.0,
            )
            return {"ok": True, "message": f"API 连通正常：{reply[:40]}"}
        except Exception as exc:
            logger.warning("AI connection test failed: %s", exc)
            return {"ok": False, "message": f"连接失败：{exc}"}

    def generate_portfolio_review(
        self,
        config: dict[str, Any],
        dashboard_snapshot: dict[str, Any],
        smart_money: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate structured portfolio review (uses LLM if configured, else deterministic rule summary)."""
        summary = dashboard_snapshot.get("summary", {})
        holdings = dashboard_snapshot.get("holdings", [])
        plan = dashboard_snapshot.get("action_plan", {})
        sell_plan = dashboard_snapshot.get("sell_plan", {})
        diagnosis = dashboard_snapshot.get("diagnosis", {})
        stress = dashboard_snapshot.get("stress_test", {})
        today_plan = dashboard_snapshot.get("today_plan", {})

        if not self._is_configured(config):
            today_est_text = (
                f"{summary.get('today_est_profit', 0):+,.2f} 元"
                if summary.get("today_est_is_live", True)
                else f"未开盘（{summary.get('today_est_status_text', '盘前/休市')}）"
            )
            lines = [
                "### 免费规则版 · 组合体检与行动复盘",
                f"- **组合健康体检**：**{diagnosis.get('health_score', summary.get('health_score', 0))} / 100 分（{diagnosis.get('health_grade', '体检中')}）**，总资产 ¥{summary.get('total_amount', 0):,.2f}，累计盈亏 {summary.get('total_profit_pct', 0):+.2f}%，今日估算：{today_est_text}。",
                f"- **风格与抗跌排查**：科技/高波动占比 **{diagnosis.get('tech_high_vol_weight_pct', 0)}%**，防守压舱资产占比 **{diagnosis.get('defensive_weight_pct', 0)}%**。{stress.get('verdict', '')}",
            ]
            flags = diagnosis.get("red_flags", [])
            if flags:
                lines.append("- **核心红牌提醒**：" + "；".join(f["title"] for f in flags[:3]) + "。")
            sell_items = sell_plan.get("items", [])
            if sell_items:
                s_desc = "、".join(f"`{s['fund_name']}`({s['trigger']}，建议卖 {s['suggest_sell_pct']}%)" for s in sell_items)
                lines.append(f"- **止盈与减仓信号**：{s_desc}。")
            lines.append(f"- **主力与大盘雷达**：{smart_money.get('verdict', '暂无')}（宽基预计放量 {smart_money.get('basket_volume_ratio', 1):.2f}x，大盘平均水温 {smart_money.get('avg_broad_temperature', '--')}°）。")
            steps = today_plan.get("steps", [])
            if steps:
                lines.append("- **下一步最简动作**：" + " → ".join(st["title"] for st in steps[:3]) + "。")
            else:
                lines.append(f"- **纪律定投建议**：{plan.get('summary', '')}")
            lines.append("\n> 提示：在右侧填入 DeepSeek / Gemini / OpenAI / Ollama 接口信息后，可解锁大模型深度自然语言研报。")
            return {"mode": "rule_fallback", "content": "\n".join(lines)}

        holdings_brief = "\n".join(
            f"- {h['fund_name']}({h['fund_code']}, {h['category']}): 现值¥{h['current_amount']:.0f}, 盈亏{h['profit_pct']:+.1f}%, "
            f"今日估算{h['today_est_pct']:+.2f}%, 3年水温{h['metrics']['temperature'] if h['metrics']['temperature'] is not None else '待确认'}°, "
            f"时机分{h['metrics']['timing_score'] if h['metrics']['timing_score'] is not None else '待确认'}, "
            f"距年内高点回撤{h['metrics']['drawdown_1y_pct']:.1f}%"
            for h in holdings
        )
        system_prompt = (
            "你是一位面向基金小白的稳健型私人财富顾问，专注中国支付宝场外ETF联接基金长期复利投资。"
            "请用通俗、克制、重纪律的中文输出结构化复盘（Markdown格式），绝对不要鼓励追涨杀跌或承诺收益，"
            "并在涉及赎回时提醒支付宝持有不满7天有1.5%赎回费规则。"
        )
        user_prompt = f"""请基于以下真实组合与盘面数据，给出一份 1 分钟可读的《组合复盘与下一步行动备忘》（包含：1. 当前组合健康度诊断 2. 风险排查 3. 机会与主力节奏解读 4. 本期具体定投纪律提醒）：

【组合概览】
总资产：¥{summary.get('total_amount', 0):,.2f}，累计盈亏：{summary.get('total_profit_pct', 0):+.2f}%，XIRR年化：{summary.get('xirr_pct', '待积累流水')}%，今日估算盈亏：¥{summary.get('today_est_profit', 0):+,.2f}

【持仓明细】
{holdings_brief}

【主力/国家队宽基雷达】
结论：{smart_money.get('verdict')}
说明：{smart_money.get('explanation')}

【系统计算的定投再平衡建议】
{plan.get('summary')}
"""
        try:
            text = self._call_llm(config, system_prompt, user_prompt)
            return {"mode": "llm", "content": text}
        except Exception as exc:
            return {"mode": "error", "content": f"大模型调用失败，请检查设置中的 API Key 与网络：{exc}"}

    def run_risk_challenge(
        self,
        config: dict[str, Any],
        holding: dict[str, Any],
        action: str,
        amount: float,
    ) -> dict[str, Any]:
        """Devil's advocate risk check before a major buy or sell (inspired by TradingAgents-CN)."""
        m = holding.get("metrics", {})
        action_cn = "加仓买入" if action == "buy" else "减仓/止盈赎回"

        if not self._is_configured(config):
            risks = []
            temp_val = m.get("temperature")
            if action == "buy":
                if temp_val is None:
                    risks.append("该基金尚未绑定对应场内 ETF 或缺少历史行情，建议先确认关联标的后再决定是否加仓。")
                elif temp_val > 70:
                    risks.append(f"该标的近3年水温已达 {temp_val}°，处于偏高区间，一次性重仓容易买在阶段高位。")
                if holding.get("is_qdii"):
                    risks.append("该标的为海外 QDII 基金，受汇率与美港股隔夜波动影响，支付宝申购确认周期通常为 T+2。")
                risks.append(f"该标的近 1 年最大回撤 {m.get('max_drawdown_pct', 0):.1f}%，请确认这笔 ¥{amount:,.0f} 资金未来 1-2 年内不会急用。")
            else:
                risks.append("请先在支付宝查看该基金各笔份额的持有天数，避开持有不满 7 天（1.5% 惩罚性赎回费）的份额。")
                if temp_val is not None and temp_val < 35:
                    risks.append(f"当前3年水温仅 {temp_val}° 处于低位，若非急需用钱，低位割肉容易卖在地板上。")
            content = (
                f"### 免费规则版 · {action_cn}前反方风控体检（{holding['fund_name']} ¥{amount:,.0f}）\n"
                + "\n".join(f"- {r}" for r in risks)
                + "\n\n> 填入大模型 API Key 后，可解锁模拟多空辩论经理的深度风控质疑。"
            )
            return {"mode": "rule_fallback", "content": content}

        system_prompt = (
            "你是一位冷酷严谨的机构风控总监（参考多智能体多空辩论机制）。"
            "当用户准备对某只支付宝场外ETF联接基金进行大额操作时，请你按以下 3 栏简明输出：\n"
            "1. **支持理由（正方视角）**\n"
            "2. **反方泼冷水（风控总监视角，重点挑刺潜在亏钱路径）**\n"
            "3. **给小白的折中执行纪律（例如分批节奏、避开7天赎回费等）**"
        )
        user_prompt = (
            f"用户计划对「{holding['fund_name']}({holding['fund_code']}, 类别:{holding['category']}, QDII:{bool(holding.get('is_qdii'))})」"
            f"执行【{action_cn}】，金额 ¥{amount:,.0f}。\n"
            f"当前量化状态：估值温度 {m.get('temperature')}° ({m.get('temp_zone')})，Timing评分 {m.get('timing_score')}/100，"
            f"距年内高点回撤 {m.get('drawdown_1y_pct')}%，20日均线乖离 {m.get('ma20_bias_pct')}%，120日均线乖离 {m.get('ma120_bias_pct')}%，"
            f"60日年化波动率 {m.get('volatility_60d_pct')}%，当前持仓盈亏 {holding.get('profit_pct', 0):+.1f}%。"
        )
        try:
            text = self._call_llm(config, system_prompt, user_prompt)
            return {"mode": "llm", "content": text}
        except Exception as exc:
            return {"mode": "error", "content": f"大模型调用失败：{exc}"}

    def verify_influencer_opinion(
        self,
        config: dict[str, Any],
        opinion_text: str,
        sector_board: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Cross-check influencer/broker opinions against local objective 3Y water-level & volume-surge data."""
        text = (opinion_text or "").strip()
        if not text:
            return {"mode": "rule_fallback", "matched_sectors": [], "content": "请粘贴大博主周报、公众号或投行研报观点后再点击验真。"}

        # Objective matching against our 18-sector real market board
        matched: list[dict[str, Any]] = []
        keyword_map = {
            "沪深300ETF": ["沪深300", "300", "大盘", "蓝筹"],
            "中证A500ETF": ["A500", "a500"],
            "创业板ETF": ["创业板", "宁德"],
            "科创50ETF": ["科创50", "科创板", "硬科技"],
            "红利低波ETF": ["红利", "高股息", "收息"],
            "半导体设备ETF": ["半导体设备", "光刻机", "设备"],
            "半导体ETF": ["半导体", "芯片", "集成电路"],
            "人工智能ETF": ["人工智能", "AI", "算力", "大模型"],
            "机器人ETF": ["机器人", "人形"],
            "证券ETF": ["券商", "证券", "牛市旗手"],
            "银行ETF": ["银行", "国有大行"],
            "有色金属ETF": ["有色", "铜", "铝", "资源"],
            "军工ETF": ["军工", "国防", "航天"],
            "医药ETF": ["医药", "创新药", "医疗"],
            "酒ETF": ["白酒", "消费", "茅台"],
            "恒生科技ETF": ["恒生科技", "恒科", "港股科技", "腾讯", "阿里"],
            "纳指ETF": ["纳指", "纳斯达克", "美股", "英伟达", "标普"],
            "黄金ETF": ["黄金", "金价", "贵金属", "避险"],
        }
        for row in sector_board:
            kws = keyword_map.get(row["name"], [row["sector"], row["name"]])
            if any(k in text for k in kws) or row["alipay_code"] in text or row["etf_code"] in text:
                temp = row.get("temperature")
                if temp is not None and temp >= 75:
                    risk_flag = "高位接盘预警"
                elif temp is not None and temp <= 35:
                    risk_flag = "低位性价比高"
                else:
                    risk_flag = "中性区间"
                matched.append({**row, "risk_flag": risk_flag})

        if not self._is_configured(config):
            if not matched:
                return {
                    "mode": "rule_fallback",
                    "matched_sectors": [],
                    "content": "### 免费规则验真结果\n未在粘贴文本中识别到常见 ETF 赛道关键词。建议在文本中包含具体板块名称（如沪深300、半导体、红利、纳指、黄金、机器人等），或在右侧填入大模型 API Key 解锁深度自然语言语义拆解。",
                }
            lines = ["### 客观数据交叉验真（防高位接盘排雷）"]
            for m in matched:
                t_str = f"{m['temperature']}°" if m["temperature"] is not None else "待同步"
                lines.append(
                    f"- **{m['sector']}（支付宝参考 `{m['alipay_code']}` {m['alipay_name']}）**：当前3年水温 **{t_str}**（{m['risk_flag']}），近5日涨跌 `{m['return_5d_pct']:+.2f}%`，近20日 `{m['return_20d_pct']:+.2f}%`，折算量比 `{m['volume_ratio']}x`（{m['tag']}）。"
                )
            high_risk = [m["sector"] for m in matched if m.get("temperature") is not None and m["temperature"] >= 75]
            if high_risk:
                lines.append(f"\n⚠️ **重点排雷提醒**：文中提及的 **{'、'.join(high_risk)}** 当前已处近3年高位区（水温 ≥75°），大博主此时唱多极易让小白买在情绪高点，切忌一把梭哈接盘！")
            else:
                lines.append("\n✅ **初步体检结论**：文中提及标的整体未处于极端泡沫水位，但仍请按单行业 ≤15% 护栏分批定投，勿盲目重仓跟单。")
            lines.append("\n> 填入大模型 API Key 后，还可让 AI 进一步拆解博主逻辑漏洞并给出 0–100 可信度评分。")
            return {"mode": "rule_fallback", "matched_sectors": matched, "content": "\n".join(lines)}

        fact_block = "\n".join(
            f"- {m['sector']}({m['etf_code']} / 支付宝{m['alipay_code']}): 3年水温={m['temperature']}°, 1日={m['change_1d_pct']:+.2f}%, 5日={m['return_5d_pct']:+.2f}%, 20日={m['return_20d_pct']:+.2f}%, 盘中折算量比={m['volume_ratio']}x, 状态={m['tag']}"
            for m in matched
        ) or "未匹配到具体内置赛道，请结合金融常识判断。"

        system_prompt = (
            "你是一位极其冷静客观的买方投研总监，专门帮基金小白检验大博主/投行研报的真实含金量，防止小白高位接盘。"
            "请结合下方本机实时量化事实，按以下 4 点简明输出：\n"
            "1. **博主/研报核心观点提炼**\n"
            "2. **客观数据照妖镜（对比 3 年水温、20 日涨幅与放量情况，判断是否已在高位）**\n"
            "3. **逻辑漏洞与潜在风险**\n"
            "4. **给小白的最终操作结论（可小额分批 / 放入蹲坑观察池等回调 / 警惕接盘不跟）**"
        )
        user_prompt = f"【用户粘贴的大V/研报原文】\n{text[:3000]}\n\n【本机客观量化对照数据】\n{fact_block}"
        try:
            reply = self._call_llm(config, system_prompt, user_prompt, temperature=0.25)
            return {"mode": "llm", "matched_sectors": matched, "content": reply}
        except Exception as exc:
            return {"mode": "error", "matched_sectors": matched, "content": f"大模型验真调用失败：{exc}"}

    def interpret_news(
        self, config: dict[str, Any], title: str, content: str, user_categories: list[str]
    ) -> dict[str, Any]:
        if not self._is_configured(config):
            return {
                "mode": "rule_fallback",
                "content": "请先在「AI 复盘与设置」页面配置任意大模型 API Key（如 DeepSeek/Gemini/本地 Ollama），即可一键生成这条快讯对场外 ETF 持有者的白话解读。",
            }
        system_prompt = (
            "你是服务基金小白的财经翻译官。请用 3 句极简大白话解读这条财经快讯："
            "① 这件事核心发生了什么；② 属于短期情绪噪音还是中长期逻辑变化；③ 对支付宝场外ETF定投者（T+1，7天赎回费）有什么实际建议。"
        )
        user_prompt = f"用户关注/持有板块：{', '.join(user_categories) or '全品类宽基与全球ETF'}\n新闻标题：{title}\n新闻内容：{content}"
        try:
            text = self._call_llm(config, system_prompt, user_prompt, temperature=0.25)
            return {"mode": "llm", "content": text}
        except Exception as exc:
            return {"mode": "error", "content": f"解读失败：{exc}"}


ai_service = AICopilotService()
