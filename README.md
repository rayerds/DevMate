# DevMate

DevMate 是一个满足面试题要求的智能编程助手项目，包含：

- `uv` + Python 3.13
- LangChain Agent
- Tavily + MCP Streamable HTTP 搜索
- Chroma RAG 文档检索
- Skills 目录复用机制
- LangSmith 可观测性
- Docker / docker-compose 运行方式

## 目录结构

```text
src/devmate/
  agent.py
  cli.py
  config.py
  logging_config.py
  mcp_server.py
  models.py
  prompts.py
  skills.py
  rag/
  tools/
docs/
.tests/
.skills/
workspace/
```


## 0. Deep Agents 集成说明

项目现在优先支持 Deep Agents 运行模式：

- 使用 Deep Agents 内置文件系统工具，而不是自定义 `write_project_files` 之类工具
- 使用 `FilesystemBackend(root_dir=workspace)` 让 Agent 直接在工作区读写文件
- 使用 `.skills/<skill-name>/SKILL.md` 目录结构接入 Deep Agents Skills
- LangSmith 中会更容易看到单个主 trace 下的 planning / filesystem / external tool 调用

当 `config.toml` 中 `[deepagents].enabled = true` 时，普通请求会优先走 Deep Agents。
若本地还未安装 `deepagents` 依赖，运行时会明确报错提示。

## 1. 环境初始化

```bash
uv sync
cp config.toml config.local.toml
```

把 `config.local.toml` 里的 API Key 改成你自己的值。

## 2. 核心配置

### Chat 模型

DevMate 现在默认使用 MiniMax 的 OpenAI 兼容文本接口：

- Base URL: `https://api.minimax.io/v1`
- 默认模型：`MiniMax-M2`
- `temperature` 必须在 `(0.0, 1.0]`
- 可用 `reasoning_split = true`

MiniMax 官方文档还说明，OpenAI 兼容接口支持 `MiniMax-M2`、`MiniMax-M2.1`、`MiniMax-M2.5`、`MiniMax-M2.7` 等模型，且旧的 `function_call` 不支持，应使用 `tools`。citeturn905427view0

### Embedding 模型

RAG 的 embedding 已切换为 MiniMax embedding 接口配置，不再使用 OpenAI embedding 默认值：

```toml
[model]
ai_base_url = "https://api.minimax.io/v1"
api_key = "YOUR_MINIMAX_API_KEY"
model_name = "MiniMax-M2"
planning_model_name = "MiniMax-M2"
temperature = 1.0
reasoning_split = true

embedding_endpoint_url = "https://api.minimaxi.com/v1/embeddings"
embedding_api_key = "YOUR_MINIMAX_API_KEY"
embedding_group_id = "YOUR_MINIMAX_GROUP_ID"
embedding_model_name = "embo-01"
embedding_document_type = "db"
embedding_query_type = "query"
```

## 3. 启动基础服务

```bash
docker compose up --build
```

会启动：

- `chroma`: 向量数据库
- `mcp-server`: Tavily MCP 搜索服务
- `app`: DevMate 容器

## 4. 摄入本地文档

```bash
uv run devmate-ingest --config config.toml
```

## 5. 运行 Agent

```bash
uv run devmate --config config.toml --message "我想构建一个展示附近徒步路线的网站项目。"
```

## 6. MCP 说明

- MCP Server 使用 FastMCP
- 服务端运行在 HTTP transport 上，对应 MCP Streamable HTTP 的 `/mcp` 端点
- Agent 端通过 `MultiServerMCPClient` 连接该端点

LangChain MCP Adapters 文档说明，客户端配置中 `http` 和 `streamable_http` 都可用于连接 Streamable HTTP 服务。citeturn296248search6

## 7. 可观测性

项目通过环境变量接入 LangSmith：

- `LANGCHAIN_TRACING_V2`
- `LANGCHAIN_API_KEY`
- `LANGCHAIN_PROJECT`
- `LANGCHAIN_ENDPOINT`

成功运行后，可在 LangSmith 后台查看完整 Trace。

## 8. 手动检查项

- 不使用 `print()`，统一使用 `logging`
- 所有模型配置来自 `config.toml`
- 不使用 `requirements.txt`
- 代码按 PEP 8 风格组织

## 9. 自动化测试

```bash
docker compose run --rm app python -m pytest tests/test_hiking_e2e.py -q
```

## 10. 徒步路线网站专项能力

当前项目已为“我想构建一个展示附近徒步路线的网站项目”增加稳定专项流程：

- 先记录并调用 `search_web`
- 再记录并调用 `search_knowledge_base`
- 明确生成 `index.html`、`styles.css`、`app.js`、`pyproject.toml`、`README.md`
- 日志中会记录：搜了什么、查到了什么、最终生成了哪些文件
- 新增 `tests/test_hiking_e2e.py` 用于检查工具调用、输出目录和地图前端文件
