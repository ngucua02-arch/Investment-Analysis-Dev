"""Local Windows native OCR & Alipay holding screenshot parser (zero external API keys required)."""

from __future__ import annotations

import base64
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB

_WIN_OCR_PS = r"""
param([string]$ImgPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$lang = New-Object Windows.Globalization.Language('zh-Hans-CN')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { throw 'No Windows OCR language engine available' }
$res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
foreach ($line in $res.Lines) {
    Write-Output $line.Text
}
"""


def _detect_image_ext(raw: bytes) -> str | None:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if raw.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return ".webp"
    return None


def _clean_ocr_text(s: str) -> str:
    s = s.replace(" ", "").replace("\u3000", "")
    s = s.replace("，", ",").replace("．", ".").replace("·", ".").replace("。", ".")
    s = s.replace("－", "-").replace("—", "-").replace("–", "-")
    return s


def _parse_number_token(raw: str, allow_negative: bool = True) -> float | None:
    """Parse a numeric token from OCR text, tolerating common Chinese OCR digit substitutions."""
    s = _clean_ocr_text(raw)
    # Reject lines with zero real ASCII digits (e.g. Alipay info icon '(i)' misread as lone 'O')
    if not re.search(r"\d", s):
        return None
    # Leading Chinese '一' before digits is a very common OCR misread of minus sign '-'
    s = re.sub(r"^一(?=[0-9OoIl乙生])", "-", s)
    # Fix isolated Chinese digit lookalikes right before digits/decimals
    s = s.replace("乙", "2").replace("生", "4").replace("O", "0").replace("o", "0")
    s = s.replace(",", "")
    m = re.search(r"([+-]?\d+(?:\.\d+)?)" if allow_negative else r"(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def parse_alipay_ocr_lines(lines: list[str]) -> dict[str, Any]:
    """Extract fund_code, current_amount, profit_amount, cost_nav, shares, nav_price from Alipay asset detail OCR lines."""
    cleaned = [_clean_ocr_text(ln) for ln in lines if ln.strip()]
    joined = "\n".join(cleaned)

    # 1) 6-digit fund code (prefer line not looking like a time or pure large number with decimal)
    fund_code = ""
    for ln in cleaned:
        m = re.search(r"(?<!\d)(\d{6})(?!\d)", ln)
        if m:
            fund_code = m.group(1)
            break

    def find_after(
        keywords: tuple[str, ...],
        allow_neg: bool = False,
        reject_percent: bool = False,
        exclude_substrings: tuple[str, ...] = (),
    ) -> float | None:
        # Search each keyword in strict priority order across all lines (e.g. exact '持有收益(元)' before '持有收益')
        for kw in keywords:
            for i, ln in enumerate(cleaned):
                if kw not in ln:
                    continue
                if any(ex in ln for ex in exclude_substrings):
                    continue
                tail = ln.split(kw, 1)[1]
                tail_clean = re.sub(r"[（(][^）)]*[）)]", "", tail)
                if not (reject_percent and ("%" in tail_clean or "％" in tail_clean)):
                    val = _parse_number_token(tail_clean, allow_negative=allow_neg)
                    if val is not None:
                        return val
                for offset in (1, 2):
                    if i + offset < len(cleaned):
                        nxt = re.sub(r"[（(][^）)]*[）)]", "", cleaned[i + offset])
                        if any(stop in nxt for stop in ("收益", "金额", "成本", "份额", "净值", "涨幅", "详情")):
                            continue
                        if reject_percent and ("%" in nxt or "％" in nxt):
                            continue
                        val2 = _parse_number_token(nxt, allow_negative=allow_neg)
                        if val2 is not None:
                            return val2
        return None

    # Prefer top hero "金额(元)" or "持有金额"
    current_amount = find_after(("金额(元)", "金额（元）", "持有金额"), allow_neg=False, reject_percent=True)
    profit_amount = find_after(
        ("持有收益(元)", "持有收益（元）", "持有收益"),
        allow_neg=True,
        reject_percent=True,
        exclude_substrings=("收益率",),
    )
    cost_nav = find_after(("持仓成本价", "成本价"), allow_neg=False, reject_percent=True)
    shares = find_after(("持有份额", "可用份额"), allow_neg=False, reject_percent=True)
    nav_price = find_after(("基金净值", "最新净值", "单位净值"), allow_neg=False, reject_percent=True)

    # Extract nav_date if present like 基金净值2.3467(12-28)
    nav_date = ""
    m_dt = re.search(r"净值[^(\n（]*[（(](\d{2})[-一](\d{2})[）)]", joined)
    if m_dt:
        nav_date = f"{m_dt.group(1)}-{m_dt.group(2)}"

    # Cross-validate & self-heal OCR glitches using Alipay mathematical identities:
    # 1) current_amount = shares * nav_price
    # 2) cost_amount = current_amount - profit_amount ≈ shares * cost_nav
    reconciled_notes: list[str] = []

    if current_amount is not None and nav_price is not None and nav_price > 0:
        calc_shares = round(current_amount / nav_price, 2)
        if shares is None or shares <= 0 or abs(shares - calc_shares) / max(calc_shares, 1e-6) > 0.03:
            shares = calc_shares
            reconciled_notes.append(f"已按「金额 ÷ 净值」自动校对持有份额为 {shares}")

    cost_from_profit = (
        round(max(0.0, current_amount - profit_amount), 2)
        if (current_amount is not None and profit_amount is not None)
        else None
    )
    cost_from_shares = (
        round(shares * cost_nav, 2)
        if (shares is not None and cost_nav is not None and shares > 0 and cost_nav > 0)
        else None
    )
    cost_amount: float | None = None
    if cost_from_profit is not None and cost_from_shares is not None:
        # Prefer exact current - profit when consistent within 2% of shares * cost_nav; otherwise trust shares * cost_nav
        if abs(cost_from_profit - cost_from_shares) / max(cost_from_shares, 1.0) <= 0.02:
            cost_amount = cost_from_profit
        else:
            cost_amount = cost_from_shares
            profit_amount = round(current_amount - cost_amount, 2) if current_amount is not None else profit_amount
            reconciled_notes.append(f"已按「份额 × 成本价」自动校对投入成本为 {cost_amount}")
    elif cost_from_profit is not None:
        cost_amount = cost_from_profit
    elif cost_from_shares is not None:
        cost_amount = cost_from_shares

    if cost_nav is None and cost_amount is not None and shares is not None and shares > 0:
        cost_nav = round(cost_amount / shares, 4)
        reconciled_notes.append(f"已自动反算持仓成本价 {cost_nav}")

    if current_amount is None and shares is not None and nav_price is not None and shares > 0 and nav_price > 0:
        current_amount = round(shares * nav_price, 2)
        reconciled_notes.append(f"已按「份额 × 净值」反算持有金额 {current_amount}")

    if profit_amount is None and current_amount is not None and cost_amount is not None:
        profit_amount = round(current_amount - cost_amount, 2)

    return {
        "fund_code": fund_code,
        "current_amount": round(current_amount, 2) if current_amount is not None else None,
        "profit_amount": round(profit_amount, 2) if profit_amount is not None else None,
        "cost_amount": round(cost_amount, 2) if cost_amount is not None else None,
        "cost_nav": round(cost_nav, 4) if cost_nav is not None else None,
        "shares": round(shares, 2) if shares is not None else None,
        "nav_price": round(nav_price, 4) if nav_price is not None else None,
        "nav_date": nav_date,
        "reconciled_notes": reconciled_notes,
        "raw_lines": [ln.strip() for ln in lines if ln.strip()][:30],
    }


def run_windows_ocr_on_base64(image_base64: str) -> dict[str, Any]:
    """Decode base64 screenshot, run local Windows OCR with no console window, and parse Alipay fields."""
    payload = (image_base64 or "").strip()
    if "," in payload and payload.lower().startswith("data:image/"):
        payload = payload.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise ValueError("图片数据格式无效，请上传 PNG / JPG / WEBP 截图。") from exc

    if len(raw) == 0 or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("截图大小需在 8MB 以内。")
    ext = _detect_image_ext(raw)
    if not ext:
        raise ValueError("仅支持 PNG、JPG、WEBP 格式的支付宝截图。")

    tmp_img = None
    tmp_ps = None
    try:
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f_img:
            f_img.write(raw)
            tmp_img = Path(f_img.name)
        with tempfile.NamedTemporaryFile(suffix=".ps1", mode="w", encoding="utf-8", delete=False) as f_ps:
            f_ps.write(_WIN_OCR_PS)
            tmp_ps = Path(f_ps.name)

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp_ps), "-ImgPath", str(tmp_img)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=creation_flags,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "Windows OCR 调用失败").strip()
            logger.warning("Windows OCR failed: %s", err)
            raise RuntimeError(f"本机 OCR 识别失败：{err[:160]}")
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        return parse_alipay_ocr_lines(lines)
    finally:
        for p in (tmp_img, tmp_ps):
            if p and p.exists():
                try:
                    os.unlink(p)
                except OSError:
                    pass
