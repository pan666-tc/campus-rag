"""扩展仿真公文通语料：在原有 5 类 × 10 篇之外，再生成 50 篇覆盖校园生活各方面的公告。

用法：
    python generate_dataset_extra.py
    输出 data/mock/notices_extra.json（断点续跑），再运行 --merge 合并进 notices_50.json

主题方向（6 类，共 50 篇）：
    zhiye    职场宣传与讲座（宣讲会 / 招聘会 / 实习 / 行业讲座）          10 篇
    keyan    科研成果与学科建设（论文 / 实验室 / 项目验收 / 学术会议）    8 篇
    wenti    文体活动与校园生活（运动会 / 球赛 / 晚会 / 社团 / 志愿）      10 篇
    dangtuan 党建团学与心理健康（入党 / 团日 / 心理讲座 / 朋辈辅导）        8 篇
    shenghuo 校园服务与后勤保障（食堂 / 宿舍 / 图书馆 / 校医院 / 班车）    8 篇
    xinwen   新闻与通知（获奖喜报 / 校区公告 / 停水停电 / 安全提示）        6 篇

说明：不写讣告类内容（涉及真实人物且不合适虚构）。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

# ========== 配置 ==========
sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))
from core.generator import _load_env_file

_load_env_file()
DASHSCOPE_API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
if not DASHSCOPE_API_KEY:
    raise SystemExit("未找到 DASHSCOPE_API_KEY：请先在项目根目录 .env.local 配置后再运行")

ROOT = Path(__file__).resolve().parent
EXTRA_PATH = ROOT / "data" / "mock" / "notices_extra.json"
MERGED_PATH = ROOT / "data" / "mock" / "notices_50.json"

SYSTEM_PROMPT = (
    "你是深圳大学计算机与软件学院的公文通作者，请你仿照真实企微公文通的风格，"
    "生成一篇仿真公文通公告。要求：\n"
    "1. 标题、正文结构、发布方格式都像真实公告；\n"
    "2. 发布方格式固定为：「学工 | 计软学院」、「教学 | 教务处」、「竞赛 | 学生部」、「后勤 | 公寓中心」、"
    "「就业 | 学生就业指导中心」、「科研 | 科学技术发展研究院」、「文体 | 校团委」、「心理 | 学生心理健康教育中心」等；\n"
    "3. 正文使用中文，段落清晰，分条明确；\n"
    "4. 附件是可选的 PDF 文件，以附件文本形式返回（不用真的 PDF，只要解析后的纯文本）；\n"
    "5. 所有公文时间统一在 2026-09 至 2027-01 之间；\n"
    "6. 严格输出 JSON 格式，不要多余解释。"
)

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

# 扩展分类：每类给出若干个“主题 + 陷阱设计”
EXTRA_SPEC = {
    "zhiye": {
        "name": "就业与讲座",
        "topics": [
            ("腾讯2027届校园招聘宣讲会（粤海校区）", "宣讲会时间地点在正文，岗位列表与网申链接在附件。"),
            ("华为ICT人才联盟双选会深圳大学专场", "参会企业名单在附件，正文只写时间地点。"),
            ("2026年秋季大型校园招聘会（粤海校区）", "招聘会摊位分布与参会单位在附件。"),
            ("字节跳动后端开发实习生宣讲会", "面向 2027 届，笔试时间在正文，岗位要求见附件。"),
            ("「AI 时代的职业选择」行业讲座", "讲座嘉宾与主题见正文，报名方式在校内系统。"),
            ("校友分享会：从深大到一线大厂", "校友信息在各附件里，正文只写时间地点。"),
            ("2027届毕业生秋招简历诊断与模拟面试", "预约方式与名额上限在正文，场次安排在附件。"),
            ("深圳大学2026年就业指导月系列活动安排", "整月活动日程表在附件，正文只作总述。"),
            ("选调生政策解读与报考指导讲座", "报考条件在附件，正文只写讲座时间地点。"),
            ("「互联网大厂技术岗面试经验」工作坊", "报名限额与地点在正文，流程见附件。"),
        ],
        "trap": "招聘会/宣讲会的岗位清单、参会企业、场次安排通常在附件，正文只写时间地点；时间过滤陷阱：部分为 2026 届旧信息。",
    },
    "keyan": {
        "name": "科研成果与学科建设",
        "topics": [
            ("我院学生在CCF-A类会议发表论文喜报", "论文题目与作者在正文，发表会议与录用率在附件。"),
            ("计算机与软件学院2026年度科研项目立项名单", "立项名单在附件，正文只写立项总数与经费总额。"),
            ("人工智能重点实验室开放日安排", "开放时间与预约方式在正文，实验室介绍在附件。"),
            ("2026年学院科研成果统计与表彰决定", "获奖成果清单在附件。"),
            ("关于申报2027年度国家自然科学基金的通知", "申报截止时间在正文，申报指南在附件。"),
            ("「大模型与智能软件」学术沙龙", "报告题目与主讲人在附件，正文只写时间地点。"),
            ("学院2026年度研究生学术论坛征稿通知", "征稿主题与格式要求见附件。"),
            ("软件工程学科建设研讨会纪要", "会议结论在正文，参会名单在附件。"),
        ],
        "trap": "立项名单、获奖清单、申报指南等细节在附件；部分公告有「往届」对照时间。",
    },
    "wenti": {
        "name": "文体活动",
        "topics": [
            ("深圳大学2026年田径运动会报名通知", "比赛项目与报名截止时间在正文，竞赛规程在附件。"),
            ("「新生杯」篮球赛赛程安排", "分组与赛程表在附件，正文只写开赛时间。"),
            ("2026年迎新晚会节目征集通知", "节目类型与报名方式在正文，节目要求见附件。"),
            ("校园歌手大赛报名通知", "初赛复赛时间在正文，评分标准在附件。"),
            ("学生社团招新活动安排", "各社团摊位表与招新要求见附件。"),
            ("「青春心向党」主题歌咏比赛通知", "参赛曲目与彩排时间在附件。"),
            ("深圳大学游泳馆开放时间调整通知", "开放时段与预约方式在正文。"),
            ("「阳光体育」校园跑学期安排", "打卡规则与达标要求见附件。"),
            ("校运会志愿者招募通知", "岗位需求与报名方式在正文，岗位清单在附件。"),
            ("「代码马拉松」编程文化活动通知", "活动规则与奖项设置在附件。"),
        ],
        "trap": "赛程表、报名表、规程等附件内细节；部分公告涉及地点变更，需要看正文最新一条。",
    },
    "dangtuan": {
        "name": "党建团学与心理健康",
        "topics": [
            ("2026年秋季入党积极分子培训班开班通知", "课程安排与考核方式在附件，正文只写开班时间。"),
            ("计算机与软件学院分党校第X期入党积极分子培训计划", "学员名单与培训计划在附件。"),
            ("关于确定2026年下半年发展对象的公示", "公示名单在附件，公示期在正文。"),
            ("「三会两制一课」主题团日活动通知", "活动要求在正文，材料提交清单在附件。"),
            ("2026年秋季主题团日活动评选结果", "获奖团支部名单在附件。"),
            ("学生心理健康教育中心开放日安排", "开放时间与预约方式在正文，活动内容在附件。"),
            ("「压力与情绪管理」心理健康讲座", "讲座时间地点在正文，报名链接与二维码在附件。"),
            ("新生心理普查测评通知", "测评时间与账号在正文，操作指南在附件。"),
        ],
        "trap": "名单、培训计划、操作指南在附件；注意「公示期」与「提交截止」两个不同日期。",
    },
    "shenghuo": {
        "name": "校园生活与后勤",
        "topics": [
            ("关于调整学生食堂营业时间的通知", "营业时间在正文，窗口分布与菜单在附件。"),
            ("学生公寓热水供应时间调整通知", "供应时段在正文，各栋楼维修计划在附件。"),
            ("图书馆自习室预约系统使用说明", "预约规则与开放时间在正文，操作手册在附件。"),
            ("校医院门诊时间与就医指南", "门诊时间在正文，科室分布与医保报销流程在附件。"),
            ("关于新一轮校园班车运行时刻的通知", "班车时刻表在附件，正文只写执行日期。"),
            ("关于规范校园电动车停放的通知", "停放区域在附件，违规处理规定在正文。"),
            ("学生宿舍空调租赁通知", "租金与办理方式在正文，价目表在附件。"),
            ("关于学生公寓网络报修流程的通知", "报修流程在正文，常见故障处理见附件。"),
        ],
        "trap": "时刻表、价目表、报修流程等细节在附件；部分公告的时间是「执行日期」而不是「发布时间」。",
    },
    "xinwen": {
        "name": "新闻与综合通知",
        "topics": [
            ("喜报：我院学子在ACM-ICPC亚洲区域赛获金奖", "获奖队伍与名次在正文，赛题与获奖名单在附件。"),
            ("深圳大学计算机与软件学院与XX企业签订合作协议", "合作内容在正文，签约仪式议程在附件。"),
            ("关于校区网络设备升级的停网通知", "停网范围与时间在正文，恢复安排见附件。"),
            ("关于校园施工期间道路调整的通知", "施工范围与绕行路线在附件。"),
            ("关于防范电信网络诈骗的安全提示", "诈骗类型与举报方式在正文，案例说明在附件。"),
            ("深圳大学2027年硕士研究生招生简章发布", "招生简章在附件，正文只写发布与链接。"),
        ],
        "trap": "新闻类正文较短，详情在附件；停网/施工类时间为「计划时间」，需看正文。",
    },
}


def build_prompt(cat_key: str, topic: str, trap: str, index: int, total: int) -> str:
    """构建单篇公文的 prompt"""
    name = EXTRA_SPEC[cat_key]["name"]
    return (
        f"【分类】{name}\n"
        f"【主题】{topic}\n"
        f"【编号】{index}/{total}\n"
        f"【陷阱设计】{trap}\n\n"
        f"请根据以上信息生成一篇仿真公文通公告。{REQUIRED_SCHEMA}"
    )


def call_qwen(prompt: str, api_key: str, max_retries: int = 5) -> dict:
    """调阿里云百炼（含指数退避重试）"""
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
            if resp.output is None or resp.output.choices is None:
                raise RuntimeError("API 返回空响应（可能限流）")
            raw = resp.output.choices[0].message.content.strip()
            break
        except Exception as e:
            wait = 3 * (2 ** attempt)
            print(f"\n    第 {attempt+1} 次失败（{e}），{wait}s 后重试...", end=" ", flush=True)
            time.sleep(wait)
    else:
        raise RuntimeError(f"{max_retries} 次重试后仍失败")

    if raw.startswith("```"):
        raw = raw.strip("`\n")
        if raw.startswith("json"):
            raw = raw[4:].strip()

    return json.loads(raw)


def generate_extra():
    """生成扩展语料（断点续跑，先读已有 notices_extra.json）"""
    total_plan = sum(len(v["topics"]) for v in EXTRA_SPEC.values())
    print(f"计划生成 {total_plan} 篇扩展语料 → {EXTRA_PATH}")

    if EXTRA_PATH.exists():
        with open(EXTRA_PATH, "r", encoding="utf-8") as f:
            existing = json.load(f)
        print(f"检测到已有 {len(existing)} 篇，断点续跑中...")
    else:
        existing = []

    # 以「主题去空格后前 14 字」做去重键，避免标题微调导致重复
    def _key(t: str) -> str:
        return "".join(t.split())[:14]

    done_keys = {_key(n.get("_topic", n.get("title", ""))) for n in existing}

    total = total_plan
    idx = 0
    for cat_key, spec in EXTRA_SPEC.items():
        topics = spec["topics"]
        for i, (topic, trap) in enumerate(topics, 1):
            idx += 1
            if _key(topic) in done_keys:
                print(f"  [SKIP] {cat_key} {i}/{len(topics)} {topic[:24]}... (已存在)")
                continue
            prompt = build_prompt(cat_key, topic, trap, i, len(topics))
            print(f"  [{cat_key} {i}/{len(topics)}] {topic[:32]}...", end=" ", flush=True)
            try:
                notice = call_qwen(prompt, DASHSCOPE_API_KEY)
                notice["category"] = spec["name"]
                notice["_topic"] = topic
                existing.append(notice)
                print("✅")
            except Exception as e:
                print(f"❌ {e}")

            with open(EXTRA_PATH, "w", encoding="utf-8") as f:
                json.dump(existing, f, ensure_ascii=False, indent=2)

            time.sleep(3)
            if idx % 5 == 0:
                print("  每 5 篇限流保护，停 10s...")
                time.sleep(10)

    print(f"\n完成！共 {len(existing)} 篇扩展 → {EXTRA_PATH}")
    return existing


def merge_into_corpus():
    """把扩展语料合并进 notices_50.json（按 doc_id 去重，保留原有条目）"""
    if not EXTRA_PATH.exists():
        raise SystemExit(f"未找到 {EXTRA_PATH}，请先运行 generate_dataset_extra.py")
    with open(MERGED_PATH, "r", encoding="utf-8") as f:
        base = json.load(f)
    with open(EXTRA_PATH, "r", encoding="utf-8") as f:
        extra = json.load(f)

    seen = {n.get("doc_id") for n in base}
    added = 0
    for n in extra:
        n.pop("_topic", None)
        did = n.get("doc_id")
        if did in seen:
            # doc_id 冲突：加后缀避免覆盖
            n["doc_id"] = f"{did}-extra"
        seen.add(n["doc_id"])
        base.append(n)
        added += 1

    with open(MERGED_PATH, "w", encoding="utf-8") as f:
        json.dump(base, f, ensure_ascii=False, indent=2)
    print(f"合并完成：原有 + 新增 {added} 篇 = {len(base)} 篇 → {MERGED_PATH}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--merge", action="store_true", help="只做合并，不重新生成")
    args = ap.parse_args()
    if args.merge:
        merge_into_corpus()
    else:
        generate_extra()
        if EXTRA_PATH.exists():
            merge_into_corpus()
