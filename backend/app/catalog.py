"""Built-in catalog of popular Alipay off-market ETF feeder funds and smart-money broad ETFs."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class FundCatalogItem:
    fund_code: str
    fund_name: str
    category: str  # A股宽基 | 红利稳健 | 海外QDII | 行业主题 | 黄金商品 | 固收债基
    share_class: str  # A | C
    etf_code: str  # 6-digit exchange ETF code
    etf_market: str  # sh | sz
    etf_name: str
    index_code: str  # CSI/benchmark code if available
    index_name: str
    is_qdii: bool = False

    @property
    def tencent_symbol(self) -> str:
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


def infer_mapping_from_name(fund_code: str, fund_name: str) -> dict[str, Any]:
    """Best-effort mapping for arbitrary 6-digit off-market fund codes not in POPULAR_FUNDS."""
    if fund_code in CATALOG_BY_CODE:
        return CATALOG_BY_CODE[fund_code].to_dict()

    name = fund_name or f"场外基金 {fund_code}"
    share_class = "C" if name.upper().endswith("C") else "A"
    rules = [
        ("沪深300", "A股宽基", "510300", "sh", "沪深300ETF", "000300", "沪深300", False),
        ("A500", "A股宽基", "512050", "sh", "A500ETF基金", "000510", "中证A500", False),
        ("中证500", "A股宽基", "510500", "sh", "中证500ETF", "000905", "中证500", False),
        ("中证1000", "A股宽基", "512100", "sh", "中证1000ETF", "000852", "中证1000", False),
        ("创业板", "A股宽基", "159915", "sz", "创业板ETF", "399006", "创业板指", False),
        ("科创", "A股宽基", "588000", "sh", "科创50ETF", "000688", "科创50", False),
        ("上证50", "A股宽基", "510050", "sh", "上证50ETF", "000016", "上证50", False),
        ("红利", "红利稳健", "512890", "sh", "红利低波ETF", "H30269", "中证红利低波", False),
        ("纳斯达克", "海外QDII", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
        ("纳指", "海外QDII", "513100", "sh", "纳指ETF", "NDX", "纳斯达克100", True),
        ("标普", "海外QDII", "513500", "sh", "标普500ETF", "SPX", "标普500", True),
        ("恒生科技", "海外QDII", "513180", "sh", "恒生科技ETF", "HSTECH", "恒生科技", True),
        ("恒生", "海外QDII", "159920", "sz", "恒生ETF", "HSI", "恒生指数", True),
        ("黄金", "黄金商品", "518880", "sh", "黄金ETF", "AU9999", "上海金", False),
        ("芯片", "行业主题", "512760", "sh", "芯片ETF", "990001", "半导体芯片", False),
        ("半导体", "行业主题", "512760", "sh", "芯片ETF", "990001", "半导体芯片", False),
        ("人工智能", "行业主题", "159819", "sz", "人工智能ETF", "930713", "CS人工智", False),
        ("医药", "行业主题", "512010", "sh", "医药ETF", "000933", "中证医药", False),
        ("医疗", "行业主题", "512010", "sh", "医药ETF", "000933", "中证医药", False),
        ("银行", "行业主题", "512800", "sh", "银行ETF", "399986", "中证银行", False),
        ("白酒", "行业主题", "512690", "sh", "酒ETF", "399997", "中证白酒", False),
        ("国债", "固收债基", "511090", "sh", "30年国债ETF", "931567", "30年国债", False),
        ("债", "固收债基", "511260", "sh", "十年国债ETF", "000140", "10年国债", False),
    ]
    for kw, cat, etf_c, mkt, etf_n, idx_c, idx_n, is_qdii in rules:
        if kw in name:
            return FundCatalogItem(
                fund_code, name, cat, share_class, etf_c, mkt, etf_n, idx_c, idx_n, is_qdii
            ).to_dict()

    return FundCatalogItem(
        fund_code, name, "A股宽基", share_class, "510300", "sh", "沪深300ETF华泰柏瑞", "000300", "沪深300", False
    ).to_dict()
