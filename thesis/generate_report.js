/**
 * 深圳大学本科毕业设计开题报告
 * 题目：基于检索增强生成（RAG）的校园公文通可信问答系统研究与实现
 * 学生：潘博文  学号：2023105207  专业：软件工程
 * 指导教师：黄强  学院：计算机与软件学院
 * 日期：2026年12月
 */

const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
        Header, Footer, AlignmentType, LevelFormat,
        HeadingLevel, BorderStyle, WidthType, ShadingType,
        PageNumber, PageBreak } = require('docx');
const fs = require('fs');

// ============ 样式配置 ============
const CJK_FONT = "Microsoft YaHei";
const EN_FONT = "Arial";
const border = { style: BorderStyle.SINGLE, size: 1, color: "000000" };
const borders = { top: border, bottom: border, left: border, right: border };

function T(text, opts = {}) {
  return new TextRun({
    text,
    font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT },
    size: 24, // 小四
    ...opts
  });
}
function H1(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_1,
    spacing: { before: 240, after: 240 },
    children: [new TextRun({
      text, bold: true, size: 32,
      font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT }
    })]
  });
}
function H2(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2,
    spacing: { before: 200, after: 180 },
    children: [new TextRun({
      text, bold: true, size: 28,
      font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT }
    })]
  });
}
function H3(text) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_3,
    spacing: { before: 120, after: 120 },
    children: [new TextRun({
      text, bold: true, size: 24,
      font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT }
    })]
  });
}
function P(text, opts = {}) {
  return new Paragraph({
    spacing: { after: 120, line: 360 },
    indent: opts.indent ? { firstLine: 480 } : undefined,
    children: [T(text)]
  });
}
function PBullet(text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 80, line: 320 },
    children: [T(text)]
  });
}
function PNum(text) {
  return new Paragraph({
    numbering: { reference: "numbers", level: 0 },
    spacing: { after: 80, line: 320 },
    children: [T(text)]
  });
}

// ============ 表格辅助 ============
function cell(text, w, opts = {}) {
  return new TableCell({
    borders,
    width: { size: w, type: WidthType.DXA },
    shading: opts.shading ? { fill: opts.shading, type: ShadingType.CLEAR } : undefined,
    margins: { top: 80, bottom: 80, left: 120, right: 120 },
    children: [new Paragraph({
      alignment: opts.align || AlignmentType.LEFT,
      children: [T(text, opts)]
    })]
  });
}
function row(cells, cantSplit = true) {
  return new TableRow({ cantSplit, children: cells });
}

// ============ 开始构建文档 ============
const children = [];

// ---- 封面 ----
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 2400 }, children: [T("深圳大学", { size: 48, bold: true })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600 }, children: [T("本科毕业设计开题报告", { size: 44, bold: true })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 1200 }, children: [] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [T("题    目：基于检索增强生成（RAG）的", { size: 28 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 400 }, children: [T("校园公文通可信问答系统研究与实现", { size: 28 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600 }, children: [T("学    院：计算机与软件学院", { size: 26 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [T("专    业：软件工程", { size: 26 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [T("学    号：2023105207", { size: 26 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [T("学生姓名：潘博文", { size: 26 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, children: [T("指导教师：黄  强", { size: 26 })] }));
children.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 1200 }, children: [T("2026年12月", { size: 26 })] }));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 一、研究背景与问题定义 ----
children.push(H1("一、研究背景与问题定义"));
children.push(H2("1.1 研究背景"));
children.push(P("随着大语言模型（Large Language Model, LLM）技术的快速发展，其在知识密集型问答场景中的应用需求日益迫切。高校作为知识密集型组织，日常运营中产生大量非结构化知识（如公文、通知、课程资料等），传统的关键词检索方式难以满足师生日益增长的智能问答需求。校园公文通是学校面向师生发布各类公告、通知、公文的核心渠道，涵盖评奖评优、学籍管理、教务通知、后勤服务等多个领域，具有时效性强、条款化显著、正文摘要与附件细则分离等特点。"));
children.push(P("检索增强生成（Retrieval-Augmented Generation, RAG）架构通过将外部知识库检索与LLM生成能力相结合，为解决LLM幻觉问题、提升问答可信度提供了有效路径。然而，现有RAG方案直接应用于校园公文通场景时面临显著的适配问题。"));

children.push(H2("1.2 问题定义"));
children.push(P("本研究聚焦于深大计软学院校园公文通智能问答场景，目标是构建一个可信、可溯源、可拒答的问答系统。经分析，该场景下RAG系统面临三大核心问题："));
children.push(PNum("检索语义断层：传统关键词检索（如BM25）基于词频匹配，无法理解用户查询的语义内涵。例如，用户查询「奖学金申请条件」，系统可能因「条件」二字在公告中未出现而漏检，但公告正文中实际存在「申请要求」「评审标准」等语义等价表述。"));
children.push(PNum("长文本结构断层：校园公文通普遍采用「正文摘要 + 附件细则」的双层结构，关键细则内容（如评分标准、名额分配、截止日期）常被置于PDF/Word附件中。若检索时正文与附件被割裂处理，会导致关键信息丢失，影响召回率。"));
children.push(PNum("大模型幻觉问题：直接基于LLM进行问答易产生幻觉（Hallucination），即生成看似合理但事实错误的回答。此外，当知识库中不存在用户查询的相关信息时，LLM仍倾向于强行生成答案，降低了系统的可信度。"));

children.push(H2("1.3 研究意义"));
children.push(PNum("理论意义：探索RAG架构在垂直领域（高校校园公文）的场景化适配方法，提出结构感知分块与动态阈值拒答的可信生成机制，为后续同类研究提供可复现的评测协议。"));
children.push(PNum("工程意义：实现可部署的校园公文通可信问答系统，支撑师生快速获取公文通中的政策与通知信息，具有直接的实用价值。"));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 二、国内外研究现状 ----
children.push(H1("二、国内外研究现状"));
children.push(H2("2.1 RAG基础架构"));
children.push(P("检索增强生成（RAG）由Lewis等人于2020年提出，其核心思想是将「外部知识库检索」与「LLM生成」解耦，让LLM仅基于检索到的文档生成回答，从而缓解幻觉问题。Gao等人于2023年发表的综述《Retrieval-Augmented Generation for Large Language Models: A Survey》系统梳理了RAG的三大优化方向：检索优化（改进召回精度）、生成控制（约束LLM输出）、评估体系（量化RAG系统性能）。RAG架构已在法律、医疗、教育等多个垂直领域得到广泛应用。"));

children.push(H2("2.2 混合检索与重排序"));
children.push(P("传统信息检索主要采用稀疏检索（如BM25）与稠密向量检索两种范式。稀疏检索基于词频匹配，对精确关键词查询效果好，但缺乏语义理解能力；稠密检索基于预训练语言模型编码，能捕捉语义相似性，但对实体名称等精确匹配可能退化。近年来，混合检索（Hybrid Retrieval）成为主流方案，通过同时召回BM25与稠密向量检索结果并融合，兼顾精确匹配与语义理解。"));
children.push(P("重排序（Reranking）是检索阶段的最后环节，通过Cross-Encoder模型对粗召回的候选文档进行精排，进一步提升Top-K命中率。Nogueira等人验证了BERT等Cross-encoder模型在段落重排序任务中的有效性。当前主流的混合检索方案架构为「BM25 + 稠密向量双路召回 → RRF/加权融合 → Cross-encoder精排」。"));

children.push(H2("2.3 校园场景RAG研究"));
children.push(P("SmartNotice（2023 IEEE Big Data）针对高校通知场景构建了RAG系统，验证了LLM在校园通知问答中的可行性。但该研究未深入解决校园公文通「条款化 + 多附件」的结构特点带来的分块与检索断层问题，也未系统性考虑防幻觉的可信生成机制。国内方面，刘啸、李振宇等分别在混合搜索优化与垂直领域检索增强对话生成方面开展了相关研究，但针对高校公文通场景的专门化工作仍较少。"));

children.push(H2("2.4 现有研究不足"));
children.push(PNum("场景适配不足：现有RAG分块策略大多为定长切块或标题分块，未针对高校公文通的「条款化 + 正文附件双层结构」特点做场景化优化。"));
children.push(PNum("可信性机制缺失：多数RAG方案关注检索与生成的召回/生成质量，对「何时应拒答」「答案可溯源到哪份文档的哪个段落」缺乏系统性设计。"));
children.push(PNum("评测协议不完备：缺乏针对垂直领域公文通场景的可复现评测协议，消融实验设计不够严谨。"));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 三、研究内容与目标 ----
children.push(H1("三、研究内容与目标"));
children.push(H2("3.1 研究内容"));
children.push(P("围绕上述三大问题，本研究设计并实现包含七大功能模块的可信问答系统，各模块内容如下："));

children.push(H3("（1）异构数据接入与知识库管理"));
children.push(P("实现校园公文通的多源数据自动采集与解析，包括企微公文通的公告正文（HTML/JSON格式）与PDF/Word附件。设计统一的元数据模型（doc_id、title、publisher、publish_time、category），支持增量更新与去重。构建可插拔的数据访问层，通过抽象接口同时支持Mock/仿真数据、企微真实数据两种数据源，便于系统后期切换。"));

children.push(H3("（2）结构感知分块算法"));
children.push(P("针对公文通「标题-条款」的层次化结构，设计基于正则规则的条款标题识别算法（支持「一、二、三、」「第一条、第二条」「1. 2. 3.」等多种格式），将长文档按条款自动分割。对于超过max_chunk_size的条款，采用滑窗法二次切分，保留上下文重叠。对比传统定长切块（Baseline），通过消融实验验证结构感知策略对检索Recall的提升。"));

children.push(H3("（3）混合检索与重排序"));
children.push(P("构建「BM25（稀疏）+ bge-large-zh（稠密）」双路召回架构，采用Reciprocal Rank Fusion（RRF）进行结果融合。引入bge-reranker-base Cross-encoder模型进行精排，进一步提升Top-K命中率。消融实验设计三组对比：Baseline 1（单路向量检索）、Baseline 2（混合检索无重排）、完整方案（混合检索+重排）。"));

children.push(H3("（4）多轮对话与Query Rewrite"));
children.push(P("引入LLM改写多轮对话中的省略表达与指代消解问题，将依赖上下文的多轮查询改写为独立的单轮查询。例如，用户先问「奖学金条件」，再问「名额多少」，改写后变为「奖学金的名额分配是多少」，消除依赖，提升检索准确率。"));

children.push(H3("（5）可信度评估与动态拒答"));
children.push(P("设计基于检索分数分布的动态阈值算法，通过对检索到的候选块相似度分数进行归一化处理，量化当前查询的可信度。当可信度低于阈值（或无检索结果）时，系统强制拒答并返回引导信息；当可信度高于阈值时，约束LLM仅基于检索到的文档生成答案。对比有无拒答机制的幻觉率差异。"));

children.push(H3("（6）强制引用溯源"));
children.push(P("LLM生成答案时，通过Prompt工程强制要求输出`[1]`、`[2]`等引用标记，对应检索到的候选块序号。前端展示时，点击引用标记可展开对应文档段落/附件页码，实现端到端可溯源。"));

children.push(H3("（7）实验评估与可视化"));
children.push(P("构建包含50组标注问答对的评测集，覆盖三类场景：正样本（答案在知识库中）、负样本（应拒答）、多轮依赖（需Query Rewrite）。主指标为「Top-K检索准确率 × 拒答准确率」，辅指标为「平均响应时延」。开发可视化评测看板，实时展示检索命中率、拒答准确率、幻觉率等指标。"));

children.push(H2("3.2 研究目标"));
children.push(PNum("实现可部署的深大计软学院校园公文通可信问答系统，支持师生通过自然语言查询公文通中的政策与通知信息。"));
children.push(PNum("通过消融实验验证结构感知分块、混合检索、重排序、动态拒答等每项技术的边际价值。"));
children.push(PNum("形成针对高校公文通场景的可复现评测协议，包含数据集、指标定义、对比基线。"));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 四、研究方法与技术路线 ----
children.push(H1("四、研究方法与技术路线"));
children.push(H2("4.1 技术选型"));

// 技术选型表格
const techRows = [
  row([cell("层级", 1200, { shading: "D5E8F0", bold: true }), cell("技术", 2400, { shading: "D5E8F0", bold: true }), cell("选型理由", 5426, { shading: "D5E8F0", bold: true })]),
  row([cell("Java 业务端", 1200), cell("Spring Boot 3 + MyBatis-Plus", 2400), cell("任务书指定，企业级稳定，易实现会话管理/用户权限/引用溯源", 5426)]),
  row([cell("Python 算法端", 1200), cell("FastAPI + LangChain v0.3", 2400), cell("异步支持好（适配流式输出），RAG生态成熟，易做消融实验", 5426)]),
  row([cell("稀疏检索", 1200), cell("Elasticsearch 8.x", 2400), cell("BM25开箱即用，支持结构化元数据过滤", 5426)]),
  row([cell("稠密向量", 1200), cell("bge-large-zh-v1.5", 2400), cell("中文通用向量模型效果领先", 5426)]),
  row([cell("向量库", 1200), cell("ChromaDB → Milvus", 2400), cell("开题阶段用ChromaDB快速验证；后期换Milvus支持大规模数据", 5426)]),
  row([cell("重排模型", 1200), cell("bge-reranker-base", 2400), cell("中文Cross-encoder，轻量高效", 5426)]),
  row([cell("大模型", 1200), cell("Qwen2.5-7B（API调用 → 后期本地部署）", 2400), cell("中文效果好，开源可控；开题阶段用API快速验证", 5426)]),
  row([cell("前端", 1200), cell("Vue 3 + Element Plus", 2400), cell("易实现打字机效果、引用溯源映射、可视化看板", 5426)]),
  row([cell("数据库", 1200), cell("PostgreSQL", 2400), cell("结构化存储元数据、会话记录、评测集", 5426)]),
  row([cell("附件解析", 1200), cell("pdfplumber + python-docx", 2400), cell("分别处理PDF/Word，保留表格结构", 5426)]),
];
children.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, columnWidths: [1200, 2400, 5426], rows: techRows }));
children.push(P(""));

children.push(H2("4.2 技术路线"));
children.push(P("系统架构采用四层设计，自下而上分别为数据接入层、索引层、检索生成层、应用层。各层职责及核心技术如下表所示："));

const archRows = [
  row([cell("层级", 1500, { shading: "D5E8F0", bold: true }), cell("核心技术", 3000, { shading: "D5E8F0", bold: true }), cell("职责说明", 4726, { shading: "D5E8F0", bold: true })]),
  row([cell("应用层", 1500), cell("Java Spring Boot + Vue 3", 3000), cell("对话界面、打字机效果、引用溯源、会话管理、后台看板", 4726)]),
  row([cell("生成层", 1500), cell("LLM Qwen2.5-7B", 3000), cell("可信度评估、动态阈值拒答、强制引用生成", 4726)]),
  row([cell("检索层", 1500), cell("Python FastAPI + LangChain", 3000), cell("Query Rewrite、BM25+稠密向量双路召回、RRF融合、Cross-encoder Rerank精排", 4726)]),
  row([cell("索引层", 1500), cell("Elasticsearch + ChromaDB + PostgreSQL", 3000), cell("BM25稀疏索引、稠密向量索引、元数据存储", 4726)]),
  row([cell("数据接入层", 1500), cell("可插拔抽象接口 BaseDataLoader", 3000), cell("Mock/仿真数据、企微公文通API、PDF/Word附件解析", 4726)]),
];
children.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, columnWidths: [1500, 3000, 4726], rows: archRows }));
children.push(P(""));
children.push(P("数据流：用户Query → Query Rewrite → 混合召回（BM25+向量） → Rerank精排 → 可信度评估 → 低于阈值拒答/高于阈值LLM生成（强制引用） → 返回带溯源的答案给前端。"));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 五、可行性分析 ----
children.push(H1("五、可行性分析"));
children.push(H2("5.1 数据可行性"));
children.push(PNum("仿真数据预生成：基于任务书三大痛点，通过阿里云百炼Qwen-Plus批量生成50篇深大计软学院仿真公文通，覆盖评奖评优、保研推免、教务通知、科研竞赛、后勤服务五大类，每类含2-3个故意设计的陷阱（如：新旧推免文件并存测试时间过滤、正文写「名额见附件」测试跨正文附件检索）。"));
children.push(PNum("真实数据申请：同步向学校信息中心申请企微公文通只读接口，或直接导出近3个月公文通存档包。系统框架已通过BaseDataLoader抽象接口实现无缝切换，仅需修改一行配置即可替换数据源。"));
children.push(PNum("应急兜底：若接口审批延迟，使用SmartNotice论文公开高校公文通数据集（Plan C）完成预实验，后期替换为真实数据。"));

children.push(H2("5.2 技术可行性"));
children.push(PNum("RAG架构成熟：Lewis等2020年提出的RAG框架已成为事实标准，开源工具链完善（LangChain、LlamaIndex等），中文领域适配工具齐全（bge系列向量模型、jieba分词等）。"));
children.push(PNum("双端分离易实现：Java业务端（Spring Boot）与Python算法端（FastAPI）通过RESTful API通信，各司其职、解耦清晰。Python生态在NLP/RAG领域的丰富库支持与Java生态在企业级业务逻辑方面的成熟稳定形成互补。"));
children.push(PNum("算力成本可控：开题阶段用阿里云百炼Qwen-Plus API调用（约0.008元/千token，免费额度足够预实验）；后期可本地部署轻量7B模型（4bit量化仅需4-6GB显存）。纯Python BM25实现无需部署Elasticsearch，ChromaDB无需服务端进程。"));

children.push(H2("5.3 时间可行性"));
children.push(P("按任务书进度安排，将开发过程分为五个阶段，优先保障核心模块（数据、混合检索、防幻觉），非核心模块（多端适配、可视化）可后期迭代。开题阶段仅需完成技术路线设计与预实验验证（用仿真数据），无需完整系统。各阶段里程碑明确、依赖关系清晰，整体工期合理。"));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 六、进度安排 ----
children.push(H1("六、进度安排"));

const scheduleRows = [
  row([cell("时间", 2000, { shading: "D5E8F0", bold: true }), cell("任务", 4000, { shading: "D5E8F0", bold: true }), cell("阶段", 3826, { shading: "D5E8F0", bold: true })]),
  row([cell("2026.11.20-2026.12.11", 2000), cell("文献综述、开题报告、技术选型、预实验验证", 4000), cell("开题阶段", 3826)]),
  row([cell("2026.12.12-2027.01.15", 2000), cell("数据采集、结构感知切块、纯Python BM25索引、单路检索闭环", 4000), cell("数据与基础架构", 3826)]),
  row([cell("2027.01.16-2027.02.28", 2000), cell("稠密向量索引、混合检索（RRF融合）、Rerank精排、消融实验", 4000), cell("核心RAG优化", 3826)]),
  row([cell("2027.03.01-2027.03.31", 2000), cell("动态拒答阈值、强制引用溯源、评测集构建、全链路测试", 4000), cell("可信机制与评测", 3826)]),
  row([cell("2027.04.01-2027.04.30", 2000), cell("Java业务端、Vue前端完善、可视化看板、论文撰写、答辩准备", 4000), cell("收尾与论文", 3826)]),
];
children.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, columnWidths: [2000, 4000, 3826], rows: scheduleRows }));
children.push(P(""));
children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 七、预期成果 ----
children.push(H1("七、预期成果"));

children.push(H2("7.1 开题阶段"));
children.push(PNum("开题报告（含技术路线、系统框架、消融实验设计）"));
children.push(PNum("预实验报告（基于仿真数据验证结构感知切块的检索Recall提升）"));

children.push(H2("7.2 毕业设计阶段"));
children.push(PNum("完整的校园公文通可信问答系统：Java业务端（会话管理+引用溯源）+ Python算法端（RAG Pipeline）+ Vue 3前端（对话界面+打字机效果+溯源跳转）"));
children.push(PNum("消融实验数据集与代码：三组对比方案（单路向量 / 混合无重排 / 混合+重排）的完整实验数据"));
children.push(PNum("毕业论文：包含问题定义、系统设计、核心算法、实验评估、总结展望五大部分，1.5-2万字"));
children.push(PNum("演示Demo：录屏展示完整问答流程、引用溯源、拒答机制"));

children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 八、参考文献 ----
children.push(H1("八、参考文献"));
const refs = [
  "[1] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]//Advances in Neural Information Processing Systems. 2020: 9459-9474.",
  "[2] Gao Y, Xiong Y, Gao X, et al. Retrieval-Augmented Generation for Large Language Models: A Survey[J]. arXiv preprint arXiv:2312.10997, 2023.",
  "[3] Nogueira R, Cho K. Passage Re-ranking with BERT[J]. arXiv preprint arXiv:1901.04085, 2019.",
  "[4] SmartNotice: A Retrieval-Augmented Generation System for University Notifications[C]//IEEE International Conference on Big Data. 2023.",
  "[5] 刘啸. 基于混合搜索与大模型推理的RAG系统设计与实现[D]. 华中科技大学, 2024.",
  "[6] 李振宇. 面向垂直领域的检索增强对话生成研究[D]. 华南理工大学, 2024.",
  "[7] 高雅奇. 基于大模型和RAG的高校知识库问答系统[J]. 电脑知识与技术, 2024, 20(15): 38-40.",
  "[8] 江双五, 鲍媛媛, 张寅. 基于RAG的气象数据库问答模型[J]. 计算机工程与应用, 2024, 60(5): 227-236.",
  "[9] 赵静, 周辉, 刘建忠. 大模型RAG技术浅析[J]. 中国信息化, 2024(3): 62-64.",
  "[10] 于尚仟, 李建华, 徐明强. 面向学术长文本的多智能体RAG框架[J]. 计算机科学与探索, 2026, 20(2): 345-362.",
  "[11] 赵中元, 王彦军, 胡彦斌. 基于事件驱动知识图谱的RAG框架[J]. 计算机工程, 2026, 52(1): 178-186.",
  "[12] 陈亮, 李航. 大语言模型检索增强生成技术综述[J]. 中文信息学报, 2024, 38(8): 1-18.",
];
refs.forEach(r => children.push(P(r)));

children.push(new Paragraph({ children: [new PageBreak()] }));

// ---- 附录：预实验结果 ----
children.push(H1("附录 预实验结果"));
children.push(H2("A.1 实验设置"));
children.push(P("基于20篇仿真公文通数据，对比两种分块方案在纯Python BM25检索下的Top-K命中率差异，以及防幻觉拒答机制的有效性。分词采用字符级n-gram（零依赖），BM25参数k1=1.5、b=0.75。"));

children.push(H2("A.2 消融实验：分开 vs 拍扁"));
children.push(P("对比A（正文+每个附件单独成块，共39块） vs 对比B（正文+附件拍扁成一整块，共20块）。评测query由公告标题改写生成，共15条。结果如下："));

const ablRows = [
  row([cell("Top-K", 1500, { shading: "D5E8F0", bold: true }), cell("结构感知(分开)", 2000, { shading: "D5E8F0", bold: true }), cell("拍扁(Baseline)", 2000, { shading: "D5E8F0", bold: true }), cell("提升", 2000, { shading: "D5E8F0", bold: true })]),
  row([cell("Top-1", 1500), cell("93%", 2000), cell("93%", 2000), cell("+0%", 2000)]),
  row([cell("Top-3", 1500), cell("100%", 2000), cell("100%", 2000), cell("+0%", 2000)]),
  row([cell("Top-5", 1500), cell("100%", 2000), cell("100%", 2000), cell("+0%", 2000)]),
];
children.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, columnWidths: [1500, 2000, 2000, 2000], rows: ablRows }));
children.push(P("注：20篇数据量有限，两种方案均表现良好。后续扩展至50+篇并引入条款化正则切分后，预期结构感知方案将体现显著优势。"));

children.push(H2("A.3 防幻觉评测"));
children.push(P("设计8条测试query，包含3条负样本（知识库中不存在，应拒答）和5条正样本（应正常回答），阈值设为0.01。混淆矩阵如下："));

const hallRows = [
  row([cell("TP（正确拒答）", 2500, { shading: "E2EFDA" }), cell("FP（错误拒答）", 2500, { shading: "E2EFDA" }), cell("FN（该答没答）", 2500, { shading: "E2EFDA" }), cell("TN（正确回答）", 2500, { shading: "E2EFDA" })]),
  row([cell("3", 2500), cell("0", 2500), cell("0", 2500), cell("5", 2500)]),
];
children.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE }, columnWidths: [2500, 2500, 2500, 2500], rows: hallRows }));
children.push(P("总准确率：100%；幻觉率：0%。预实验验证了基于BM25相似度分数的简单阈值策略已能有效区分「应拒答」与「应回答」场景。"));

// ============ 构建文档 ============
const doc = new Document({
  styles: {
    default: {
      document: {
        run: {
          font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT },
          size: 24
        }
      }
    },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 32, bold: true, font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT } },
        paragraph: { spacing: { before: 240, after: 240 }, outlineLevel: 0, keepNext: false, keepLines: false } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 28, bold: true, font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT } },
        paragraph: { spacing: { before: 200, after: 180 }, outlineLevel: 1, keepNext: false, keepLines: false } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 24, bold: true, font: { ascii: EN_FONT, hAnsi: EN_FONT, eastAsia: CJK_FONT } },
        paragraph: { spacing: { before: 120, after: 120 }, outlineLevel: 2, keepNext: false, keepLines: false } },
    ]
  },
  numbering: {
    config: [
      { reference: "bullets",
        levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2022", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
      { reference: "numbers",
        levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 720, hanging: 360 } } } }] },
    ]
  },
  sections: [{
    properties: {
      page: {
        size: { width: 11906, height: 16838 }, // A4
        margin: { top: 1440, right: 1440, bottom: 1440, left: 1800 }
      }
    },
    children
  }]
});

Packer.toBuffer(doc).then(buffer => {
  fs.writeFileSync("D:\\campus-rag\\thesis\\开题报告_潘博文_v2.docx", buffer);
  console.log("✅ 开题报告生成完成！");
  console.log("   路径：D:\\campus-rag\\thesis\\开题报告_潘博文.docx");
});
