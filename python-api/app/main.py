r"""
FastAPI 入口 —— RAG 问答服务（混合检索 + Rerank + LLM 生成/引用/拒答）

启动：
    cd D:\campus-rag\python-api
    venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000

访问：http://localhost:8000/docs

环境变量：
    DASHSCOPE_API_KEY   阿里云百炼 key（不设则用 Mock 生成，仅展示引用结构）
"""
import json
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.intent import detect_intent
from core.notice_lister import list_notices
from core.llm_rewriter import LLMRewriter, understand_query

app = FastAPI(title="深圳大学计软学院 RAG 问答系统")

# ---------- 全局状态 ----------
_engine = {}


def _get_engine():
    if _engine:
        return _engine
    print("初始化 RAG 引擎...")
    from core.chunker import StructureAwareChunker
    from core.retriever import HybridRetriever
    from core.generator import LLMGenerator
    from core.rewriter import RuleBasedRewriter

    data_path = Path(__file__).resolve().parent.parent / "data" / "mock" / "notices_50.json"
    if not data_path.exists():
        data_path = Path(__file__).resolve().parent.parent / "data" / "mock" / "mock_notices.json"
    print("  加载数据:", data_path)

    with open(data_path, "r", encoding="utf-8") as f:
        notices = json.load(f)
    print("  公告数:", len(notices))

    chunker = StructureAwareChunker(500)
    chunks = []
    for n in notices:
        chunks.extend(chunker.chunk_document(n))
    print("  切块数:", len(chunks))

    retriever = HybridRetriever(enable_vector=True, enable_rerank=True)
    retriever.build_index(chunks)
    print("  混合索引（BM25 + 向量 + Rerank）构建完成")

    _engine["retriever"] = retriever
    _engine["generator"] = LLMGenerator()
    _engine["rewriter"] = RuleBasedRewriter()
    _engine["llm_rewriter"] = LLMRewriter()
    _engine["chunks"] = chunks
    return _engine


class QueryReq(BaseModel):
    query: str
    top_k: int = 5
    threshold: float = 0.95  # rerank_score 拒答阈值（calibrate_threshold.py 标定，含 Query Rewrite）


@app.on_event("startup")
async def startup():
    _get_engine()


def _retrieved_payload(results):
    """把检索结果裁成前端展示用的精简结构（两个接口共用）"""
    return [
        {
            "chunk_id": c["chunk_id"],
            "doc_id": c.get("doc_id", ""),
            "title": c["title"],
            "publisher": c.get("publisher", ""),
            "publish_time": c.get("publish_time", ""),
            "source": c.get("source", ""),
            "content_snippet": c["content"][:200] + ("..." if len(c["content"]) > 200 else ""),
            "vector_score": round(c.get("vector_score", 0.0), 4) if "vector_score" in c else None,
            "rerank_score": round(c.get("rerank_score", 0.0), 4) if "rerank_score" in c else None,
        }
        for c in results
    ]


@app.post("/api/rag/query")
async def rag_query(req: QueryReq):
    eng = _get_engine()
    retriever = eng["retriever"]
    generator = eng["generator"]
    rewriter = eng["rewriter"]

    # 0. 查询理解：LLM 优先整理需求（改写 + 意图 + 主题），规则兜底
    u = understand_query(req.query, eng["llm_rewriter"], rewriter)

    # 0.5 意图分流：列表式查询（"最近有讲座吗"）走公告聚合，不走单文档阈值+LLM
    if u["intent"] == "list":
        lst = list_notices(
            retriever, u["candidates"], req.query,
            top_k=max(req.top_k * 2, 10), topic=u["topic"],
        )
        return {
            "query": req.query,
            "intent": "list",
            "rewritten_query": u["rewritten"],
            "rewrite_used": u["used"],
            "answer": lst["answer"],
            "citations": [],
            "notices": lst["notices"],
            "confidence": lst["confidence"],
            "should_reject": lst["should_reject"],
            "hallucination_risk": False,
            "retrieved": [],
        }

    # 1. 混合检索 + 置信度（多候选取最优）
    out = retriever.retrieve_best(u["candidates"], top_k=req.top_k)
    results = out["results"]
    confidence = out["confidence"]

    # 2. 生成（内部做阈值拒答 + 强制引用）
    gen = generator.generate(
        query=req.query,
        retrieved=results,
        threshold=req.threshold,
        confidence=confidence,
    )

    return {
        "query": req.query,
        "intent": "qa",
        "rewritten_query": out.get("query_used", req.query),
        "rewrite_used": u["used"],
        "answer": gen["answer"],
        "citations": gen["citations"],
        "confidence": gen["confidence"],
        "should_reject": gen["should_reject"],
        "hallucination_risk": gen["hallucination_risk"],
        "retrieved": _retrieved_payload(results),
    }


@app.post("/api/rag/query/stream")
def rag_query_stream(req: QueryReq):
    """流式问答（SSE），解决"要等十几秒才见字"的体验问题

    事件序列：
        meta      {rewritten_candidates, threshold}       立刻返回（改写是纯规则，几十毫秒）
        retrieval {rewritten_query, confidence}            检索完成，告知实际用哪句检索、置信度多少
        delta     {text}                                   答案增量，逐段追加
        reject    {answer, confidence}                     低于阈值直接拒答，不调用大模型
        done      {answer, citations, confidence, should_reject, hallucination_risk, retrieved}
        error     {message}                                生成过程出错

    关键点：检索（CPU 上 bge-reranker 每次约 5 秒）也必须放在生成器内部，
    否则 meta 会等到检索完才发出去，流式的"首屏反馈"就废了。

    注意：同步生成器 + StreamingResponse，Starlette 会放到线程池执行，
    避免阻塞事件循环（dashscope 的流式读取是阻塞 IO）。
    """
    eng = _get_engine()
    retriever = eng["retriever"]
    generator = eng["generator"]
    rewriter = eng["rewriter"]

    # 改写是纯规则匹配，几十毫秒，可以放在响应头之前算
    rw = rewriter.rewrite(req.query)
    intent = detect_intent(req.query)

    def sse(obj) -> str:
        return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"

    def event_gen():
        # ① 立刻反馈：告诉前端系统打算按哪些问法去检索
        yield sse({
            "type": "meta",
            "query": req.query,
            "intent": intent,
            "rewritten_candidates": rw["candidates"],
            "threshold": req.threshold,
        })

        # ①.5 LLM 查询理解（慢，放生成器内不阻塞首屏 meta）：改写 + 意图 + 主题，规则兜底
        u = understand_query(req.query, eng["llm_rewriter"], rewriter)
        final_intent = u["intent"]

        # 列表式查询：公告聚合应答，不做单文档阈值拒答，也不调用 LLM 生成
        if final_intent == "list":
            lst = list_notices(
                retriever, u["candidates"], req.query,
                top_k=max(req.top_k * 2, 10), topic=u["topic"],
            )
            yield sse({
                "type": "retrieval",
                "intent": "list",
                "rewritten_query": u["rewritten"],
                "rewrite_used": u["used"],
                "confidence": lst["confidence"],
                "chunk_count": len(lst["notices"]),
            })
            if lst["should_reject"]:
                yield sse({"type": "reject", "answer": lst["answer"], "confidence": lst["confidence"]})
            else:
                yield sse({"type": "delta", "text": lst["answer"]})
            yield sse({
                "type": "done",
                "answer": lst["answer"],
                "citations": [],
                "notices": lst["notices"],
                "confidence": lst["confidence"],
                "should_reject": lst["should_reject"],
                "hallucination_risk": False,
                "rewritten_query": u["rewritten"],
                "retrieved": [],
                "intent": "list",
            })
            return

        # ② 检索（慢，约 5 秒/候选，但已有提前结束）
        out = retriever.retrieve_best(u["candidates"], top_k=req.top_k)
        results = out["results"]
        confidence = float(out.get("confidence") or 0.0)
        used_query = out.get("query_used", req.query)

        yield sse({
            "type": "retrieval",
            "rewritten_query": used_query,
            "rewrite_used": u["used"],
            "confidence": round(confidence, 3),
            "chunk_count": len(results),
        })

        # ③ 低于阈值：直接拒答，不调模型（这是流式场景下"秒回"的情形）
        if not results or confidence < req.threshold:
            rejected = generator._reject_answer(confidence)
            yield sse({
                "type": "reject",
                "answer": rejected["answer"],
                "confidence": rejected["confidence"],
            })
            yield sse({
                "type": "done",
                "answer": rejected["answer"],
                "citations": [],
                "confidence": rejected["confidence"],
                "should_reject": True,
                "hallucination_risk": True,
                "rewritten_query": used_query,
                "retrieved": [],
            })
            return

        # ④ 流式生成
        acc = ""
        try:
            for delta in generator.generate_stream(req.query, results):
                acc += delta
                yield sse({"type": "delta", "text": delta})
        except Exception as e:  # 外部模型调用失败：告知前端，不落库
            yield sse({"type": "error", "message": str(e)})
            return

        yield sse({
            "type": "done",
            "answer": acc,
            "citations": generator._extract_citations(acc, results),
            "confidence": round(confidence, 3),
            "should_reject": False,
            "hallucination_risk": False,
            "rewritten_query": used_query,
            "retrieved": _retrieved_payload(results),
        })

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/health")
async def health():
    eng = _get_engine()
    return {
        "status": "ok",
        "data_source": "notices_50.json" if eng.get("chunks") else "not_ready",
        "chunk_count": len(eng.get("chunks", [])),
        "llm": eng["generator"].model if eng["generator"].use_llm else "mock",
        "rerank": eng["retriever"].enable_rerank,
        "rewrite": "llm+rule",
    }
