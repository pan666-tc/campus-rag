"""LLM 查询理解：在检索打分之前，先用大模型把用户问题整理成规范检索式 + 意图。

为什么用 LLM 而不是纯规则：
    规则改写（rewriter.py）只能覆盖写进词表的模式，用户换个没覆盖的问法就失效，
    需要不断人工补词表。LLM 的语言理解能力与大模型同源自如，能识别绝大多数
    口语化、简称、错字、列表式问法，覆盖率远超手写规则。

安全性（为什么 LLM 整理需求不会引入幻觉）：
    「理解查询」是语言理解任务（把"饭卡丢了咋整"整理成"校园一卡通挂失补办"），
    是模型的强项；而「回答事实」才需要检索原文兜底。两者风险不同，
    所以把 LLM 放在检索前做理解是安全的，不等于让它凭空回答事实。

降级策略：
    LLM 调用失败 / 无密钥 / 输出解析失败 → 回退到规则改写 + 规则意图识别，
    保证系统在任何情况下都能工作，不引入新的单点故障。
"""
import json
import os
import re
from typing import Dict, List, Optional

from core.generator import _load_env_file
from core.intent import detect_intent
from core.rewriter import RuleBasedRewriter

# 查询理解 prompt：只让模型做"理解"，不让它回答事实
_UNDERSTAND_PROMPT = """你是校园公文通问答系统的查询理解模块。请把用户的问题整理成规范的检索查询，并判断意图类型。

要求：
1. 理解用户真实意图，把口语、简称、错别字整理成正式表述。
   例如：「饭卡丢了咋整」→「校园一卡通丢失挂失补办」；「保研复试什么时候」→「推荐免试研究生复试时间安排」。
2. 不要编造问题里不存在的内容，不要扩大或缩小问题的范围；不确定时就保留原句。
3. 判断意图类型：
   - qa：问某个具体事实（条件、时间、地点、流程、名额、电话、费用等）
   - list：问「有哪些 / 有没有 / 最近有什么」，期望得到一份公告清单
4. 仅当意图为 list 时，额外抽出主题词（如「讲座」「招聘会」「奖学金」「比赛」）。

严格输出 JSON，不要输出任何其他文字或 Markdown 标记：
{"intent":"qa 或 list","rewritten":"规范检索式","topic":"list 时的主题词，否则为空字符串"}"""


class LLMRewriter:
    """用 qwen-plus 做查询理解；use_llm=False 时完全走规则兜底"""

    def __init__(self, api_key: Optional[str] = None, model: str = "qwen-plus"):
        _load_env_file()
        self.api_key = api_key or os.environ.get("DASHSCOPE_API_KEY")
        self.model = os.environ.get("DASHSCOPE_MODEL") or model
        self.use_llm = bool(self.api_key)

    def understand(self, query: str) -> Optional[Dict]:
        """调 LLM 理解查询，成功返回结构化结果，失败返回 None（由调用方回退规则）"""
        if not self.use_llm or not (query or "").strip():
            return None
        try:
            import dashscope

            dashscope.api_key = self.api_key
            resp = dashscope.Generation.call(
                model=self.model,
                messages=[
                    {"role": "system", "content": _UNDERSTAND_PROMPT},
                    {"role": "user", "content": query.strip()},
                ],
                result_format="message",
                temperature=0.0,   # 改写要稳定，不要随机发挥
                max_tokens=200,    # 只输出一个短 JSON
            )
            if resp.status_code != 200:
                return None
            raw = resp.output.choices[0].message.content.strip()
            return self._parse(raw, query)
        except Exception:
            # 网络异常 / 超时 / 解析失败都按"理解失败"处理，回退规则
            return None

    @staticmethod
    def _parse(raw: str, query: str) -> Optional[Dict]:
        """从模型输出里提取 JSON 并校验字段"""
        text = raw.strip()
        if text.startswith("```"):
            text = text.strip("`\n")
            if text.startswith("json"):
                text = text[4:].strip()
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None

        intent = obj.get("intent") if obj.get("intent") in ("qa", "list") else "qa"
        rewritten = (obj.get("rewritten") or "").strip() or query.strip()
        topic = (obj.get("topic") or "").strip()
        # 候选：规范式在前，原句兜底（防止"改写更差"时退化）
        candidates: List[str] = []
        for c in [rewritten, query.strip()]:
            if c and c not in candidates:
                candidates.append(c)
        return {
            "intent": intent,
            "rewritten": rewritten,
            "topic": topic,
            "candidates": candidates,
            "used": "llm",
        }


def understand_query(query: str, llm_rewriter: LLMRewriter, rule_rewriter: RuleBasedRewriter) -> Dict:
    """统一查询理解入口：LLM 优先，规则兜底。

    返回结构（两个入口共用）：
        intent      "qa" / "list"
        candidates  检索候选问题列表
        topic       list 意图时的主题词（供公告列表标题匹配）
        used        "llm" / "rule"（本次实际走的理解方式，用于前端展示与对比实验）
        rewritten   实际整理后的检索式
    """
    # 环境变量可强制走规则，便于做"规则 vs LLM"对比实验
    mode = os.environ.get("REWRITE_MODE", "llm").lower()
    if mode != "rule":
        result = llm_rewriter.understand(query)
        if result is not None:
            return result

    # 规则兜底：规则改写 + 规则意图识别 + 规则主题抽取
    rw = rule_rewriter.rewrite(query)
    intent = detect_intent(query)
    topic = ""
    if intent == "list":
        from core.notice_lister import extract_topic

        topic = extract_topic(query)
    return {
        "intent": intent,
        "candidates": rw["candidates"],
        "topic": topic,
        "used": "rule",
        "rewritten": rw["candidates"][0] if rw["candidates"] else query,
    }
