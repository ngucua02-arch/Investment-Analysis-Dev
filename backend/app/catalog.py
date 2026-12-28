"""Built-in catalog of popular Alipay off-market ETF feeder funds and smart-money broad ETFs."""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class FundCatalogItem:
    fund_code: str
    fund_name: str
    category: str  # A股宽基 | 红利稳健 | 海外QDII | 行业主题 | 黄金商品 | 固收债基 | 混合/待确认
    share_class: str  # A | C | E
    etf_code: str  # 6-digit exchange ETF code (empty if unmapped)
    etf_market: str  # sh | sz | ''
    etf_name: str
    index_code: str
    index_name: str
    is_qdii: bool = False
    mapping_status: str = "confirmed"  # confirmed | inferred | unmapped

    @property
    def tencent_symbol(self) -> str:
        if not self.etf_code or not self.etf_market:
            return ""
        return f"{self.etf_market}{self.etf_code}"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["tencent_symbol"] = self.tencent_symbol
        return d


POPULAR_FUNDS: list[FundCatalogItem] = [
    # A股宽基
    FundCatalogItem("110020", "易方达沪深300ETF联接A", "A股宽基", "A", "510310", "sh", "沪深300ETF易方达", "000300", "沪深300"),
    FundCatalogItem("007339", "易方达沪深300ETF联接C", "A股宽基", "C", "510310", "sh", "沪深300ETF易方达", "000300", "沪深300"),
    FundCatalogItem("460300", "华泰柏瑞沪深300ETF联接A", "A股宽基", "A", "510300", "sh", "沪深300ETF华泰柏瑞", "000300", "沪深300"),
    FundCatalogItem("022430", "华夏中证A500ETF联接A", "A股宽基", "A", "512050", "sh", "A500ETF基金", "000510", "中证A500"),
    FundCatalogItem("022431", "华夏中证A500ETF联接C", "A股宽基", "C", "512050", "sh", "A500ETF基金", "000510", "中证A500"),
    FundCatalogItem("000059", "华夏中证500ETF联接A", "A股宽基", "A", "510500", "sh", "中证500ETF", "000905", "中证500"),
    FundCatalogItem("006165", "华夏中证500ETF联接C", "A股宽基", "C", "510500", "sh", "中证500ETF", "000905", "中证500"),
    FundCatalogItem("011860", "南方中证1000ETF联接A", "A股宽基", "A", "512100", "sh", "中证1000ETF", "000852", "中证1000"),
    FundCatalogItem("011861", "南方中证1000ETF联接C", "A股宽基", "C", "512100", "sh", "中证1000ETF", "000852", "中证1000"),
    FundCatalogItem("110026", "易方达创业板ETF联接A", "A股宽基", "A", "159915", "sz", "创业板ETF", "399006", "创业板指"),
    FundCatalogItem("004744", "易方达创业板ETF联接C", "A股宽基", "C", "159915", "sz", "创业板ETF", "399006", "创业板指"),
    FundCatalogItem("011612", "华夏上证科创板50ETF联接A", "A股宽基", "A", "588000", "sh", "科创50ETF", "000688", "科创50"),
    FundCatalogItem("011613", "华夏上证科创板50ETF联接C", "A股宽基", "C", "588000", "sh", "科创50ETF", "000688", "科创50"),
    FundCatalogItem("001051", "华夏上证50ETF联接A", "A股宽基", "A", "510050", "sh", "上证50ETF", "000016", "上证50"),
    # 红利稳健
    FundCatalogItem("007466", "华泰柏瑞红利低波ETF联接A", "红利稳健", "A", "512890", "sh", "红利低波ETF", "H30269", "中证红利低波"),
    FundCatalogItem("007467", "华泰柏瑞红利低波ETF联接C", "红利稳健", "C", "512890", "sh", "红利低波ETF", "H30269", "中证红利低波"),
    FundCatalogItem("008114", "天弘中证红利低波100联接A", "红利稳健", "A", "515100", "sh", "红利低波100ETF", "930955", "红利低波100"),
    FundCatalogItem("008115", "天弘中证红利低波100联接C", "红利稳健", "C", "515100", "sh", "红利低波100ETF", "930955", "红利低波100"),
    FundCatalogItem("012643", "招商中证红利ETF联接A", "红利稳健", "A", "515080", "sh", "中证红利ETF", "000922", "中证红利"),
    # 海外QDII
    FundCatalogItem("270042", "广发纳斯达克100ETF联接A", "海外QDII", "A", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
    FundCatalogItem("006479", "广发纳斯达克100ETF联接C", "海外QDII", "C", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
    FundCatalogItem("050025", "博时标普500ETF联接A", "海外QDII", "A", "513500", "sh", "标普500ETF", "SPX", "标普500", True),
    FundCatalogItem("006075", "博时标普500ETF联接C", "海外QDII", "C", "513500", "sh", "标普500ETF", "SPX", "标普500", True),
    FundCatalogItem("013402", "华夏恒生科技ETF联接A", "海外QDII", "A", "513180", "sh", "恒生科技指数ETF", "HSTECH", "恒生科技", True),
    FundCatalogItem("013403", "华夏恒生科技ETF联接C", "海外QDII", "C", "513180", "sh", "恒生科技指数ETF", "HSTECH", "恒生科技", True),
    FundCatalogItem("000071", "华夏恒生ETF联接A", "海外QDII", "A", "159920", "sz", "恒生ETF", "HSI", "恒生指数", True),
    # 行业主题
    FundCatalogItem("021533", "天弘半导体设备指数C", "行业主题", "C", "159516", "sz", "半导体设备ETF", "931743", "中证半导体材料设备"),
    FundCatalogItem("021532", "天弘半导体设备指数A", "行业主题", "A", "159516", "sz", "半导体设备ETF", "931743", "中证半导体材料设备"),
    FundCatalogItem("008281", "国泰CES半导体芯片ETF联接A", "行业主题", "A", "512760", "sh", "芯片ETF", "990001", "中华半导体芯片"),
    FundCatalogItem("008282", "国泰CES半导体芯片ETF联接C", "行业主题", "C", "512760", "sh", "芯片ETF", "990001", "中华半导体芯片"),
    FundCatalogItem("012733", "华夏中证人工智能ETF联接A", "行业主题", "A", "159819", "sz", "人工智能ETF", "930713", "CS人工智"),
    FundCatalogItem("012734", "华夏中证人工智能ETF联接C", "行业主题", "C", "159819", "sz", "人工智能ETF", "930713", "CS人工智"),
    FundCatalogItem("001594", "天弘中证银行ETF联接A", "行业主题", "A", "512800", "sh", "银行ETF", "399986", "中证银行"),
    FundCatalogItem("001595", "天弘中证银行ETF联接C", "行业主题", "C", "512800", "sh", "银行ETF", "399986", "中证银行"),
    FundCatalogItem("012414", "招商中证白酒指数A", "行业主题", "A", "512690", "sh", "酒ETF", "399997", "中证白酒"),
    FundCatalogItem("001550", "天弘中证医药100A", "行业主题", "A", "512010", "sh", "医药ETF", "000933", "中证医药"),
    # 黄金商品
    FundCatalogItem("000216", "华安黄金易ETF联接A", "黄金商品", "A", "518880", "sh", "黄金ETF", "AU9999", "上海金"),
    FundCatalogItem("000217", "华安黄金易ETF联接C", "黄金商品", "C", "518880", "sh", "黄金ETF", "AU9999", "上海金"),
    FundCatalogItem("000307", "易方达黄金ETF联接A", "黄金商品", "A", "159934", "sz", "黄金ETF易方达", "AU9999", "上海金"),
    # 固收债基
    FundCatalogItem("019524", "鹏扬中债30年期国债ETF联接A", "固收债基", "A", "511090", "sh", "30年国债ETF", "931567", "30年国债"),
    FundCatalogItem("019525", "鹏扬中债30年期国债ETF联接C", "固收债基", "C", "511090", "sh", "30年国债ETF", "931567", "30年国债"),
    FundCatalogItem("003376", "广发中债7-10年国开债A", "固收债基", "A", "511260", "sh", "十年国债ETF", "000140", "10年国债"),
]

CATALOG_BY_CODE: dict[str, FundCatalogItem] = {item.fund_code: item for item in POPULAR_FUNDS}

# National team / institutional broad-market ETF tracking basket
NATIONAL_TEAM_ETFS: list[dict[str, str]] = [
    {"etf_code": "510300", "etf_market": "sh", "name": "沪深300ETF(华泰柏瑞)", "role": "汇金核心主战场", "index_code": "000300"},
    {"etf_code": "510310", "etf_market": "sh", "name": "沪深300ETF(易方达)", "role": "大盘蓝筹主战场", "index_code": "000300"},
    {"etf_code": "510050", "etf_market": "sh", "name": "上证50ETF(华夏)", "role": "权重护盘风向标", "index_code": "000016"},
    {"etf_code": "510500", "etf_market": "sh", "name": "中证500ETF(南方)", "role": "中盘成长承接", "index_code": "000905"},
    {"etf_code": "512100", "etf_market": "sh", "name": "中证1000ETF(南方)", "role": "小盘流动性护盘", "index_code": "000852"},
    {"etf_code": "159915", "etf_market": "sz", "name": "创业板ETF(易方达)", "role": "成长风格风向标", "index_code": "399006"},
]

PORTFOLIO_TEMPLATES: dict[str, dict[str, Any]] = {
    "all_weather": {
        "name": "全天候稳健复利",
        "desc": "低回撤穿越牛熊，适合稳健型与新手打底",
        "weights": {
            "A股宽基": 25,
            "红利稳健": 20,
            "海外QDII": 15,
            "黄金商品": 15,
            "固收债基": 25,
            "行业主题": 0,
        },
    },
    "balanced_growth": {
        "name": "全球股债平衡进取",
        "desc": "中美宽基双核心 + 红利黄金债基对冲，攻守兼备",
        "weights": {
            "A股宽基": 30,
            "红利稳健": 15,
            "海外QDII": 25,
            "行业主题": 10,
            "黄金商品": 10,
            "固收债基": 10,
        },
    },
    "barbell_compound": {
        "name": "红利+科技哑铃策略",
        "desc": "一端高股息债基收息防守，一端科技/纳指弹性进攻",
        "weights": {
            "A股宽基": 20,
            "红利稳健": 25,
            "海外QDII": 20,
            "行业主题": 15,
            "黄金商品": 10,
            "固收债基": 10,
        },
    },
}

# Full-market 18-sector & broad ETF radar pool (with paired Alipay 6-digit off-market feeder codes)
MARKET_SECTOR_ETFS: list[dict[str, str]] = [
    {"etf_code": "510300", "etf_market": "sh", "name": "沪深300ETF", "sector": "大盘宽基", "alipay_code": "110020", "alipay_name": "易方达沪深300ETF联接A"},
    {"etf_code": "512050", "etf_market": "sh", "name": "中证A500ETF", "sector": "核心宽基", "alipay_code": "022430", "alipay_name": "华夏中证A500ETF联接A"},
    {"etf_code": "159915", "etf_market": "sz", "name": "创业板ETF", "sector": "成长宽基", "alipay_code": "110026", "alipay_name": "易方达创业板ETF联接A"},
    {"etf_code": "588000", "etf_market": "sh", "name": "科创50ETF", "sector": "硬科技宽基", "alipay_code": "011612", "alipay_name": "华夏科创50ETF联接A"},
    {"etf_code": "512890", "etf_market": "sh", "name": "红利低波ETF", "sector": "高股息红利", "alipay_code": "007466", "alipay_name": "华泰柏瑞红利低波联接A"},
    {"etf_code": "159516", "etf_market": "sz", "name": "半导体设备ETF", "sector": "半导体设备", "alipay_code": "021533", "alipay_name": "天弘半导体设备指数C"},
    {"etf_code": "512480", "etf_market": "sh", "name": "半导体ETF", "sector": "半导体芯片", "alipay_code": "008281", "alipay_name": "国泰CES半导体芯片联接A"},
    {"etf_code": "159819", "etf_market": "sz", "name": "人工智能ETF", "sector": "人工智能AI", "alipay_code": "012733", "alipay_name": "华夏中证人工智能联接A"},
    {"etf_code": "562500", "etf_market": "sh", "name": "机器人ETF", "sector": "人形机器人", "alipay_code": "018344", "alipay_name": "华夏中证机器人ETF联接A"},
    {"etf_code": "512880", "etf_market": "sh", "name": "证券ETF", "sector": "非银券商", "alipay_code": "008590", "alipay_name": "天弘中证全指证券联接A"},
    {"etf_code": "512800", "etf_market": "sh", "name": "银行ETF", "sector": "国有银行", "alipay_code": "001594", "alipay_name": "天弘中证银行ETF联接A"},
    {"etf_code": "512400", "etf_market": "sh", "name": "有色金属ETF", "sector": "有色资源", "alipay_code": "004432", "alipay_name": "南方中证申万有色联接A"},
    {"etf_code": "512660", "etf_market": "sh", "name": "军工ETF", "sector": "国防军工", "alipay_code": "004698", "alipay_name": "广发中证军工ETF联接A"},
    {"etf_code": "512010", "etf_market": "sh", "name": "医药ETF", "sector": "医药医疗", "alipay_code": "001550", "alipay_name": "天弘中证医药100A"},
    {"etf_code": "512690", "etf_market": "sh", "name": "酒ETF", "sector": "食品白酒", "alipay_code": "012414", "alipay_name": "招商中证白酒指数A"},
    {"etf_code": "513180", "etf_market": "sh", "name": "恒生科技ETF", "sector": "港股科技", "alipay_code": "013402", "alipay_name": "华夏恒生科技联接A"},
    {"etf_code": "513100", "etf_market": "sh", "name": "纳指ETF", "sector": "美股科技", "alipay_code": "270042", "alipay_name": "广发纳斯达克100联接A"},
    {"etf_code": "518880", "etf_market": "sh", "name": "黄金ETF", "sector": "黄金避险", "alipay_code": "000216", "alipay_name": "华安黄金易ETF联接A"},
]

# Personal risk profiles for beginner customization
RISK_PROFILES: dict[str, dict[str, Any]] = {
    "conservative": {
        "label": "保守求稳",
        "max_drawdown_tolerance": 10,
        "desc": "以低波动收息和保本增值为主，最大回撤容忍 ≤10%",
        "template_key": "all_weather",
        "stop_profit_pct": 15.0,
        "trailing_stop_pct": 5.0,
        "max_sector_weight_pct": 10.0,
        "valuation_boost_low": 1.2,
    },
    "balanced": {
        "label": "稳健复利",
        "max_drawdown_tolerance": 20,
        "desc": "股债黄金全球均衡，穿越牛熊稳步复利，回撤容忍 ≤20%",
        "template_key": "balanced_growth",
        "stop_profit_pct": 25.0,
        "trailing_stop_pct": 8.0,
        "max_sector_weight_pct": 15.0,
        "valuation_boost_low": 1.4,
    },
    "aggressive": {
        "label": "进取高弹",
        "max_drawdown_tolerance": 30,
        "desc": "承受较大波动换取更高长期弹性，适合 3 年以上闲钱",
        "template_key": "barbell_compound",
        "stop_profit_pct": 35.0,
        "trailing_stop_pct": 10.0,
        "max_sector_weight_pct": 20.0,
        "valuation_boost_low": 1.6,
    },
}

# High-volatility categories that must enforce single-position caps for beginners
HIGH_VOLATILITY_CATEGORIES = {"行业主题", "混合/待确认"}


def detect_share_class(fund_name: str) -> str:
    clean = (fund_name or "").strip().upper()
    m = re.search(r"([ACE])\s*$", clean)
    if m:
        return m.group(1)
    if "C类" in clean:
        return "C"
    if "E类" in clean:
        return "E"
    return "A"


def infer_etf_market(etf_code: str) -> str:
    c = (etf_code or "").strip()
    if not c:
        return ""
    return "sh" if c.startswith(("5", "6")) else "sz"


def infer_mapping_from_name(
    fund_code: str,
    fund_name: str,
    fund_type: str = "",
) -> dict[str, Any]:
    """Infer off-market fund category & benchmark ETF safely. NEVER silently mis-maps unknown funds to CSI 300."""
    if fund_code in CATALOG_BY_CODE:
        return CATALOG_BY_CODE[fund_code].to_dict()

    name = (fund_name or "").strip()
    is_unknown_name = (not name) or name.startswith("场外基金 ")
    share_class = detect_share_class(name)

    if is_unknown_name:
        return FundCatalogItem(
            fund_code=fund_code,
            fund_name=f"未识别基金 {fund_code}",
            category="混合/待确认",
            share_class=share_class,
            etf_code="",
            etf_market="",
            etf_name="待确认关联 ETF",
            index_code="",
            index_name="",
            is_qdii=False,
            mapping_status="unmapped",
        ).to_dict()

    # Ordered from specific sub-sectors to broad indices to prevent false matches
    rules = [
        ("半导体设备", "行业主题", "159516", "sz", "半导体设备ETF", "931743", "中证半导体材料设备", False),
        ("半导体材料", "行业主题", "159516", "sz", "半导体设备ETF", "931743", "中证半导体材料设备", False),
        ("半导体", "行业主题", "512480", "sh", "半导体ETF", "H30184", "中证全指半导体", False),
        ("芯片", "行业主题", "512760", "sh", "芯片ETF", "990001", "中华半导体芯片", False),
        ("人工智能", "行业主题", "159819", "sz", "人工智能ETF", "930713", "CS人工智", False),
        ("机器人", "行业主题", "562500", "sh", "机器人ETF", "H30590", "中证机器人", False),
        ("算力", "行业主题", "515880", "sh", "通信ETF", "931160", "中证全指通信设备", False),
        ("有色金属", "行业主题", "512400", "sh", "有色金属ETF", "000819", "中证申万有色", False),
        ("军工", "行业主题", "512660", "sh", "军工ETF", "399967", "中证军工", False),
        ("光伏", "行业主题", "515790", "sh", "光伏ETF", "931151", "中证光伏产业", False),
        ("新能源", "行业主题", "516160", "sh", "新能源ETF", "399808", "中证新能", False),
        ("证券", "行业主题", "512880", "sh", "证券ETF", "399975", "中证全指证券", False),
        ("券商", "行业主题", "512000", "sh", "券商ETF", "399975", "中证全指证券", False),
        ("银行", "行业主题", "512800", "sh", "银行ETF", "399986", "中证银行", False),
        ("白酒", "行业主题", "512690", "sh", "酒ETF", "399997", "中证白酒", False),
        ("消费", "行业主题", "159928", "sz", "消费ETF", "000932", "中证主要消费", False),
        ("恒生医疗", "海外QDII", "513060", "sh", "恒生医疗ETF", "HSHCI", "恒生医疗保健", True),
        ("恒生医药", "海外QDII", "513060", "sh", "恒生医疗ETF", "HSHCI", "恒生医疗保健", True),
        ("医药", "行业主题", "512010", "sh", "医药ETF", "000933", "中证医药", False),
        ("医疗", "行业主题", "512170", "sh", "医疗ETF", "399989", "中证医疗", False),
        ("港股通红利", "红利稳健", "513530", "sh", "港股通红利ETF", "930914", "港股通高股息", True),
        ("红利低波100", "红利稳健", "515100", "sh", "红利低波100ETF", "930955", "红利低波100", False),
        ("红利低波", "红利稳健", "512890", "sh", "红利低波ETF", "H30269", "中证红利低波", False),
        ("红利", "红利稳健", "515080", "sh", "中证红利ETF", "000922", "中证红利", False),
        ("高股息", "红利稳健", "515080", "sh", "中证红利ETF", "000922", "中证红利", False),
        ("沪深300", "A股宽基", "510300", "sh", "沪深300ETF", "000300", "沪深300", False),
        ("A500", "A股宽基", "512050", "sh", "A500ETF基金", "000510", "中证A500", False),
        ("中证500", "A股宽基", "510500", "sh", "中证500ETF", "000905", "中证500", False),
        ("中证1000", "A股宽基", "512100", "sh", "中证1000ETF", "000852", "中证1000", False),
        ("中证2000", "A股宽基", "563300", "sh", "中证2000ETF", "932000", "中证2000", False),
        ("创业板", "A股宽基", "159915", "sz", "创业板ETF", "399006", "创业板指", False),
        ("科创50", "A股宽基", "588000", "sh", "科创50ETF", "000688", "科创50", False),
        ("科创板", "A股宽基", "588000", "sh", "科创50ETF", "000688", "科创50", False),
        ("上证50", "A股宽基", "510050", "sh", "上证50ETF", "000016", "上证50", False),
        ("纳斯达克", "海外QDII", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
        ("纳指", "海外QDII", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
        ("标普", "海外QDII", "513500", "sh", "标普500ETF", "SPX", "标普500", True),
        ("恒生科技", "海外QDII", "513180", "sh", "恒生科技指数ETF", "HSTECH", "恒生科技", True),
        ("恒生", "海外QDII", "159920", "sz", "恒生ETF", "HSI", "恒生指数", True),
        ("日经", "海外QDII", "513520", "sh", "日经ETF", "N225", "日经225", True),
        ("黄金", "黄金商品", "518880", "sh", "黄金ETF", "AU9999", "上海金", False),
        ("30年国债", "固收债基", "511090", "sh", "30年国债ETF", "931567", "30年国债", False),
        ("30年期国债", "固收债基", "511090", "sh", "30年国债ETF", "931567", "30年国债", False),
        ("国债", "固收债基", "511260", "sh", "十年国债ETF", "000140", "10年国债", False),
        ("国开债", "固收债基", "511260", "sh", "十年国债ETF", "000140", "10年国债", False),
    ]
    for kw, cat, etf_c, mkt, etf_n, idx_c, idx_n, is_qdii in rules:
        if kw in name:
            return FundCatalogItem(
                fund_code, name, cat, share_class, etf_c, mkt, etf_n, idx_c, idx_n, is_qdii, "inferred"
            ).to_dict()

    # Category hint from official fund_type without guessing a wrong exchange ETF
    ft = fund_type or ""
    if "债" in ft or "债" in name:
        cat = "固收债基"
        is_qdii = False
    elif "QDII" in ft.upper():
        cat = "海外QDII"
        is_qdii = True
    elif "商品" in ft:
        cat = "黄金商品"
        is_qdii = False
    elif "指数" in ft:
        cat = "行业主题"
        is_qdii = False
    else:
        cat = "混合/待确认"
        is_qdii = False

    return FundCatalogItem(
        fund_code=fund_code,
        fund_name=name,
        category=cat,
        share_class=share_class,
        etf_code="",
        etf_market="",
        etf_name="待确认关联 ETF",
        index_code="",
        index_name="",
        is_qdii=is_qdii,
        mapping_status="unmapped",
    ).to_dict()
