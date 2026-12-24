"""规则版 Query Rewrite（不依赖大模型的口语化兜底）

为什么需要它：
    bge-reranker 对口语化问法打分偏低。实测「校园一卡通丢了怎么办」得 0.982，
    改成「我校园卡找不到了怎么办」只有 0.487，低于拒答阈值 0.8 被误拒；
    但两次检索命中的 top-1 文档其实是同一篇《关于校园一卡通充值及补办服务调整的通知》。
    也就是说：错不在检索，而在"问题表述不够规范"。

策略（逐层生成候选问题，最终由检索器挑分数最高的一个）：
    L1 口语清洗：「请问 / 你好 / 我 / 一下」等无信息词去掉
    L2 实体归一：「饭卡 / 校园卡 / 学生卡」→「校园一卡通」
    L3 意图归一：「丢了 / 找不到了」→「丢失挂失补办」

安全约束（关键，防止把域外问题改写成域内问题）：
    1. 只有同时命中「实体」和「意图」才做 L3 扩展；
    2. 绝不生成"只留实体"的裸扩展，否则「中南大学图书馆在哪」会被改写成
       「图书馆」，反而命中本校图书馆通知造成误答（实测该陷阱会从 0.099 涨到 0.980）；
    3. 域外问题（食堂、体育场、护照、考研分数线等）在词表里没有实体，规则不会动它。

后续替换：接上 qwen-plus 后，把 rewrite() 换成 LLM 改写即可，调用方接口不变。
"""
import re
from typing import Dict, List, Optional, Tuple

# ---------- L1：口语噪音词 ----------
FILLERS = [
    "请问", "你好", "您好", "我想问一下", "我想问", "想问一下", "想问",
    "我问一下", "问一下", "麻烦", "帮我看看", "帮我看下",
]
PRONOUNS = ["我们", "我的", "我", "咱们", "本人"]

# ---------- L2：实体同义词 → 公文通用的规范名 ----------
# 顺序有意义：同一实体里别名按"长词优先"匹配，避免「校园卡」吃掉「校园一卡通」
ENTITIES: List[Tuple[str, List[str]]] = [
    ("校园一卡通", ["校园一卡通", "一卡通", "校园卡", "饭卡", "学生卡", "校卡", "卡"]),
    ("学生证", ["学生证"]),
    ("体检", ["体检"]),
    ("图书馆", ["图书馆"]),
    ("学生公寓", ["学生公寓", "宿舍", "寝室"]),
    ("推荐免试研究生", ["推荐免试研究生", "推荐免试", "免试研究生", "推免", "保研"]),
    ("国家奖学金", ["国家奖学金", "国奖"]),
    ("国家励志奖学金", ["国家励志奖学金", "国家励志奖", "励志奖学金", "国励"]),
    ("院长奖学金", ["院长奖学金"]),
    ("学业奖学金", ["学业奖学金"]),
    ("英语四六级", ["英语四六级", "四六级", "cet", "英语四级", "英语六级", "四级", "六级"]),
    ("计算机等级考试", ["计算机等级考试", "计算机二级", "等级考试"]),
    ("转专业", ["转专业"]),
    ("缓考", ["缓考"]),
    ("创新创业训练计划", ["大学生创新创业", "创新创业", "大创"]),
    ("挑战杯", ["挑战杯"]),
    ("数学建模", ["数学建模", "数模"]),
    ("蓝桥杯", ["蓝桥杯"]),
    ("放假安排", ["放假", "假期"]),
]

# ---------- L3：口语意图 → 公文表述 ----------
# (意图名, 触发词, 扩展短语)
# 单字「卡」单独成词时（如「卡丢了怎么办」）默认指校园卡，
# 但出现下面这些词时说明是别的卡，不能归一到校园一卡通
CARD_BLOCK = ["银行卡", "电话卡", "公交卡", "社保卡", "会员卡", "加油卡", "储蓄卡", "信用卡"]

INTENTS: List[Tuple[str, List[str], str]] = [
    ("丢失", ["丢失", "丢了", "不见", "掉了", "找不到", "遗失", "丢哪", "掉哪", "没了"], "丢失挂失补办"),
    ("补办", ["补办", "补卡", "重新办", "再办一张"], "补办流程"),
    ("挂失", ["挂失"], "挂失补办"),
    ("充值", ["充值", "充钱", "打钱", "交钱"], "充值"),
    ("条件", ["条件", "要求", "资格", "门槛", "需要什么"], "申请条件"),
    ("流程", ["流程", "步骤", "怎么申请", "如何申请", "怎么弄"], "申请流程"),
    ("时间", ["几点", "什么时候", "哪天", "截止", "开放时间"], "时间安排"),
    ("名额", ["名额", "多少人", "多少个"], "名额分配"),
]


class RuleBasedRewriter:
    """规则版问题改写器：口语问法 → 规范检索式"""

    def __init__(self, max_candidates: int = 3):
        # 候选上限：原句 + 归一化 + 1~2 个意图扩展，太多会拖慢检索
        self.max_candidates = max_candidates

    # ---------- 对外主入口 ----------

    def rewrite(self, query: str) -> Dict:
        """
        返回：
            original   原问题
            candidates 候选问题列表，检索时逐个尝试并取分数最高者
                       （顺序为「意图扩展 → 原句 → 归一化 → 清洗」，扩展在前是为了让
                       检索器尽早拿到高分并提前结束；原句始终在列表里，保证不退化）
            rules      命中的规则说明（便于论文/答辩展示可解释性）
            entity     识别到的实体（None 表示域外问题，未做改写）
        """
        q0 = (query or "").strip()
        rules: List[str] = []
        candidates: List[str] = [q0] if q0 else []

        # L1 口语清洗
        q1 = self._clean(q0)
        if q1 and q1 != q0:
            rules.append("口语清洗：去掉「请问 / 我 / 一下」等无信息词")

        # L2 实体归一
        entity = self._detect_entity(q1)
        if not entity:
            # 域外问题：不做任何扩展，避免把无关问题硬拽到公文通领域
            if q1 and q1 != q0:
                candidates.append(q1)
            return {
                "original": q0,
                "candidates": self._dedup(candidates)[: self.max_candidates],
                "rules": rules,
                "entity": None,
            }

        canonical, alias = entity
        q2 = q1
        if canonical not in q1:
            q2 = q1.replace(alias, canonical)
            rules.append(f"实体归一：{alias} → {canonical}")

        # L3 意图扩展（仅在识别到实体后做）
        # 注意排序：扩展候选对口语问法收益最大，放在最前面，
        # 这样即使后面被 max_candidates 截断也不会丢掉它们
        expansions: List[str] = []
        for name, phrase in self._detect_intents(q2)[:2]:
            cand = f"{canonical}{phrase}"
            if cand not in expansions:
                rules.append(f"意图归一：{name} → 「{cand}」")
                expansions.append(cand)

        # 扩展候选放最前：检索器拿到足够高的分数就会提前结束（CPU 上每次精排约 5 秒），
        # 原句仍保留在候选里兜底，保证"改写更差"时不会退化
        candidates = self._dedup(expansions + [q0, q2, q1])

        return {
            "original": q0,
            "candidates": candidates[: self.max_candidates],
            "rules": rules,
            "entity": canonical,
        }

    # ---------- 内部工具 ----------

    @staticmethod
    def _clean(q: str) -> str:
        """去掉口语噪音词与标点，压缩空白"""
        out = q
        for w in FILLERS + PRONOUNS:
            out = out.replace(w, "")
        out = re.sub(r"[，,。？?！!、；;：:“”\"'\s]+", " ", out)
        return out.strip()

    @staticmethod
    def _detect_entity(q: str) -> Optional[Tuple[str, str]]:
        """识别实体，多个命中时取最长别名（长词优先，避免「校园卡」截断「校园一卡通」）"""
        best: Optional[Tuple[str, str]] = None
        for canonical, aliases in ENTITIES:
            for a in aliases:
                if not a or a not in q:
                    continue
                # 单字「卡」需要排除银行卡/电话卡之类的干扰
                if a == "卡" and any(b in q for b in CARD_BLOCK):
                    continue
                if best is None or len(a) > len(best[1]):
                    best = (canonical, a)
                break
        return best

    @staticmethod
    def _detect_intents(q: str) -> List[Tuple[str, str]]:
        """识别意图，返回 [(意图名, 扩展短语)]，按词表顺序"""
        hits: List[Tuple[str, str]] = []
        for name, aliases, phrase in INTENTS:
            for a in aliases:
                if a and a in q:
                    hits.append((name, phrase))
                    break
        return hits

    @staticmethod
    def _dedup(items: List[str]) -> List[str]:
        seen = set()
        out = []
        for i in items:
            if i and i not in seen:
                seen.add(i)
                out.append(i)
        return out
