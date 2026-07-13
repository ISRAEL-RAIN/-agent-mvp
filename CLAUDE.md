# Claude Code VibeCoding 施工指令

> 项目：从零实现最小可用 Agent MVP（小厂笔试题）
> 目标：按此文档，逐步骤用 Python 写出完整可运行的项目代码

---

## 硬性约束（红线）

1. **禁止 import 任何 Agent 框架**：langgraph、langchain、openhands、openclaw、autogen、crewai —— 全都不能用。
2. **允许的依赖**（仅这些）：`openai>=1.40`（调 DeepSeek）、`pydantic>=2.7`（Schema校验）、`python-dotenv>=1.0`、`pytest>=8.0`、`rich>=13.0`（可选CLI美化）。
3. **不用 anthropic SDK**：LLM 后端用 DeepSeek，走 OpenAI 兼容 API。
4. **不用厂商原生 function calling**：LLM 返回纯文本，parser 自行解析 `<thinking>/<call>/<final>` 格式。

---

## 目录结构（全部建在 workspace 根目录）

```
agent_mvp/
├── requirements.txt
├── .env.example
├── cli.py
├── agent/
│   ├── __init__.py
│   ├── runtime.py          # ★ 核心：AgentRuntime 主循环
│   ├── models.py           # pydantic：Message / ToolCall / ParsedResponse
│   ├── parser.py           # ★ LLM 输出解析（thinking/工具/答案）
│   ├── context.py          # ContextManager
│   ├── logging_setup.py    # trace 日志
│   ├── llm/
│   │   ├── base.py         # LLMProvider 抽象接口
│   │   ├── deepseek_provider.py  # DeepSeek (OpenAI 兼容)
│   │   └── factory.py      # create_provider()
│   ├── tools/
│   │   ├── base.py         # Tool 基类
│   │   ├── registry.py     # ToolRegistry
│   │   ├── calculator.py   # ast 安全求值
│   │   ├── search.py       # mock 搜索
│   │   └── read_docs.py    # 读本地文件
│   └── session/
│       ├── session.py      # Session 数据类
│       ├── manager.py      # SessionManager
│       └── store.py        # JSON 文件读写
├── docs/
│   └── sample.txt
└── tests/
    ├── conftest.py
    ├── test_parser.py
    ├── test_tools.py
    ├── test_runtime_loop.py
    ├── test_session.py
    └── test_context.py
```

---

## 执行顺序（严格按此，不要跳）

### Step 1: 脚手架
- 建 `agent_mvp/` 目录及所有子目录
- 写 `requirements.txt`（openai / pydantic / python-dotenv / pytest / rich）
- 写 `.env.example`：
  ```
  DEEPSEEK_API_KEY=sk-xxx
  DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
  MODEL=deepseek-chat
  ```
- 写 `docs/sample.txt`（随便写几行文本，供 read_docs 测试用）

### Step 2: models.py + parser.py
- `models.py`：用 pydantic 定义 `Message`（role/content）、`ParsedResponse`（Union[Thought/ToolCall/FinalAnswer]）、`ToolCall` 数据类
- `parser.py`：
  - 用正则解析 LLM 返回的 `<thinking>...</thinking>`、`<call><name>X</name><args>JSON</args></call>`、`<final>...</final>`
  - 返回 ParsedResponse 联合类型
  - 解析失败抛 `MalformedOutputError`
- 写完立即写 `test_parser.py` 并跑到通过（覆盖：最终答案、单工具调用、多工具调用、含 thinking、畸形输出抛异常）

### Step 3: 工具层
- `base.py`：`Tool` 抽象类（name/description/parameters/execute）
- `registry.py`：`ToolRegistry`（register/get/list_schemas）
- `calculator.py`：用 `ast.parse` 白名单节点求值（只允许 Constant/BinOp/UnaryOp），参数 `{"expression": str}`
- `search.py`：mock 假数据库 dict，按 query 关键词匹配返回，参数 `{"query": str, "top_k": int}`
- `read_docs.py`：读 `docs/` 下文件，`resolve()` + `startswith()` 防路径穿越，参数 `{"path": str}`
- 写完立即写 `test_tools.py` 并跑到通过（calculator 正确算+拒绝危险表达式；search mock 返回；read_docs 正常读+拦截穿越）

### Step 4: LLM 层
- `base.py`：`LLMProvider` 抽象接口 `complete(system: str, messages: list, tools_schema: list) -> str`
- `deepseek_provider.py`：用 `openai.OpenAI(base_url=..., api_key=...)` 调 DeepSeek，返回纯文本
- `factory.py`：`create_provider()` 读 env 创建实例
- 写 `conftest.py` 中的 `FakeProvider`（接受脚本化返回文本列表，顺序吐出）

### Step 5: Session 层
- `session.py`：`Session` 数据类（id: uuid / title / created_at / messages: list[Message] / turn_count）
- `store.py`：`save_session(session)` 写入 `sessions/<id>.json`，`load_session(id)` 读回
- `manager.py`：`SessionManager`（create/switch/save/list，内存字典 + JSON 持久化）
- 写 `test_session.py` 并跑到通过（两 session 消息隔离；save→load 历史连续）

### Step 6: Context 层
- `context.py`：`ContextManager` 实现以下逻辑：
  - `build_messages(session)`：拼装 system（角色+工具规则+工具Schema）+ 历史消息
  - 思考过程不进 context（只进 trace）
  - 最大轮次限制（MAX_TURNS=10，触顶注入强制收尾提示）
  - 滑窗压缩（消息超阈值时保留最近K条，前缀替换为一条摘要占位）
- 写 `test_context.py` 并跑到通过

### Step 7: Runtime（主循环）
- `runtime.py`：`AgentRuntime` 实现四步 loop：
  1. 接收用户输入 → session.append
  2. context.build_messages
  3. loop（受 max_turns 限制）：
     a. provider.complete → 原始文本
     b. parser.parse → ParsedResponse
     c. FinalAnswer → break 并返回
     d. ToolCall → registry.execute → 结果写回 session（作为 tool 消息）→ continue
  4. 返回最终答案
- 加上：工具异常 try/except → 错误信息作为 tool 结果；LLM 调用失败退避重试2次；parser 解析失败重试（最多3次）
- `logging_setup.py`：logging 同时输出控制台 + `logs/trace_<session_id>.log`，记录每轮输入/输出/工具/轮次/异常

### Step 8: CLI
- `cli.py`：REPL 入口
  - `:new [title]` 创建新 session
  - `:list` 列出所有 session
  - `:switch <id>` 切换到指定 session（内存没有就从 JSON 加载）
  - `:exit` 退出
  - 普通文本 → 调 runtime.run()
  - 显示当前 session id 和 title 前缀

### Step 9: 集成测试
- `test_runtime_loop.py`：用 FakeProvider 脚本化测试四条路径：
  1. 直接回答（LLM 返回 `<final>...</final>`）
  2. 单工具后回答（calculator 一次）
  3. 多步链式调用（search → calculator → 回答）
  4. max_turns 触顶强制收尾

### Step 10: 端到端联调
- 配真实 DeepSeek API Key
- 跑完整对话：算数、追问、多窗口切换、重启后恢复
- 验证 trace 日志完整

---

## 各模块的"够了线"（不要过度实现）

### Session 管理
- ✅ 多窗口消息隔离（不同 session_id 的 messages 独立）
- ✅ JSON 持久化，重启后能 `:list` 列出、`:switch` 恢复
- ✅ CLI 切换命令
- ❌ 不要做：多用户认证、权限、并发锁、TTL 过期清理

### Context 管理
- ✅ system prompt + 工具 Schema + 历史消息正确拼装
- ✅ 纯对话追问：用户问"2+3"→答5→追问"乘以10"→Agent 理解是5×10
- ✅ 带工具追问：调完 calculator 得345→追问"加100"→再调 calculator 算445
- ✅ max_turns=10 触顶收尾
- ✅ 滑窗压缩（保留最近K条，前缀摘要占位）
- ❌ 不要做：LLM 语义摘要压缩、精确 tokenizer、RAG 检索

### 依赖红线
- ✅ openai SDK（传输层，不是框架）
- ✅ pydantic / pytest / python-dotenv / rich
- ❌ langchain、langgraph 及其任何子模块

---

## 设计要点（写到代码注释里，给面试官看的）

1. **为什么不用原生 function calling**：题目要求"自行实现解析逻辑"，用自定义 `<call>` 格式 + parser 证明解析能力
2. **为什么 thinking 不进 context**：省 token，避免干扰模型决策；只进 trace 日志
3. **为什么 calculator 用 ast**：`eval()` 是安全漏洞；`ast.parse` + 白名单节点遍历安全可控
4. **为什么持久化选 JSON**：笔试题场景下人肉可读、零额外依赖、调试友好
5. **为什么压缩只做滑窗**：题目原话"复杂的压缩不用在这里实现"
