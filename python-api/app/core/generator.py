"""
防幻觉 + 强制引用的 LLM 生成器。

- 可信度：默认用 Cross-encoder rerank_score top-1（calibrate_threshold.py 标定，
  接入 Query Rewrite 后：正样本 0.9836~0.9997 / 负样本 0.0018~0.9306，阈值取 0.95）
- 拒答：confidence < threshold → 强制拒答，不调用 LLM
- 生成：有 dashscope API key → 调 qwen-plus；无 key → Mock 回答（仅展示引用结构）
"""
import os
import re
from pathlib import Path
from typing import List, Dict, Optional


def _env_candidates() -> List[Path]:
    """配置文件的候选位置：项目根 .env.local 优先，其次 python-api/.env.local"""
    here = Path(__file__).resolve()
    # generator.py 在 python-api/app/core/ 下
    return [
        here.parents[3] / ".env.local",  # 项目根 D:\campus-rag\.env.local
        here.parents[2] / ".env.local",  # python-api/.env.local
    ]


def _load_env_file() -> None:
    """从 .env.local 读取本地密钥（该文件已被 .gitignore 忽略）。

    - 不引入 python-dotenv，保持零额外依赖，只认最简单的 KEY=VALUE
    - 已存在的系统环境变量优先，避免覆盖用户显式配置
    """
    for env_path in _env_candidates():
        if not env_path.exists():
            continue
        try:
            # utf-8-sig：兼容 Windows 记事本可能写入的 BOM 头
            lines = env_path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and not os.environ.get(key):
                os.environ[key] = value


class LLMGenerator:
    """LLM 生成器：含可信度评估 + 强制引用 + 阈值拒答"""

    def __init__(
        self,
        dashscope_api_key: Optional[str] = None,
        model: str = "qwen-plus",
    ):
        # 优先级：显式传参 > 系统环境变量 > .env.local
        _load_env_file()
        self.api_key = dashscope_api_key or os.environ.get("DASHSCOPE_API_KEY")
        self.model = os.environ.get("DASHSCOPE_MODEL") or model
        self.use_llm = bool(self.api_key)

    # ---------- 主入口 ----------

    def generate(
        self,
        query: str,
        retrieved: List[Dict],
        threshold: float = 0.95,
        confidence: Optional[float] = None,
    ) -> Dict:
        """
        生成可信答案：先可信度评估 → 低于阈值拒答 → 高于阈值约束生成

        Args:
            query: 用户问题
            retrieved: 检索结果（带 title/content/publisher 等元数据）
            threshold: 拒答阈值（rerank_score，默认 0.95；标定区间见 calibrate_threshold.py）
            confidence: 外部传入的置信度；None 时从 retrieved 的 rerank_score（无则 vector_score）取 top-1

        返回结构（Java 业务端直接消费）：
        {
            "answer": "...",
            "citations": [...],
            "confidence": 0.xx,
            "should_reject": True/False,
            "hallucination_risk": True/False,
            "source_chunks": [...]
        }
        """
        # 1. 可信度评估
        if confidence is None:
            confidence = self._calc_confidence(retrieved)
        confidence = float(confidence or 0.0)

        # 2. 防幻觉阈值判断：低于阈值或没有任何可引用来源 → 拒答
        if confidence < threshold or not retrieved:
            return self._reject_answer(confidence)

        # 3. 约束生成
        answer = self._generate_answer(query, retrieved)
        citations = self._extract_citations(answer, retrieved)

        return {
            "answer": answer,
            "citations": citations,
            "confidence": round(confidence, 3),
            "should_reject": False,
            "hallucination_risk": False,
            "source_chunks": retrieved,
        }

    # ---------- 内部方法 ----------

    @staticmethod
    def _calc_confidence(retrieved: List[Dict]) -> float:
        """从检索结果的 top-1 取置信度：优先 rerank_score（Cross-encoder 分数），
        没有则回退到 vector_score（余弦）。"""
        if not retrieved:
            return 0.0
        top = retrieved[0]
        if "rerank_score" in top:
            return float(top["rerank_score"])
        if "vector_score" in top:
            return float(top["vector_score"])
        return 0.0

    def _reject_answer(self, confidence: float) -> Dict:
        """低于阈值：强制拒答"""
        return {
            "answer": "抱歉，未在校园公文通中找到与您问题相关的有效信息。请尝试调整关键词后重试。",
            "citations": [],
            "confidence": round(float(confidence), 3),
            "should_reject": True,
            "hallucination_risk": True,
            "source_chunks": [],
        }

    def _generate_answer(self, query: str, retrieved: List[Dict]) -> str:
        """
        生成答案：有 dashscope key → 调真实 LLM，否则用 Mock 回答
        """
        if self.use_llm:
            return self._call_dashscope(query, retrieved)

        # ---- Mock 生成：按 [n] 编号拼检索块，展示强制引用结构 ----
        mock_answer = "根据检索到的公文通信息，回答如下：\n\n"
        for i, c in enumerate(retrieved[:3]):
            snippet = c["content"][:200] + ("..." if len(c["content"]) > 200 else "")
            mock_answer += "[{}] 《{}》（{}）：{}\n".format(
                i + 1, c["title"], c["publisher"], snippet
            )
        mock_answer += "\n（以上为 Mock 生成答案，接入真实 LLM 后会由大模型自然融合并输出引用标记。）"
        return mock_answer

    def _build_prompt(self, query: str, retrieved: List[Dict]) -> tuple:
        """构造 (system, user) 两条消息，供一次性生成与流式生成复用

        prompt 设计要点（防"推断式幻觉"，这是本地实测踩出来的问题）：
            模型原本会在原文没写的地方"合理补全"，例如输出
            "虽未展开具体内容，但结合同类奖学金要求，可确认需满足…"，
            引用指向的原文其实并没有这句话。所以这里把"事实边界"写成硬约束：
            原文没写就必须说没写，且禁止跨文档联想。
        """
        context_lines = []
        for i, c in enumerate(retrieved):
            context_lines.append("[{}] 来源：{} - {}（{})\n{}".format(
                i + 1, c["title"], c["publisher"], c["publish_time"], c["content"][:300]
            ))
        context = "\n".join(context_lines)

        system_prompt = (
            "你是深圳大学校园公文通的可信问答助手。你的唯一信息来源是用户消息中的【参考内容】，"
            "不允许使用任何外部知识。"
        )

        user_prompt = (
            "请严格遵守以下规则作答：\n"
            "\n"
            "【事实边界】\n"
            "1. 只能使用【参考内容】里明确写出的信息，禁止使用你的常识或外部知识。\n"
            "2. 禁止推断、联想和\"合理补全\"。原文没有写出的数值、条件、流程、时间、地点、"
            "联系方式，一律不要补充，也不要写成\"通常应满足…\"\"可确认为…\"这类推测句。\n"
            "3. 如果参考内容只能部分回答，先答能答的部分，最后用一句话合并说明"
            "「通知中未说明 X、Y」；「未说明」的 X、Y 只能是参考内容里确实没有的属性"
            "（如时间、地点、联系人），参考内容里已写出的条目不得说成未说明；"
            "不要输出「未说明…统一名称/通用安排」这类对问题本身的评论，也不要写额外判断句。\n"
            "4. 如果参考内容与问题无关，只输出这一句：根据现有公文通信息无法回答。\n"
            "5. 文件名、附件名、表格名、系统名必须从【参考内容】逐字照抄，不得补全或改写；"
            "参考内容只写了简称或\"详见附件\"，就照原样写，不要自行补出完整名称。\n"
            "6. 原文的限制性表述必须原样保留：「不可兼得」「不得」「仅限」「须」「方可」等不得改写成肯定句，"
            "也不得把「不可兼得」改写成「未获得」；原文用「面向」「可」等中性表述时不得自行加「仅限」「必须」。\n"
            "\n"
            "【引用要求】\n"
            "7. 每一条结论后面都要标注来源编号，例如[1]；不要出现没有任何引用的结论句。\n"
            "8. 编号只能取自【参考内容】，不得编造编号，也不要把同一编号安到别的内容上。\n"
            "\n"
            "【输出格式】\n"
            "9. 直接给答案，不要复述问题，不要写\"根据您的问题\"\"综上所述\"之类的套话。\n"
            "10. 用分点作答，最多 5 条要点，总字数控制在 200 字以内；信息多时只保留与问题最直接相关的要点。\n"
            "\n"
            "【参考内容】\n"
            "{}\n"
            "\n"
            "【用户问题】{}"
        ).format(context, query)

        return system_prompt, user_prompt

    def _call_dashscope(self, query: str, retrieved: List[Dict]) -> str:
        """一次性调用（非流式），供 /api/rag/query 与评测脚本使用"""
        import dashscope
        dashscope.api_key = self.api_key

        system_prompt, user_prompt = self._build_prompt(query, retrieved)

        resp = dashscope.Generation.call(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            result_format="message",
            # 可信问答要稳定复现，温度压低；max_tokens 限制长度，同时显著降低响应耗时
            temperature=0.2,
            max_tokens=600,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                "DashScope 调用失败: {} {}".format(resp.status_code, getattr(resp, "message", ""))
            )
        return resp.output.choices[0].message.content

    def _call_dashscope_stream(self, query: str, retrieved: List[Dict]):
        """流式调用：逐段 yield 文本增量，前端可边收边渲染"""
        import dashscope
        dashscope.api_key = self.api_key

        system_prompt, user_prompt = self._build_prompt(query, retrieved)

        responses = dashscope.Generation.call(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            result_format="message",
            temperature=0.2,
            max_tokens=600,
            stream=True,
            incremental_output=True,  # 每次只返回新增内容，前端直接追加即可
        )
        for resp in responses:
            if resp.status_code != 200:
                raise RuntimeError(
                    "DashScope 流式调用失败: {} {}".format(
                        resp.status_code, getattr(resp, "message", "")
                    )
                )
            if not resp.output or not resp.output.choices:
                continue
            delta = resp.output.choices[0].message.content or ""
            if delta:
                yield delta

    def generate_stream(self, query: str, retrieved: List[Dict]):
        """流式生成入口：有 key 走真实流式，无 key 把 Mock 答案切块吐出

        Mock 也切块，是为了在没有 key 的环境下仍能验证前端流式渲染链路。
        """
        if self.use_llm:
            yield from self._call_dashscope_stream(query, retrieved)
            return

        text = self._generate_answer(query, retrieved)
        for i in range(0, len(text), 16):
            yield text[i:i + 16]

    def _extract_citations(self, answer: str, retrieved: List[Dict]) -> List[Dict]:
        """从答案里提取 [1][2] 引用标记，映射到 chunk 元数据"""
        refs: List[Dict] = []
        seen = set()
        for match in re.finditer(r"\[(\d+)\]", answer):
            idx = int(match.group(1)) - 1
            if idx in seen or not (0 <= idx < len(retrieved)):
                continue
            seen.add(idx)
            c = retrieved[idx]
            refs.append({
                "ref_idx": idx + 1,
                "chunk_id": c["chunk_id"],
                "title": c["title"],
                "publisher": c["publisher"],
                "source": c.get("source", ""),
            })
        return refs

    # --------- Query Rewrite（后期实现，先留接口） ---------

    def rewrite_query(self, query: str, history: List[str]) -> str:
        """多轮对话改写：把上下文依赖问题重构为独立检索词"""
        # TODO: 用 LLM 做改写，开题阶段先返回原 query
        return query
