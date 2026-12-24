"""数据源切换配置：改这一个字符串就能切换企微 / Mock / 公开集。"""
from pathlib import Path

# ===== 切换数据源：mock → wechat → public =====
DATA_SOURCE = "mock"

# 项目根 = app/ 的上一级（python-api/）
PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)

DATA_CONFIG = {
    "mock": {
        "loader": "MockDataLoader",
        "mock_path": str(Path(PROJECT_ROOT) / "data" / "mock" / "mock_notices.json"),
    },
    "wechat": {
        "loader": "WechatComDataLoader",
        "api_base": "https://qyapi.weixin.qq.com/cgi-bin",
        "api_key": "",
        "corp_id": "",
    },
}


def get_loader():
    """工厂函数：根据 DATA_SOURCE 返回对应 loader 实例"""
    from data.mock_loader import MockDataLoader
    from data.wechat_loader import WechatComDataLoader

    source = DATA_SOURCE
    cfg = DATA_CONFIG[source]
    if source == "mock":
        return MockDataLoader(mock_path=cfg["mock_path"])
    elif source == "wechat":
        return WechatComDataLoader(
            api_base=cfg["api_base"],
            api_key=cfg["api_key"],
            corp_id=cfg["corp_id"],
        )
    else:
        raise ValueError(f"未知数据源: {source}")
