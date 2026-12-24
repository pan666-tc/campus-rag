"""
企业微信只读接口加载器：拿到企微授权后在此填入真实逻辑。
接口文档参考：https://developer.work.weixin.qq.com/document
"""
from typing import List, Dict, Optional
from .base import BaseDataLoader


class WechatComDataLoader(BaseDataLoader):
    """后期切换：真实企微公文通 API"""

    def __init__(self, api_base: str = "", api_key: str = "", corp_id: str = ""):
        self.api_base = api_base
        self.api_key = api_key
        self.corp_id = corp_id

    def load_notices(self) -> List[Dict]:
        """
        TODO: 拿到企微只读接口后实现
        1. 调企微 API 拉取历史消息列表
        2. 过滤出「校园公文通」应用的消息
        3. 解析正文 HTML → 纯文本
        4. 下载附件 → 调 pdfplumber/python-docx 解析
        5. 按 BaseDataLoader 格式返回
        """
        raise NotImplementedError("企微 API 待接入，当前请改用 MockDataLoader")
