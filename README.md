# 基于检索增强生成（RAG）的校园公文通可信问答系统

深圳大学本科毕业设计项目。系统以校园公文通通知公告为知识库，提供带**引用溯源**和**置信度拒答**的可信问答能力，避免大模型"一本正经地胡说"。

**核心特性**：

- **混合检索**：BM25 + bge 向量 + RRF 融合 + bge-reranker 精排，每个组件的贡献都有消融实验数据支撑
- **可信问答**：top-1 `rerank_score` 作置信度，阈值 0.95 拒答（标定安全区间 0.9367~0.9611），答不上就明说，不硬编
- **引用溯源**：生成强制带 `[n]` 引用，配合防幻觉 prompt，人工核验引用正确率 100%
- **问法鲁棒**：检索前先用大模型理解口语化问题、整理成规范检索式并识别意图（规则改写兜底），不再靠人工一条条补词表；列表式查询（"最近有哪些 X"）分流到公告清单应答
- **流式体验**：SSE 三层贯通，首字即显，不用干等十几秒

**研究文档**：实验数据与对比分析见 [docs/experiments.md](docs/experiments.md)，技术设计见 [docs/design.md](docs/design.md)，版本改动见 [CHANGELOG.md](CHANGELOG.md)。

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
  查询理解（LLM 优先，规则兜底）→ 分块 → BM25 + bge 向量 → RRF 融合 → bge-reranker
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
│   │   ├── core\          # chunker / retriever / generator / llm_rewriter（LLM 查询理解）/ rewriter（规则兜底）/ intent / notice_lister
│   │   │                  # intent（查询意图识别）/ notice_lister（公告列表应答，见第十四节）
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


---

## 七、文档导航

| 文档 | 内容 |
|---|---|
| [docs/design.md](docs/design.md) | 关键参数、查询理解（LLM 优先 + 规则兜底）、SSE 流式输出 |
| [docs/experiments.md](docs/experiments.md) | 消融实验、阈值-准确率曲线、耗时分解、幻觉人工核验、意图识别与列表应答 |
| [CHANGELOG.md](CHANGELOG.md) | 各版本改动记录 |
