"""公告列表检索与应答：服务「最近有讲座吗」「有哪些招聘会」这类列表式查询。

与单文档事实问答的区别：
    事实问答走 retrieve_best → 阈值拒答 → LLM 生成（强制引用）；
    列表检索走本模块 → 主题词标题匹配 + 块检索补充 → 按 doc_id 聚合成公告清单，
    不调用 LLM，因此没有生成幻觉面，也省掉 4~6 秒的远端生成耗时。

为什么以"标题匹配"为主而不是只看块级 rerank 分数：
    列表意图下，"某一场活动的具体安排"并不直接回答"有没有活动"，
    块级 rerank 分数天然偏低且区分度差（实测讲座类 0.17~0.31），
    单靠它会同时漏掉同类公告、放进泛召回噪声（实测"有哪些奖学金"混进招生简章）。
    而列表查询的本质是"找出这一类公告"，公告标题就是最直接、最确定的证据：
    标题含"奖学金"的就是奖学金公告，与问题措辞是否规范无关。
    因此：标题主题匹配 → 直接进清单；块检索只作补充，且用更高底线分过滤。
"""
import re
from typing import Dict, List

from core.intent import wants_recent

# 主题词 → 标题同义/近义词。用于把"比赛"扩展到"竞赛/大赛/杯"等真实标题用词。
_TOPIC_SYNONYMS: Dict[str, List[str]] = {
    "讲座": ["讲座", "沙龙", "报告会", "分享会", "论坛", "工作坊"],
    "招聘会": ["招聘会", "宣讲会", "双选会", "招聘", "就业指导"],
    "宣讲会": ["宣讲会", "招聘会", "双选会"],
    "比赛": ["比赛", "竞赛", "大赛", "杯", "选拔", "联赛"],
    "竞赛": ["竞赛", "比赛", "大赛", "杯", "选拔"],
    "奖学金": ["奖学金"],
    "助学金": ["助学金", "资助"],
    "活动": ["活动", "比赛", "竞赛", "晚会", "讲座", "招新", "运动会", "志愿服务"],
    "培训": ["培训", "党校", "团校"],
    "运动会": ["运动会", "校运会"],
    "晚会": ["晚会", "歌咏", "歌手"],
    "招新": ["招新", "招募"],
    "志愿者": ["志愿", "招募"],
}

# 块检索补充路径的底线分：比标题匹配弱一级的证据，所以要求更高，
# 避免"招生简章""合作协议"这类只是语义沾边的公告混进清单。
LIST_CHUNK_MIN_SCORE = 0.35

# 列表疑问/时间/语气词，剥离后剩下的即主题词
_NOISE_RE = re.compile(
    r"(最近|近期|最新|刚刚|这周|本周|目前|现在|学校|校园|咱们|我们|可以参加|能参加|"
    r"有哪些|有什么|有没有|有些什么|都是|相关的|相关|什么|哪些|吗|呢|吧|的|"
    r"请问|我想知道|告诉我|一下|有|是|？|\?|，|,|\.|。|\s)"
)


def extract_topic(query: str) -> str:
    """从列表式问句里剥出主题词：'最近有招聘会可以参加吗' → '招聘会'"""
    return _NOISE_RE.sub("", query or "").strip()


def _topic_keywords(topic: str) -> List[str]:
    """主题词 + 词表扩展；不在词表里就只用主题词本身"""
    if not topic:
        return []
    kws = [topic]
    for key, syns in _TOPIC_SYNONYMS.items():
        if key in topic:
            kws.extend(syns)
    # 去重保序
    seen, out = set(), []
    for k in kws:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def list_notices(
    retriever,
    candidates: List[str],
    query: str,
    top_k: int = 10,
    limit: int = 5,
    min_score: float = LIST_CHUNK_MIN_SCORE,
    topic: str = "",
) -> Dict:
    """返回公告清单与模板答案。

    两路证据合并：
      A. 标题主题匹配：公告标题含主题词/同义词即纳入，score 记 1.0（最强证据）
      B. 块检索补充：标题没命中、但正文相关的公告，按块级最高分 ≥ min_score 纳入
    同一公告标题只保留一条，A 路优先。

    topic：外部（LLM 查询理解）已抽好的主题词；为空则退回规则抽取 extract_topic。
    """
    topic = topic or extract_topic(query)
    keywords = _topic_keywords(topic)

    # ---- A 路：标题匹配（在已建索引的 chunks 上遍历）----
    # 聚合键用公告标题而不是 doc_id：仿真语料的 doc_id 按"日期+类别"命名，
    # 同类同天的多篇公告（国家奖学金/国家励志奖学金/院长奖学金）共用一个 doc_id，
    # 按 doc_id 聚合会把它们错误合并成一篇。标题才是真正唯一的公告标识。
    docs: Dict[str, Dict] = {}
    for c in retriever.chunks:
        title = c.get("title", "")
        if not title or not keywords or not any(kw in title for kw in keywords):
            continue
        if title not in docs:
            docs[title] = {
                "doc_id": c.get("doc_id") or c.get("chunk_id", ""),
                "title": title,
                "publisher": c.get("publisher", ""),
                "publish_time": c.get("publish_time", ""),
                "score": 1.0,
                "match": "title",
            }

    # ---- B 路：块检索补充（多候选，同公告取最高分）----
    # A 路命中已达返回上限时跳过：B 路分数必然低于标题匹配的 1.0，排不进清单，
    # 而单次块检索在 CPU 上要跑几秒精排，能省则省。
    if len(docs) < limit:
        for cand in candidates:
            if not cand:
                continue
            out = retriever.retrieve_with_confidence(cand, top_k=top_k)
            for c in out.get("results", []):
                title = c.get("title", "")
                if not title or title in docs:  # A 路已命中，不覆盖
                    continue
                score = float(c.get("rerank_score") or c.get("vector_score") or 0.0)
                if score < min_score:
                    continue
                docs[title] = {
                    "doc_id": c.get("doc_id") or c.get("chunk_id", ""),
                    "title": title,
                    "publisher": c.get("publisher", ""),
                    "publish_time": c.get("publish_time", ""),
                    "score": round(score, 4),
                    "match": "chunk",
                }

    notices = list(docs.values())
    # 排序：带"最近/最新"按发布时间，否则按相关度；同分时标题匹配优先
    if wants_recent(query):
        notices.sort(key=lambda d: (d["publish_time"], d["match"] == "title"), reverse=True)
    else:
        notices.sort(key=lambda d: (d["score"], d["match"] == "title"), reverse=True)
    notices = notices[:limit]

    if not notices:
        answer = (
            "未在校园公文通中找到相关公告。"
            "可以换个关键词再试，例如具体的活动类型（讲座、招聘会、比赛、培训）。"
        )
    else:
        sort_desc = "按发布时间排序" if wants_recent(query) else "按相关度排序"
        lines = [f"在校园公文通中找到 {len(notices)} 篇相关公告（{sort_desc}）：", ""]
        for i, n in enumerate(notices, 1):
            lines.append(f"{i}. 《{n['title']}》")
            lines.append(f"   发布方：{n['publisher']}　发布时间：{n['publish_time']}")
        lines.append("")
        lines.append("想看某一篇的具体安排（时间、地点、报名方式），直接问我那篇公告的内容即可。")
        answer = "\n".join(lines)

    confidence = max((n["score"] for n in notices), default=0.0)
    return {
        "answer": answer,
        "notices": notices,
        "topic": topic,
        "confidence": round(confidence, 4),
        "should_reject": len(notices) == 0,
    }
