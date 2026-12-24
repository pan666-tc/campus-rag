"""
结构感知分块：针对公文「条款化」特点，保留标题-条款上下文完整性。
对比传统定长切块，显著提升检索 Recall。
"""
import hashlib
import re
from typing import List, Dict


def _uid(notice: Dict) -> str:
    """文档唯一标识：doc_id + 标题哈希前6位。
    仿真数据存在 doc_id 重复（同日期同分类多篇公告共用 doc_id），
    直接拿 doc_id 拼 chunk_id 会导致不同文档的 chunk_id 碰撞。"""
    h = hashlib.md5(notice["title"].encode("utf-8")).hexdigest()[:6]
    return f"{notice['doc_id']}#{h}"


class StructureAwareChunker:
    """结构感知切块：按条款标题分割 + 超长条款再按长度切"""

    # 公文常见条款标题正则
    SECTION_PATTERNS = [
        r"^[一二三四五六七八九十]+[、.．]",   # 一、二、三、
        r"^第[一二三四五六七八九十]+条",       # 第一条、第二条
        r"^\d+[、.．)]",                      # 1. 2. 3. / 1) 2)
        r"^[（(]\d+[）)]",                    # （1）（2）
        r"^[A-Za-z][、.．)]",                 # A. B. C.
    ]

    def __init__(self, max_chunk_size: int = 500, overlap: int = 50):
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap

    def chunk_document(self, notice: Dict) -> List[Dict]:
        """切单篇公告：先切正文，再切每个附件，统一返回带元数据的块"""
        chunks: List[Dict] = []

        # 正文
        body_chunks = self._split_by_structure(notice["body"], source="body", notice=notice)
        chunks.extend(body_chunks)

        # 附件
        for att in notice.get("attachments", []):
            att_chunks = self._split_by_structure(
                att["text"], source=f"attachment:{att['file_name']}", notice=notice
            )
            chunks.extend(att_chunks)

        return chunks

    # ---------- 内部方法 ----------

    def _split_by_structure(self, text: str, source: str, notice: Dict) -> List[Dict]:
        """按条款标题分割，每个 section 过长再按长度切"""
        sections = self._split_into_sections(text)
        chunks: List[Dict] = []

        for sec_idx, sec_text in enumerate(sections):
            for chunk_idx, chunk_text in enumerate(self._split_by_length(sec_text)):
                chunks.append(self._make_chunk(notice, source, sec_idx, chunk_idx, chunk_text))
        return chunks

    def _split_into_sections(self, text: str) -> List[str]:
        """正则定位所有条款标题，按位置切片"""
        combined = "|".join(self.SECTION_PATTERNS)
        matches = list(re.finditer(combined, text, re.MULTILINE))

        if not matches:
            return [text.strip()]

        sections: List[str] = []
        # 导语（开头到第一个标题之间）
        first_start = matches[0].start()
        if first_start > 0:
            intro = text[:first_start].strip()
            if intro:
                sections.append(intro)

        # 各条款
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sections.append(text[start:end].strip())

        return sections

    def _split_by_length(self, text: str) -> List[str]:
        """处理超长 section：按 max_chunk_size + overlap 滑动窗口"""
        text = text.strip()
        if len(text) <= self.max_chunk_size:
            return [text]

        chunks: List[str] = []
        start = 0
        n = len(text)
        while start < n:
            end = min(start + self.max_chunk_size, n)
            chunks.append(text[start:end])
            # 已切到文末，直接结束（否则 start=end-overlap 可能等于 start 造成死循环）
            if end >= n:
                break
            start = end - self.overlap
        return chunks

    def _make_chunk(self, notice: Dict, source: str, sec_idx: int, chunk_idx: int, content: str) -> Dict:
        """构造带溯源元数据的 chunk"""
        return {
            "chunk_id": f"{_uid(notice)}_{source.replace(':','_')}_s{sec_idx}_c{chunk_idx}",
            "doc_id": notice["doc_id"],
            "uid": _uid(notice),
            "title": notice["title"],
            "publisher": notice["publisher"],
            "publish_time": notice["publish_time"],
            "source": source,      # "body" 或 "attachment:xxx.pdf"
            "section_idx": sec_idx,
            "content": content,
        }


class FixedSizeChunker:
    """传统定长切块（Baseline，用于消融实验对比）"""

    def __init__(self, max_chunk_size: int = 500, overlap: int = 50):
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap

    def chunk_document(self, notice: Dict) -> List[Dict]:
        # 分开切正文和每个附件（避免拍扁拼接爆内存）
        sources = [("body", notice["body"])]
        for i, att in enumerate(notice.get("attachments", [])):
            sources.append((f"attachment:{att.get('file_name','att'+str(i))}", att.get("text", "")))

        chunks: List[Dict] = []
        for src_name, text in sources:
            if not text or len(text.strip()) == 0:
                continue
            start = 0
            idx = 0
            while start < len(text):
                end = min(start + self.max_chunk_size, len(text))
                chunks.append({
                    "chunk_id": f"{_uid(notice)}_{src_name}_{idx}",
                    "doc_id": notice["doc_id"],
                    "uid": _uid(notice),
                    "title": notice["title"],
                    "publisher": notice["publisher"],
                    "publish_time": notice["publish_time"],
                    "source": src_name,
                    "section_idx": idx,
                    "content": text[start:end],
                })
                if end >= len(text):
                    break
                start = end - self.overlap
                idx += 1
        return chunks
