"""本地 JSON Mock 数据加载器：前期开发 + 预实验用。"""
import json
from pathlib import Path
from typing import List, Dict
from .base import BaseDataLoader


class MockDataLoader(BaseDataLoader):
    def __init__(self, mock_path: str = None):
        # 默认指向 data/mock/mock_notices.json（相对项目根）
        if mock_path is None:
            mock_path = str(Path(__file__).resolve().parent.parent.parent / "data" / "mock" / "mock_notices.json")
        self.mock_path = mock_path

    def load_notices(self) -> List[Dict]:
        with open(self.mock_path, "r", encoding="utf-8") as f:
            return json.load(f)
