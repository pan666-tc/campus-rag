"""
稠密向量索引：bge-large-zh-v1.5 + 内存余弦检索。

- 模型首次加载会从 HF 镜像下载（约 1.3GB），缓存到 models 目录（默认 D:/campus-rag/models）
- 向量存内存 numpy 数组，规模 < 10 万块时足够；后期可换 ChromaDB / Milvus
- embeddings 落盘缓存到 .cache/emb_<key>.npy，二次构建 0s 命中（跳过 encode）
- 输出字段与 BM25Index 对齐：vector_score（余弦相似度，0~1）
"""
import hashlib
import json
import os
from typing import List, Dict, Optional

import numpy as np

_MODEL_CACHE = {}


def _load_model(model_name: str, cache_dir: str):
    """进程内缓存模型，避免重复加载（加载一次约 20-40s）"""
    key = (model_name, cache_dir)
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]

    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name, cache_folder=cache_dir)
    _MODEL_CACHE[key] = model
    return model


class VectorIndex:
    """稠密向量索引：encode 所有块 → 存 numpy → 余弦检索"""

    def __init__(
        self,
        model_name: str = "BAAI/bge-large-zh-v1.5",
        cache_dir: Optional[str] = None,
        batch_size: int = 32,
        embed_cache_dir: Optional[str] = None,
    ):
        self.model_name = model_name
        self.cache_dir = cache_dir or r"D:\campus-rag\models"
        self.batch_size = batch_size
        # 向量缓存目录：存 embeddings.npy + chunks.json，避免每次重复 encode（CPU 约 400s）
        self.embed_cache_dir = embed_cache_dir or r"D:\campus-rag\python-api\.cache"

        self.model = None
        self.chunks: List[Dict] = []
        self.embeddings: Optional[np.ndarray] = None  # (n_chunks, dim), 已 L2 归一化

    # ---------- 构建 ----------

    def build(self, chunks: List[Dict]):
        """编码所有块。bge 建议给查询加指令前缀，文档不加。

        磁盘缓存：以 chunk 内容 + 模型名的 md5 为 key，
        命中则直接加载 .npy（跳过 encode），未命中则 encode 后写盘。
        """
        if not chunks:
            raise ValueError("chunks 为空，无法构建向量索引")

        self.model = _load_model(self.model_name, self.cache_dir)
        self.chunks = chunks

        cache_key = self._cache_key(chunks)
        cache_path = os.path.join(self.embed_cache_dir, f"emb_{cache_key}.npy")

        if os.path.exists(cache_path):
            try:
                self.embeddings = np.load(cache_path).astype("float32")
                return self
            except Exception:
                pass  # 缓存损坏则重新 encode

        texts = [self._doc_text(c) for c in chunks]
        self.embeddings = self.model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).astype("float32")

        try:
            os.makedirs(self.embed_cache_dir, exist_ok=True)
            np.save(cache_path, self.embeddings)
        except Exception:
            pass  # 写盘失败不影响使用（如只读环境）
        return self

    def _cache_key(self, chunks: List[Dict]) -> str:
        """缓存 key = 模型 + chunk 数量 + 各 chunk 文本的 md5"""
        h = hashlib.md5()
        h.update(self.model_name.encode())
        h.update(str(len(chunks)).encode())
        for c in chunks:
            h.update((c.get("chunk_id", "") + "|" + c.get("content", "")).encode("utf-8"))
        return h.hexdigest()[:12]

    # ---------- 检索 ----------

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """向量检索，返回带 vector_score（余弦相似度）的块"""
        if self.embeddings is None:
            raise RuntimeError("向量索引尚未构建，请先调用 build()")

        q_vec = self.model.encode(
            [self._query_text(query)],
            normalize_embeddings=True,
            show_progress_bar=False,
        ).astype("float32")[0]

        sims = self.embeddings @ q_vec  # 归一化后点积 = 余弦相似度
        ranked = np.argsort(-sims)[:top_k]
        return [{**self.chunks[i], "vector_score": float(sims[i])} for i in ranked]

    def search_with_scores(self, query: str, top_k: int = 5):
        """返回 (results, all_scores) —— all_scores 供动态阈值标定用"""
        if self.embeddings is None:
            raise RuntimeError("向量索引尚未构建，请先调用 build()")

        q_vec = self.model.encode(
            [self._query_text(query)],
            normalize_embeddings=True,
            show_progress_bar=False,
        ).astype("float32")[0]
        sims = self.embeddings @ q_vec
        ranked = np.argsort(-sims)[:top_k]
        return [{**self.chunks[i], "vector_score": float(sims[i])} for i in ranked], sims

    # ---------- 文本组织 ----------

    @staticmethod
    def _doc_text(chunk: Dict) -> str:
        """文档侧：标题 + 正文；标题带上能让检索更准"""
        title = chunk.get("title", "")
        content = chunk.get("content", "")
        return f"{title}\n{content}".strip() if title else content

    @staticmethod
    def _query_text(query: str) -> str:
        """bge 官方建议：中文查询加这个指令前缀，检索效果更好"""
        return f"为这个句子生成表示以用于检索相关文章：{query}"
