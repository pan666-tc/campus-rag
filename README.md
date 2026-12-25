# 基于检索增强生成（RAG）的校园公文通可信问答系统

深圳大学本科毕业设计项目。系统以校园公文通通知公告为知识库，提供带**引用溯源**和**置信度拒答**的可信问答能力，避免大模型"一本正经地胡说"。

整体采用三层分离架构：

```
浏览器
  │  http://localhost:5173
  ▼
Vue 3 前端（Vite + Element Plus + Pinia）
  │  /api 代理 → http://localhost:8080
  ▼
Java 业务端（Spring Boot 3 + MyBatis-Plus + H2 + JWT + Spring Security）
  │  HTTP（RestTemplate）→ http://localhost:8000/api/rag/query
  ▼
Python RAG 服务（FastAPI）
  Query Rewrite（规则版，口语→规范）→ 分块 → BM25 + bge 向量 → RRF 融合 → bge-reranker
  → 置信度阈值拒答 → LLM 生成 + 强制引用
```

---

## 一、环境要求

| 组件 | 版本 | 说明 |
|---|---|---|
| JDK | 17 | 本机路径 `D:\tools\jdk\jdk17`；需设置 `JAVA_HOME` |
| Maven | 3.9+ | 走 `.mvn/settings-local.xml`，依赖从阿里云镜像下载 |
| Python | 3.10+（建议 3.11） | 已建好虚拟环境 `python-api\venv` |
| Node.js | 18+（本机 v24） | 前端构建与开发服务器 |

> 端口约定：Python `8000`、Java `8080`、前端开发服务器 `5173`。Java 端 H2 数据库为文件库，数据落在 `java-api\data\campus_rag.mv.db`，无需单独安装 MySQL。

### 配置大模型密钥（可选，但强烈建议）

不配也能跑，但 `LLMGenerator` 会用 Mock 拼接答案；配上才是真正的 qwen-plus 生成。

1. 到阿里云百炼控制台 https://bailian.console.aliyun.com/ 右上角「API-KEY」创建密钥；
2. 打开项目根目录的 `.env.local`，把 key 填到等号右边（不加引号、不留空格）：

```
DASHSCOPE_API_KEY=sk-你的32位密钥
```

`.env.local` 已被 `.gitignore` 忽略，不会进版本库。读取优先级：命令行显式传参 > 系统环境变量 > `.env.local`。

验证是否生效：重启 Python 服务后访问 `http://localhost:8000/health`，`llm` 字段应从 `mock` 变成 `qwen-plus`。

---

## 二、启动顺序（重要）

**必须按 Python → Java → 前端的顺序启动**，因为 Java 启动后要调 Python 的接口，前端代理指向 Java。

### 1. 启动 Python RAG 服务（端口 8000）

```powershell
cd D:\campus-rag\python-api
$env:HF_HUB_OFFLINE = "1"          # 用本地已下载的模型，避免联网
$env:PYTHONIOENCODING = "utf-8"    # Windows 控制台中文不乱码
venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 首次启动需要加载 bge 向量模型 + bge-reranker 模型，约 1~2 分钟；之后命中向量缓存，约 10 秒。
- 验证：访问 `http://localhost:8000/health`，应返回：

```json
{"status":"ok","data_source":"notices_50.json","chunk_count":2178,"llm":"qwen-plus","rerank":true}
```

- 接口文档：`http://localhost:8000/docs`

### 2. 启动 Java 业务端（端口 8080）

```powershell
cd D:\campus-rag\java-api
$env:JAVA_HOME = "D:\tools\jdk\jdk17"
$env:Path = "D:\tools\jdk\jdk17\bin;$env:Path"
mvn -q -s .mvn\settings-local.xml spring-boot:run
```

- 验证：访问 `http://localhost:8080/api/health`，应返回：

```json
{"code":200,"message":"success","data":{"service":"campus-rag-java","status":"up"}}
```

- 接口文档（Swagger UI）：`http://localhost:8080/swagger-ui.html`
- H2 控制台：`http://localhost:8080/h2-console`（JDBC URL 填 `jdbc:h2:file:./data/campus_rag;MODE=MySQL;DATABASE_TO_LOWER=TRUE;AUTO_SERVER=TRUE`，用户名 `sa`，密码空）
- 首次启动会自动执行 `schema.sql` 建表（`CREATE TABLE IF NOT EXISTS`，可重复执行）。

### 3. 启动 Vue 前端（端口 5173）

```powershell
cd D:\campus-rag\frontend
npm install          # 仅首次需要（已装过可跳过）
npm run dev -- --host 127.0.0.1 --port 5173
```

- 打开浏览器访问 `http://localhost:5173`
- 开发服务器把 `/api` 开头的请求代理到 `http://localhost:8080`，所以不需要在 Java 端额外配 CORS（Java 端已额外开启 CORS 白名单，直连 8080 也能用）。
- 生产构建：`npm run build`，产物在 `frontend\dist`。

---

## 三、功能验证步骤

1. 打开 `http://localhost:5173`，会自动跳到 `/login`。
2. 切到「注册」tab，填用户名（≥3 位）和密码（≥6 位）注册；成功后自动切回登录 tab。
3. 用刚注册的账号登录，进入聊天页 `/chat`。
4. **正样本提问**（知识库能答）：输入「国家奖学金评审的条件有哪些？」→ 返回带 `[1][2][3]` 引用标记的答案，下方显示置信度标签（如 0.99）和「引用来源」卡片列表，侧边栏出现记为「已答」的历史记录。
   - 试一句口语化的「饭卡丢了咋整」，答案上方会多出一行蓝色提示「已按规范问法检索：校园一卡通丢失挂失补办」，可直观看到 Query Rewrite 起作用。
5. **负样本提问**（知识库答不了）：输入「今天食堂几点关门？」→ 正确拒答，回答为「抱歉，未在校园公文通中找到与您问题相关的有效信息…」，置信度远低于 0.8。
6. 点击侧边栏历史条目可回看该次问答；「＋ 新对话」清空当前对话区；「退出」清除本地 token 并回到登录页。

---

## 四、接口一览

| 方法 | 路径 | 鉴权 | 请求体 | 说明 |
|---|---|---|---|---|
| POST | `/api/auth/register` | 否 | `{username, password, nickname}` | 注册，密码 BCrypt 加密存库 |
| POST | `/api/auth/login` | 否 | `{username, password}` | 登录，返回 `{token, userId, username, nickname}` |
| POST | `/api/chat` | Bearer token | `{query, topK=5, threshold=0.95}` | 提问（非流式），返回一条 `QaHistory`（含 answer、citations、confidence、shouldReject 等） |
| POST | `/api/chat/stream` | Bearer token | 同上 | 提问（**SSE 流式**），边检索边生成边推送，末了补发 `history` 事件 |
| GET | `/api/chat/history` | Bearer token | - | 当前用户的问答历史列表 |
| GET | `/api/health` | 否 | - | Java 端健康检查 |
| POST | `/api/rag/query` | 否（Python 端） | `{query, top_k=5, threshold=0.95}` | Python RAG 核心问答接口 |
| POST | `/api/rag/query/stream` | 否（Python 端） | 同上 | Python RAG 流式接口（SSE） |
| GET | `/health` | 否（Python 端） | - | Python 端健康检查 |

统一响应包装：`{"code": 200, "message": "success", "data": ...}`；业务失败时 `code` 非 200，前端 axios 拦截器统一提示。

`QaHistory` 字段：`id, userId, query, rewrittenQuery, answer, citations, retrieved, confidence, shouldReject, hallucinationRisk, createdAt`。其中 `citations` 和 `retrieved` 是 **JSON 字符串**（Java 端存 CLOB），前端用 `parseJson` 解析后再渲染；`rewrittenQuery` 是规则改写后实际用于检索的问法，与 `query` 相同表示未改写，前端据此决定是否显示"已按规范问法检索：xxx"提示。

---

## 五、目录结构

```
D:\campus-rag\
├── README.md              # 本文件
├── python-api\            # Python RAG 服务（FastAPI）
│   ├── app\
│   │   ├── main.py        # FastAPI 入口，/api/rag/query、/health
│   │   ├── config.py      # 数据源切换（DATA_SOURCE = mock / wechat）
│   │   ├── core\          # chunker / retriever / generator / rewriter（规则版 Query Rewrite）
│   │   ├── index\         # vector_index / reranker
│   │   └── data\          # 数据加载器（mock_loader、wechat_loader）
│   ├── data\mock\         # notices_50.json（123 篇仿真公文通：原 5 类 73 篇 + 扩展 6 类 50 篇，另见 generate_dataset_extra.py）
│   ├── .cache\            # 向量缓存文件（emb_*.npy）
│   ├── venv\              # Python 虚拟环境
│   └── *.py               # 评测脚本（eval_e2e.py 等）与标定脚本
├── java-api\              # Java 业务端（Spring Boot 3）
│   ├── pom.xml
│   ├── .mvn\settings-local.xml   # 阿里云镜像配置
│   └── src\main\
│       ├── java\com\campusrag\
│       │   ├── controller\   # AuthController / ChatController / HealthController
│       │   ├── service\      # AuthService / ChatService / RagService
│       │   ├── security\     # JwtUtil / JwtAuthenticationFilter / SecurityConfig / CurrentUser
│       │   ├── entity\ mapper\ dto\ exception\ result\ config\
│       └── resources\application.yml、schema.sql
├── frontend\              # Vue 3 前端
│   ├── package.json、vite.config.js、index.html
│   └── src\
│       ├── api\           # request.js（axios 封装）、auth.js、chat.js
│       ├── stores\        # user.js（Pinia 用户状态）
│       ├── router\        # 路由 + 登录守卫
│       └── views\         # LoginView.vue、ChatView.vue
└── models\                # 本地模型文件（bge 向量、bge-reranker）
```

---

## 六、常见问题

**Q1：Maven 拉依赖卡住 / 连不上内网 Nexus？**
必须带 `-s .mvn\settings-local.xml`，该文件把镜像指向阿里云并指定本地仓库 `D:/DevCache/m2/repository`。不加 `-s` 会走默认 settings 里连不上的内网 Nexus。

**Q2：`mvn` 或 `java` 报版本不对？**
本机默认 JDK 可能是 1.8。每条命令前显式设置 `$env:JAVA_HOME = "D:\tools\jdk\jdk17"` 并把其 `bin` 放到 `PATH` 最前。

**Q3：PowerShell 里用 `Invoke-RestMethod` 发中文提问，结果全被拒答（置信度 0.001）？**
这是 PowerShell 5 的编码问题，中文被按系统编码发出导致乱码，不是接口 bug。测试请用 Python `urllib` 显式 UTF-8 发送，或直接在浏览器页面里提问。

**Q4：Python 启动报 `SyntaxError: (unicode error) 'unicodeescape'`？**
`main.py` 顶部 docstring 含 Windows 路径，必须写成 `r"""..."""` 原始字符串。

**Q5：Python 启动很慢？**
首次要加载两个 bge 模型。之后向量索引命中 `.cache\emb_*.npy` 缓存，约 10 秒。

**Q6：没有设置 `DASHSCOPE_API_KEY`，答案是什么？**
此时 `LLMGenerator` 用 Mock 生成，只返回引用拼接的结构化答案，用于展示链路；在 `.env.local` 填好 key（或设置同名环境变量）并重启 Python 服务后自动切换为真实 `qwen-plus` 生成。`/health` 的 `llm` 字段会从 `mock` 变为 `qwen-plus`。

**Q7：如何切换到企微真实数据源？**
修改 `python-api\app\config.py` 里的 `DATA_SOURCE = "wechat"`，并在 `DATA_CONFIG["wechat"]` 填入 `api_key`、`corp_id`（只读接口）。

**Q8：前端能直接访问 8080 吗？**
可以。开发时页面走 5173 代理；Java 端 `SecurityConfig` 已开启 CORS，直连 8080 也允许。

---

## 七、关键参数说明

- **拒答阈值 `threshold = 0.95`**：取检索结果 top-1 的 `rerank_score` 作为置信度。
  - 标定脚本：`calibrate_threshold.py`（v2 版，**走完整链路含 Query Rewrite**，35 条正样本 / 26 条负样本，语料 123 篇 / 2178 块）
  - 分布：正样本 **0.9611 ~ 0.9996**（均值 0.9924），负样本 **0.0190 ~ 0.9367**（均值 0.4543）
  - 取值理由：0.95 落在最大负样本 0.9367 之上、最小正样本 0.9611 之下，两侧都有余量，判别准确率 100%（61/61）
  - 为什么从 0.8 改到 0.95：v1 标定只用 5 正 / 5 负，掩盖了口语问法的分数塌陷；接入 Query Rewrite 后正样本普遍抬到 0.96+，阈值才有上移空间，同时能挡住「深圳大学排名多少」这类同词不同义的误命中（0.9306）
  - 代价：阈值偏高偏保守，宁可拒答也不误答；语料规模变大后需重新标定
- **`topK = 5`**：混合检索返回前 5 个块送 reranker。
- **检索链路**：Query Rewrite（规则版，口语→规范，多候选取最高分）→ BM25（jieba 分词）+ bge 稠密向量 → RRF 融合 → bge-reranker 重排 → 阈值拒答 → LLM 生成并强制附带 `[n]` 引用。
- **评测脚本**：`generate_dataset_extra.py`（扩展仿真语料，见第五节目录结构）、`eval_ablation_formal.py`（正式消融，见第十节）、`eval_threshold_curve.py`（阈值-准确率曲线，见第十一节）、`eval_latency.py`（耗时分解，见第十二节）、`collect_hallucination_eval.py`（生成样本落盘供人工核验，见第十三节）、`eval_ablation.py`（早期分块对比，归档）、`eval_traps.py`（诱导陷阱）、`eval_vector.py`、`eval_rerank.py`、`eval_rewrite.py`（规则改写前后对比）、`eval_e2e.py`（端到端）、`calibrate_threshold.py`（阈值标定），结果在同名 `*_result.txt`。

### 生成 prompt 的约束（防"推断式幻觉"）

实测发现，prompt 只写"禁止编造信息"挡不住模型的"合理补全"——例如国家奖学金问题，它会输出"虽未展开具体内容，但结合同类奖学金要求，可确认需满足…"，而引用指向的原文并没有这句话。因此 [generator.py](file:///D:/campus-rag/python-api/app/core/generator.py) 里把规则写成三组硬约束：

| 组 | 约束 |
|---|---|
| 事实边界 | 只用参考内容；禁止推断、联想、"合理补全"；只答一部分时，用**一句话合并**说明"通知中未说明 X、Y"，不逐条罗列；"未说明"只指参考内容确实没有的属性，已写出的条目不得说成未说明，不得写"未说明…统一名称/通用安排"这类对问题本身的评论 |
| 逐字照抄 | 文件名、附件名、表格名、系统名必须从参考内容逐字照抄，不得补全或改写；原文只给简称或"详见附件"就照原样写 |
| 限制性表述 | "不可兼得""不得""仅限""须""方可"等原文表述必须原样保留；"不可兼得"不得改写成"未获得"；原文用"面向""可"等中性表述时不得自行加"仅限""必须" |
| 引用要求 | 每条结论后必须带 `[n]`；编号只能取自参考内容，不得编造或错配 |
| 输出格式 | 不复述问题、不写套话；分点作答，最多 5 条要点，200 字以内 |

> 后两条（逐字照抄、限制性表述）是第十三节人工核验后新增的：原两条幻觉样本分别属于"补全附件名"和"把『不可兼得』改写成『未获得』"。扩语料后按 18 条正样本复核，这两处已按原文原样输出（#1 附件名逐字来自 [4]，#4 回到"不可兼得[1]"）；但复核同时发现"未说明 X"仍会被过度使用（3/18，见第十三节），说明该约束只靠自然语言提示无法根治。

调用参数：`temperature=0.2`（可信问答要稳定复现）、`max_tokens=600`。非 200 响应会抛 `RuntimeError` 而不是静默返回空串。

**实测耗时**：正常回答 12~20 秒（耗时主要在 DashScope 远端生成），拒答路径约 5 秒——因为拒答在调用模型之前就返回了，这也是"先阈值后生成"设计的一个可观测证据。

## 八、规则版 Query Rewrite 说明

**要解决的问题**：bge-reranker 对口语化问法打分偏低。实测「校园一卡通丢了怎么办」得 0.982，改成「我校园卡找不到了怎么办」只有 0.487，低于阈值 0.8 被误拒，而两次检索命中的其实是同一篇《关于校园一卡通充值及补办服务调整的通知》——错在问法不规范，不在检索。

**实现**（`app/core/rewriter.py`）：三层逐级生成候选问题，再由 `HybridRetriever.retrieve_best()` 取分数最高的那组检索结果。

| 层 | 作用 | 示例 |
|---|---|---|
| L1 口语清洗 | 去掉「请问/你好/我/一下」等无信息词 | 我校园卡找不到了 → 校园卡找不到了 |
| L2 实体归一 | 口语简称 → 公文规范名 | 饭卡 / 校园卡 / 卡 → 校园一卡通；保研 → 推荐免试研究生；国奖 → 国家奖学金 |
| L3 意图归一 | 口语意图 → 公文表述 | 丢了 / 找不到了 → 「校园一卡通丢失挂失补办」；几个名额 → 「国家奖学金名额分配」 |

**安全约束**：只有同时命中实体和意图才做 L3 扩展，且绝不生成"只留实体"的裸扩展。否则「中南大学图书馆在哪」会被改写成「图书馆」，反而命中本校图书馆通知造成误答（实测该陷阱分数会从 0.099 涨到 0.980）。

**效果**（`eval_rewrite.py`，31 条样本）：

| 指标 | 改写前 | 改写后 |
|---|---|---|
| 正样本通过率（含 10 条口语同义问法） | 47.4%（9/19） | **100%（19/19）** |
| 负样本拒答率（含 5 条陷阱） | 100%（12/12） | **100%（12/12）** |
| 总判定正确率 | 67.7%（21/31） | **100%（31/31）** |

端到端回归 `eval_e2e.py` 仍为 14/14。

**已知局限**：
- 词表是人工维护的，覆盖不到的词（如「饭票丢了」）不会触发改写；后期接 qwen-plus 后把 `rewrite()` 换成 LLM 改写即可，调用方接口不变。
- 改写会拉升个别陷阱类问题的分数，但目前仍低于阈值。实测「校医院体检预约流程」0.378 → 0.583、「宿舍空调维修电话」0.169 → 0.447，均未越过 0.95，但阈值安全边际比之前小了。换成 LLM 改写后必须重新标定阈值。
- 改写只用于检索，答案生成仍用原问题，避免改写引入的事实偏差进入回答。

## 九、流式输出（SSE）说明

**解决的问题**：非流式时，用户点发送后要干等 12~20 秒才有反应，什么都看不到。改成流式后：2 秒内先给"按什么检索"的反馈，5 秒左右开始吐字，9 秒左右结束。

**三层各自的职责**：

| 层 | 做法 |
|---|---|
| Python | `/api/rag/query/stream` 用 `StreamingResponse` 推 SSE；`dashscope.Generation.call(stream=True, incremental_output=True)` 逐段产出；无 key 时把 Mock 答案切块吐出，保证没 key 也能验证前端链路 |
| Java | `StreamingResponseBody` + `RestTemplate.execute` 边读边写，**原样透传**不缓存；同时累计文本，收到 `done` 事件后解析并落库，再补发一条 `history` 事件 |
| Vue | 不用 EventSource（只能 GET、带不了 token），改用 `fetch` + `ReadableStream` 手动切 SSE 帧，边收边 `answer += delta` |

**事件序列**：

```
meta       马上（几十毫秒）  {rewritten_candidates, threshold}
retrieval  约 2~5 秒         {rewritten_query, confidence}   实际用哪句检索
delta      ×N                {text}                          答案增量
done                         {answer, citations, confidence, should_reject, hallucination_risk, retrieved}
history                      {id}                            落库后的记录 id，前端据此刷新侧边栏
reject / error               拒答（不调模型）或生成失败
```

**两个踩过的坑**（也是这套实现里最关键的地方）：

1. **检索必须放进生成器内部**。第一版把检索写在路由函数里，结果 `meta` 事件要等检索完（约 18 秒）才发出去，流式等于白做。现在 `meta` 在检索之前就 yield，改写是纯规则匹配，几十毫秒。
2. **Vite dev 代理不会在上游结束后给客户端发结束帧**。直连 Java 时连接 3.5 秒正常 EOF，经 5173 代理则一直挂着。所以前端不依赖 EOF 判断结束，而是以 `history`（成功）或 `error`（失败）事件作为收尾标志，并主动 `reader.cancel()` 释放连接。

**顺带的性能优化**：`retrieve_best` 增加 `early_stop=0.98`——CPU 上 bge-reranker 每次精排约 5 秒，某个候选已经拿到 0.98 以上就没必要再试后面的候选（取最高分的语义不变，结论不会变），口语问法场景通常只跑 1 个候选就结束。

**实测时序**（「饭卡丢了咋整」，经 5173 代理全链路）：

| 节点 | 时间 |
|---|---|
| meta（候选问法） | 2.05s |
| retrieval（实际按「校园一卡通丢失挂失补办」检索，conf 0.996） | 4.64s |
| 首个 delta | 4.95s |
| done（241 字 / 5 条引用，共 34 个增量） | 8.82s |
| history（id 落库） | 8.83s |

同一问题改造前需要 20~28 秒才有完整答案，且全程白屏。

## 十、消融实验（各组件贡献拆解）

**目的**：回答"链路里每个组件到底值不值"——每次只关掉一个组件，其余保持线上默认，用**同一批语料、同一批样本**对比。

**设置**：语料 123 篇仿真公文通 / 2178 块；样本沿用阈值标定 v2 的 35 正 + 26 负（含口语问法与易被"拽进"领域的陷阱）；阈值仍取 0.95。

**结果**（`eval_ablation_formal.py` → `eval_ablation_formal_result.txt`）：

| 配置 | 向量 | 精排 | 改写 | Top-1 命中 | Top-5 命中 | MRR | 正通过 | 负拒答 | 总判定准确率 |
|---|---|---|---|---|---|---|---|---|---|
| A 完整版 | 开 | 开 | 开 | 88.6% | 88.6% | 0.8857 | 35/35 | 26/26 | **100.0%** |
| B 关改写 | 开 | 开 | 关 | 88.6% | 91.4% | 0.9000 | 30/35 | 26/26 | 91.8% |
| C 关精排 | 开 | 关 | 开 | 77.1% | 91.4% | 0.8343 | — | — | — |
| D 关向量 | 关 | 关 | 开 | 60.0% | 88.6% | 0.6900 | — | — | — |

> 说明：C（关精排）只剩 RRF 分数、D（关向量）没有置信度，量纲与 `rerank_score` 不同，不能和 0.95 比，判定列标 "—"，只比较排序类指标（命中率 / MRR）。

**三点结论**：

1. **向量检索贡献最大**：D 纯 BM25 单路 Top-1 只有 60.0%、MRR 0.6900；补上向量 + RRF + 精排（A）后升到 88.6% / 0.8857。
2. **精排贡献第二**：C 关掉 reranker 后 Top-1 从 88.6% → 77.1%、MRR 0.8857 → 0.8343，说明 cross-encoder 确实在拉开正确文档的名次。
3. **Query Rewrite 的价值在"判定"不在"排序"**：B 关掉改写后 Top-1/MRR 与 A 持平甚至略高（0.9000），但**正样本通过率从 35/35 掉到 30/35**——那 5 条口语问法被阈值误拒，总判定准确率 100.0% → 91.8%。这正对应第八节：改写解决的是"问法不规范导致分数塌陷"，而不是提升排序名次。

**两点要老实说明（写论文别写过头）**：

- A 的 Top-1 = Top-5 = 88.6%：35 条正样本里有些问题同时对应多篇相关公告（「推免」可命中多篇细则），用单一标题关键词判"正确文档"偏严，换个口径命中率还会更高。
- C/D 的 Top-5（91.4% / 88.6%）反而高于 A（88.6%）：因为 `retrieve_best` 带 `early_stop=0.98`，候选分数够高就提前停，不再试后面的候选，Top-5 的候选池因此可能变小。这是"用一点排序多样性换一次数秒的精排耗时"的取舍，`early_stop` 的代价也因此有了数据支撑。

## 十一、阈值-准确率曲线

**目的**：第七节只给了 0.95 这一个标定点，这里把阈值从 0.50 扫到 0.99，看准确率怎么随阈值变化，说明 0.95 不是拍脑袋、而是落在安全区间里。

**设置**：完整链路（改写 + 混合检索 + Rerank），语料 123 篇 / 2178 块，样本 35 正 + 26 负；对每条样本算 top-1 `rerank_score`，再按阈值 t 统计正通过（conf ≥ t）、负误放（负样本 conf ≥ t）与总准确率。

**结果**（`eval_threshold_curve.py` → `eval_threshold_curve_result.txt`）：

| 阈值 | 正通过 | 负误放 | 总准确率 |
|---|---|---|---|
| 0.50 | 35/35 | 11/26 | 82.0% |
| 0.60 | 35/35 | 8/26 | 86.9% |
| 0.80 | 35/35 | 6/26 | 90.2% |
| 0.90 | 35/35 | 3/26 | 95.1% |
| 0.93 | 35/35 | 2/26 | 96.7% |
| 0.94 | 35/35 | 0/26 | 100.0% |
| **0.95（当前）** | **35/35** | **0/26** | **100.0%** |
| 0.96 | 35/35 | 0/26 | 100.0% |
| 0.97 | 33/35 | 0/26 | 96.7% |
| 0.9836 | 33/35 | 0/26 | 96.7% |
| 0.985 | 32/35 | 0/26 | 95.1% |
| 0.99 | 29/35 | 0/26 | 90.2% |

**关键阈值**：

- 正样本分数区间 `[0.9611, 0.9996]`（均值 0.9924）；负样本 `[0.0190, 0.9367]`（均值 0.4543）
- 安全区间 `(0.9367, 0.9611)`，宽 0.0244；当前阈值 0.95 距下沿 0.0133、距上沿 0.0111，两侧都有余量，61/61 全对
- 0.93 以下始终有负样本漏进来（「深圳大学校长是谁」0.9367、「深圳大学排名多少」0.9306、「校医院体检预约流程」0.9143，都是同词不同义被 reranker 骗到高分）；0.97 起开始误拒正样本（「校车时刻表」0.9611 最先掉）
- 汇总：**阈值低于 0.9367 会放进陷阱，高于 0.9611 会误拒正样本；安全区间宽 0.0244，0.95 在区间内两侧均有余量**

**三点要老实说明**：

- 这条曲线是"平台型"而非尖峰型：准确率在 0.94~0.96 整段都是 100%，不是只有 0.95 行。选 0.95 的理由是**离两侧边界都留了余量**（近下沿 0.0133 / 近上沿 0.0111），而不是它有什么特殊。
- 扩语料后安全区间从 0.0531 收窄到 **0.0244**，余量从两侧各约 0.02~0.03 降到 0.011~0.013。原因是新语料里出现了更多"语义邻近但答非所问"的公告（游泳馆/班车/食堂这类生活服务类），把部分负样本的分数抬高了。这说明**语料越杂，阈值窗口越窄**，是这套拒答机制的真实局限。
- 样本量 61 条仍有限，安全区间宽 0.0244，所以这套阈值只对当前语料和模型分布成立；换语料（如接企微真实数据）后必须重跑 `calibrate_threshold.py` 和本脚本。

## 十二、耗时分解

**目的**：回答"一次提问的几秒到底花在哪"——为性能优化和流式体验提供依据。

**设置**（`eval_latency.py` → `eval_latency_result.txt`）：线上默认链路（改写 + 混合检索 + Rerank + LLM），语料 123 篇 / 2178 块，三组样本各 10 条：A 规范问法、B 口语问法、C 拒答样本；逐段计时（改写 / BM25 / 向量 / RRF / rerank / LLM）。

**结果**（各组均值，单位 ms）：

| 组 | 改写 | BM25 | 向量 | RRF | rerank | LLM | 总耗时 |
|---|---|---|---|---|---|---|---|
| A 规范问法 | 0.1 | 2.8 | 249.9 | 0.10 | 2722.4 | 4523.4 | **7856.5** |
| B 口语问法 | 0.0 | 2.0 | 236.8 | 0.10 | 2784.8 | 3646.3 | **7879.8** |
| C 拒答样本 | 0.0 | 2.4 | 227.8 | 0.10 | 3075.0 | 0.0 | **4189.7** |

**结论**：

1. **改写是纯规则匹配，<1ms 可忽略；BM25 1~3ms、向量 200~300ms、RRF <1ms**——这几段都是轻量级，不是瓶颈。
2. **检索端耗时几乎全部在 CPU 上的 bge-reranker 精排**（单候选数百毫秒到数秒，均值约 2.7~3.1s，占检索耗时的 90%+）。这也是 `early_stop=0.98` 能省时间的原因：候选分数够高就不跑后续候选的精排。
3. **生成端 LLM 占主导**（qwen-plus 远端生成均值 3.6~4.5s，偶发 20s+ 长尾）；拒答样本在阈值判断处直接返回不调模型，所以 C 组 LLM 耗时为 0。
4. 优化落点因此很清楚：检索侧只能压 rerank（量化 / 缓存 / GPU），生成侧本地无法压缩，已经在体验层用 SSE 流式首字掩盖。

## 十三、生成引用正确性与幻觉率（人工核验）

**目的**：第十~十二节都是检索/判定侧的自动指标，回答"生成的内容到底可不可信"必须人读原文对照。这里跑完整链路（改写 + 混合检索 + 精排 + 阈值 0.95 + qwen-plus）把样本落盘，再逐条人工核验。

**设置**：`collect_hallucination_eval.py` 生成 `eval_hallucination_samples.json`（每条含问题、改写后问题、置信度、回答、top-5 参考块原文、机器可判对照 `auto_check`、人工标注 `human`）；语料 123 篇 / 2178 块，样本 28 条 = **18 正**（原五类各 3 条 + 扩展语料后新增的校园生活类 3 条，含口语问法）+ **10 负**（域外 + 陷阱「深圳大学排名多少」）。结果汇总在 `eval_hallucination_result.txt`。

**指标口径**：

| 指标 | 定义 |
|---|---|
| 引用正确 | 回答中每条带 `[n]` 的事实性要点，都能在第 n 号参考块原文找到依据 |
| 幻觉 | 回答出现参考块原文没有、或与原文语义不等价的内容；**含"错误声称未说明"**（断言某项信息通知未写，而参考块里其实写了） |
| 拒答正确 | 负样本 reject=True 视为正确（未生成内容，无引用、无编造） |

**结果**：

| 指标 | 数值 |
|---|---|
| 机器可判：正样本无越界引用 / 无空引用 | 18/18 |
| 机器可判：负样本全部拒答 | 10/10 |
| 引用正确率 | **18/18 = 100.0%** |
| 幻觉率 | **3/18 = 16.7%**（全部为正样本） |
| 拒答正确率 | **10/10 = 100.0%** |

**三条幻觉样本（同一类型：错误声称"未说明"）**：

- **#1 国家奖学金名额分配**：说"未说明本科生名额分配的总依据细则"，但参考块 [3] 已写明"依据在校本科生人数及学科特点核定"。
- **#11 挑战杯怎么报名**：说"未说明申诉具体流程"，但参考块 [5] 已写明"公示期后 3 个工作日内提交书面申诉材料至院学生工作办公室（N802）"。
- **#14 新生体检什么时候**：说"未说明除粤海校区外的其他校区安排"，但参考块 [1] 已列【丽湖校区体检点】10月20–27日每日下午开放；该条另有一句无意义残句"未说明具体开始年份以外的年份"。

> 上一轮（扩展语料前）发现的两条幻觉——附件名被补全、把"不可兼得"改写成"未获得"——本轮**已消除**：#1 的附件名逐字来自参考块 [4]，#4 第 5 点恢复为"国家励志奖学金与国家奖学金不可兼得[1]"。说明第七节新增的"逐字照抄 / 限制性表述"两条约束确实起作用。

**结论**：

1. **引用可信**：18 条正样本的每条带 `[n]` 要点都能落到所引参考块，无张冠李戴、无越界编号——"强制 `[n]` + 编号只能取自参考内容"的约束有效。
2. **幻觉率 16.7%（3/18），且零编造**：三条都不是凭空捏造数值/日期/名称，而是"把参考块里已写的内容说成未说明"。这是收紧 prompt 后新暴露的副作用——为提高"缺失就直说"的守规率，模型倾向多报"未说明"。已在 prompt 规则 3 补一句"已写出的不得说成未说明"，但该约束在字面上仍被绕过，说明**单纯加规则不是根治手段**，后续应改为让模型逐条输出"依据块编号 + 原文片段"再由程序校验。
3. **拒答正确率 100%**：10 条域外+陷阱全部拒答，置信度 0.17~0.94，陷阱「深圳大学排名多少」0.931 与「深圳大学校长是谁」0.937 最接近阈值但仍低于 0.95，与第十一节安全区间下沿 0.9367 相互印证。
4. **样本量有限**（正 18 / 负 10）为人工精读样本，只作趋势参考；如需论文级统计应扩样并做多人标注（Kappa）。
