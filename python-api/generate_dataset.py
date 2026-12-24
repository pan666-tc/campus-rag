"""
批量生成深圳大学计算机与软件学院仿真公文通数据集。

用法：
    1. 在项目根目录 .env.local 配置 DASHSCOPE_API_KEY（阿里云百炼）
    2. python generate_dataset.py
    3. 输出到 data/mock/notices_50.json（直接替换或合并原 mock_notices.json）

设计：5 大类 × 10 篇 = 50 篇，每篇含正文 + 可选 PDF 附件文本 + 元数据。
陷阱设计：见 PROMPT_TEMPLATE。
"""
import json
import os
import time
import sys
from pathlib import Path

# ========== 配置 ==========
# 密钥只从环境变量或项目根目录 .env.local 读取，绝不写进源码（源码会推到 GitHub）
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))
from core.generator import _load_env_file

_load_env_file()
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
if not DASHSCOPE_API_KEY:
    raise SystemExit("未找到 DASHSCOPE_API_KEY：请先在项目根目录 .env.local 配置后再运行")
MODEL = "qwen-plus"
OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "mock" / "notices_50.json"
CATEGORIES = {
    "tuimian": {"name": "推免/保研", "count": 10},
    "pingjiang": {"name": "评奖评优", "count": 10},
    "jiaoxue": {"name": "教学与学籍", "count": 10},
    "jingsai": {"name": "竞赛与科研", "count": 10},
    "xingzheng": {"name": "日常行政", "count": 10},
}

# ========== Prompt 模板 ==========
SYSTEM_PROMPT = (
    "你是深圳大学计算机与软件学院的公文通作者，请你仿照真实企微公文通的风格，"
    "生成一篇仿真公文通公告。要求：\n"
    "1. 标题、正文结构、发布方格式都像真实公告；\n"
    "2. 发布方格式固定为：「学工 | 计软学院」、「教学 | 教务处」、「竞赛 | 学生部」、「后勤 | 公寓中心」等；\n"
    "3. 正文使用中文，段落清晰，分条明确；\n"
    "4. 附件是可选的 PDF 文件，以附件文本形式返回（不用真的 PDF，只要解析后的纯文本）；\n"
    "5. 所有公文时间统一在 2026-09 至 2027-01 之间。\n"
    "6. 严格输出 JSON 格式，不要多余解释。"
)

CATEGORY_SPECIFIC = {
    "tuimian": {
        "topics": [
            "2027届推免生工作办法（学院总则）",
            "2027届推免实施细则——计算机科学与技术专业",
            "2027届推免实施细则——软件工程专业",
            "2027届推免实施细则——人工智能专业",
            "关于推免资格候选人学业成绩公示的通知",
            "推免生夏令营报名通知（清华五道口）",
            "推免生夏令营报名通知（北大信科）",
            "推免复试工作安排",
            "关于2026年推免工作的补充说明（去年文件，用于时间过滤陷阱）",
            "推免系统填报指南",
        ],
        "trap": "第9条是2026年（旧）文件，与其他2027年（新）文件并存。让LLM能识别用户问「今年推免」时应过滤旧文件。",
    },
    "pingjiang": {
        "topics": [
            "关于开展2026-2027学年国家奖学金评选的通知",
            "关于开展2026-2027学年国家励志奖学金评选的通知",
            "关于开展2026-2027学年院长奖学金评选的通知",
            "优秀毕业生评选通知",
            "优秀学生干部评选通知",
            "优秀共青团员评选通知",
            "三好学生标兵评选通知",
            "关于2026年秋学期学业奖学金评定的通知",
            "研究生国家奖学金评选通知",
            "竞赛获奖学生表彰通知",
        ],
        "trap": "至少2篇正文中写「名额分配见附件」，让具体名额数字只出现在附件里。让LLM能检索跨正文+附件的信息。",
    },
    "jiaoxue": {
        "topics": [
            "关于2026-2027学年第一学期转专业工作的通知",
            "关于2026-2027学年第一学期期末考试安排的通知",
            "关于2026-2027学年第一学期挂科重修规定的通知",
            "关于2026级新生英语分级考试的通知",
            "关于2026-2027学年第一学期选课退课时间的通知",
            "关于2026级新生军训安排的通知",
            "关于全国计算机等级考试报名的通知",
            "关于CET-4/CET-6考试报名的通知",
            "关于2026-2027学年第一学期补课时间的通知",
            "关于缓考申请流程的通知",
        ],
        "trap": "部分公告中关键时间（如考试时间、截止日期）在附件的表格里，正文只说「详见附件表格」。",
    },
    "jingsai": {
        "topics": [
            "第十六届「挑战杯」大学生课外学术科技作品竞赛院级选拔赛通知",
            "2027年大学生创新创业训练计划（大创）项目申报通知",
            "全国大学生程序设计竞赛（CCPC）深圳大学校队选拔通知",
            "ACM-ICPC 亚洲区域赛深圳大学参赛通知",
            "「互联网+」大学生创新创业大赛院级报名通知",
            "第十一届蓝桥杯全国软件和信息技术专业人才大赛通知",
            "全国大学生数学建模竞赛报名通知",
            "深圳大学2026年秋季学术论坛征稿通知",
            "计算机学院研究生学术研讨会报名通知",
            "关于举办机器学习入门工作坊的通知",
        ],
        "trap": "部分公告的完整参赛规则、评分标准在附件中，正文只作简要介绍。",
    },
    "xingzheng": {
        "topics": [
            "关于2026年国庆节放假安排的通知",
            "关于2027年元旦放假安排的通知",
            "关于期末复习周延长图书馆开放时间的通知",
            "关于学生公寓夜间晚点名安排的通知",
            "关于学生公寓安全抽查的通知",
            "关于校园一卡通充值及补办的通知",
            "关于2026-2027学年家庭经济困难学生认定工作的通知",
            "关于学生证补办流程的通知",
            "关于组织2026级新生体检的通知",
            "关于期末宿舍安全检查的通知",
        ],
        "trap": "无特殊陷阱，基础检索测试。",
    },
}

REQUIRED_SCHEMA = """
你必须输出严格的 JSON，结构如下（不要输出任何其他文字或 Markdown 标记）：
{
  "doc_id": "唯一ID，格式为 2026-XX-XX-类别关键词",
  "title": "公告标题（完整）",
  "publisher": "发布方，如 学工 | 计软学院",
  "publish_time": "发布时间，如 2026-10-15 14:30:00",
  "category": "分类标签",
  "body": "公告正文（纯文本，分条清晰）",
  "attachments": [
    {"file_name": "附件文件名.pdf", "text": "附件解析后的纯文本内容"}
    // 如果无附件，attachments 为空数组 []
  ]
}
"""


def build_prompt(category_key: str, topic: str, index: int) -> str:
    """构建单篇公文的 prompt"""
    category_name = CATEGORIES[category_key]["name"]
    spec = CATEGORY_SPECIFIC[category_key]
    trap_hint = spec.get("trap", "")

    return (
        f"【分类】{category_name}\n"
        f"【主题】{topic}\n"
        f"【编号】{index}/10\n"
        f"【陷阱设计】{trap_hint}\n\n"
        f"请根据以上信息生成一篇仿真公文通公告。{REQUIRED_SCHEMA}"
    )


def call_qwen(prompt: str, api_key: str, max_retries: int = 5) -> dict:
    """调阿里云百炼（含指数退避重试 + 限流保护）"""
    import dashscope

    dashscope.api_key = api_key

    for attempt in range(max_retries):
        try:
            resp = dashscope.Generation.call(
                dashscope.Generation.Models.qwen_plus,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                result_format="message",
            )
            # 阿里云百炼限流或服务错误时 resp.output 可能为 None
            if resp.output is None or resp.output.choices is None:
                raise RuntimeError("API 返回空响应（可能限流）")
            raw = resp.output.choices[0].message.content.strip()
            break  # 成功跳出
        except Exception as e:
            wait = 3 * (2 ** attempt)  # 3s, 6s, 12s, 24s, 48s
            print(f"\n    ⏳ 第 {attempt+1} 次失败（{e}），{wait}s 后重试...", end=" ", flush=True)
            time.sleep(wait)
    else:
        raise RuntimeError(f"{max_retries} 次重试后仍失败")

    # 解析 JSON
    if raw.startswith("```"):
        raw = raw.strip("`\n")
        if raw.startswith("json"):
            raw = raw[4:].strip()

    return json.loads(raw)


def generate_all():
    """主流程：支持断点续跑 + 更长 sleep 防限流"""
    if not DASHSCOPE_API_KEY:
        print("❌ 请先在脚本顶部填 DASHSCOPE_API_KEY")
        return None

    # ---------- 断点续跑：已有的先加载 ----------
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUTPUT_PATH.exists():
        with open(OUTPUT_PATH, "r", encoding="utf-8") as f:
            all_notices = json.load(f)
        existing_ids = {n["doc_id"] for n in all_notices}
        print(f"📦 检测到已有 {len(all_notices)} 篇，断点续跑中...")
    else:
        all_notices = []
        existing_ids = set()

    # ---------- 遍历生成 ----------
    for cat_key, spec in CATEGORIES.items():
        cat_name = spec["name"]
        topics = CATEGORY_SPECIFIC[cat_key]["topics"]

        for i, topic in enumerate(topics, 1):
            # 算一个预期 doc_id，跳过已生成的
            expected_prefix = cat_key  # 粗粒度判断
            # 更精确：用 title 里是否包含 topic 的关键字
            already = any(topic[:8] in n.get("title", "") for n in all_notices)
            if already:
                print(f"  [SKIP] {cat_key} {i}/10 {topic[:20]}... (已存在)")
                continue

            prompt = build_prompt(cat_key, topic, i)
            print(f"  [{cat_key} {i}/10] {topic[:30]}...", end=" ", flush=True)

            try:
                notice = call_qwen(prompt, DASHSCOPE_API_KEY)
                notice["category"] = cat_name
                all_notices.append(notice)
                print("✅")
            except Exception as e:
                print(f"❌ {e}")

            # 每次生成后保存（中途挂了不丢数据）
            with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
                json.dump(all_notices, f, ensure_ascii=False, indent=2)

            # 防限流：每篇间隔 3s，每生成完 5 篇额外停 10s
            time.sleep(3)
            if len(all_notices) % 5 == 0:
                print("  ⏸ 每 5 篇限流保护，停 10s...")
                time.sleep(10)

    print(f"\n🎉 完成！共 {len(all_notices)} 篇 → {OUTPUT_PATH}")
    return all_notices


if __name__ == "__main__":
    generate_all()
