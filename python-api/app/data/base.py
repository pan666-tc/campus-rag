"""
统一数据接口：所有数据源（企微/公开集/Mock）必须实现这个 ABC。
后期切换企微 API 时只新增一个 WechatComLoader，其他代码零改动。
"""
from abc import ABC, abstractmethod
from typing import List, Dict


class BaseDataLoader(ABC):
    """公文通公告统一加载接口"""

    @abstractmethod
    def load_notices(self) -> List[Dict]:
        """
        返回标准化公告列表，每篇结构固定为：
        {
          "doc_id":       str         # 唯一ID，如 "2026-11-05-bursary"
          "title":        str         # 公告标题
          "publisher":    str         # 发布方，如 "学工 | 管理学院"
          "publish_time": str         # 发布时间，如 "2026-11-05 20:53:47"
          "category":     str         # 分类标签
          "body":         str         # 公告正文纯文本
          "attachments":  List[Dict]  # 附件解析后的文本
            [{"file_name": str, "text": str}, ...]
        }
        """
        raise NotImplementedError
