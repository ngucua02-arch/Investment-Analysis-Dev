"""Webhook push notifier (Feishu / WeCom / DingTalk / ServerChan / Bark / Custom) for 14:35 mobile alerts."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

NOTIFY_CHANNELS = {
    "feishu": {"label": "飞书群机器人", "hint": "https://open.feishu.cn/open-apis/bot/v2/hook/..."},
    "wecom": {"label": "企业微信群机器人", "hint": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."},
    "dingtalk": {"label": "钉钉群机器人", "hint": "https://oapi.dingtalk.com/robot/send?access_token=..."},
    "serverchan": {"label": "微信 Server酱", "hint": "https://sctapi.ftqq.com/SCTxxxx.send"},
    "bark": {"label": "iPhone Bark", "hint": "https://api.day.app/你的Key/"},
    "custom": {"label": "自定义 JSON Webhook", "hint": "https://your-webhook-endpoint"},
}


def validate_webhook_url(url: str) -> str:
    clean = (url or "").strip()
    if not clean:
        raise ValueError("请先填写有效的 Webhook 地址。")
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Webhook 地址必须以 http:// 或 https:// 开头且包含有效域名。")
    return clean


def mask_webhook_url(url: str) -> str:
    clean = (url or "").strip()
    if not clean:
        return ""
    if len(clean) <= 24:
        return clean[:8] + "****"
    return f"{clean[:20]}****{clean[-6:]}"


def format_today_plan_message(snapshot: dict[str, Any]) -> tuple[str, str]:
    """Build crisp plain-Chinese mobile alert title & body from V5 portfolio snapshot."""
    summary = snapshot.get("summary", {})
    diag = snapshot.get("diagnosis", {})
    today_plan = snapshot.get("today_plan", {})
    recovery = snapshot.get("recovery_plan", {})

    grade = diag.get("health_grade", "体检中")
    score = diag.get("health_score", summary.get("health_score", 0))
    title = f"复利罗盘 14:35 尾盘提醒｜体检 {score}分（{grade}）"

    lines = [
        f"总资产：¥{summary.get('total_amount', 0):,.2f}（累计 {summary.get('total_profit_pct', 0):+.2f}%）",
        f"今日估算：{summary.get('today_est_profit', 0):+,.2f} 元（{summary.get('today_est_pct', 0):+.2f}%）"
        if summary.get("today_est_is_live")
        else f"今日估算：{summary.get('today_est_status_text', '盘前/休市')}",
        f"结构体检：科技/高波动 {diag.get('tech_high_vol_weight_pct', 0)}% · 防守压舱 {diag.get('defensive_weight_pct', 0)}%",
        "",
        f"【{today_plan.get('headline', '今日操作单')}】",
    ]
    for st in today_plan.get("steps", []):
        lines.append(f"- [{st.get('badge', '')}] {st.get('title', '')}：{st.get('detail', '')}")

    losing = recovery.get("items", [])
    if losing:
        lines.append("")
        lines.append(f"【亏损回本提醒（{len(losing)} 只浮亏）】")
        for it in losing[:3]:
            lines.append(
                f"- {it['fund_name']}（亏 {it['loss_pct']}%，死拿需涨 +{it['need_rise_pct']}%）：{it['strategy_tag']}"
            )

    lines.append("")
    lines.append("提醒：支付宝每日 15:00 截止，赎回请避开持有不满 7 天（1.5% 惩罚费）份额。")
    return title, "\n".join(lines)


def send_webhook_notification(
    channel: str,
    webhook_url: str,
    title: str,
    body: str,
) -> dict[str, Any]:
    """Send formatted notification to configured webhook channel."""
    url = validate_webhook_url(webhook_url)
    ch = channel if channel in NOTIFY_CHANNELS else "custom"

    try:
        with httpx.Client(timeout=10.0) as client:
            if ch == "feishu":
                resp = client.post(url, json={"msg_type": "text", "content": {"text": f"{title}\n\n{body}"}})
            elif ch == "wecom":
                resp = client.post(url, json={"msg_type": "markdown", "markdown": {"content": f"### {title}\n{body}"}})
            elif ch == "dingtalk":
                resp = client.post(url, json={"msg_type": "text", "text": {"content": f"{title}\n\n{body}"}})
            elif ch == "serverchan":
                resp = client.post(url, data={"title": title, "desp": body})
            elif ch == "bark":
                resp = client.post(url, json={"title": title, "body": body})
            else:
                resp = client.post(url, json={"title": title, "text": body})

        if 200 <= resp.status_code < 300:
            # Also validate channel-specific JSON business error codes (P1 improvement)
            try:
                body_json = resp.json()
                if isinstance(body_json, dict):
                    if ch == "feishu" and body_json.get("code", body_json.get("StatusCode", 0)) not in (0, None):
                        return {"ok": False, "message": f"飞书接口返回业务错误：{body_json.get('msg') or body_json}"}
                    if ch in ("wecom", "dingtalk") and body_json.get("errcode", 0) not in (0, None):
                        return {"ok": False, "message": f"渠道返回业务错误：{body_json.get('errmsg') or body_json}"}
                    if ch == "serverchan" and body_json.get("code", 0) not in (0, None):
                        return {"ok": False, "message": f"Server酱返回业务错误：{body_json.get('message') or body_json}"}
                    if ch == "bark" and body_json.get("code", 200) not in (200, None):
                        return {"ok": False, "message": f"Bark 返回业务错误：{body_json.get('message') or body_json}"}
            except ValueError:
                pass
            return {"ok": True, "message": f"推送成功（HTTP {resp.status_code}），请在手机端查看消息。"}
        return {"ok": False, "message": f"推送返回异常（HTTP {resp.status_code}）：{resp.text[:120]}"}
    except Exception as exc:
        logger.warning("Webhook push failed (%s): %s", ch, exc)
        return {"ok": False, "message": f"推送失败，请检查网络或 Webhook 地址：{exc}"}
