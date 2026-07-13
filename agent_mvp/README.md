# Agent MVP — 最小可用 Agent 原型

> 从零手写 Agent 核心机制，不依赖任何 Agent 框架（langchain/langgraph 等）。

## 快速开始

### 环境要求

- Python ≥ 3.10
- 依赖：`openai`、`pydantic`、`python-dotenv`、`pytest`、`rich`

### 安装 & 运行

```bash
cd agent_mvp

# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key

# 3. 启动交互式 CLI
python cli.py
```

### CLI 命令

| 输入 | 说明 |
|------|------|
| 普通文本 | 向 Agent 提问 |
| `:new [title]` | 创建新会话 |
| `:list` | 列出所有会话 |
| `:switch <id>` | 切换到指定会话 |
| `:exit` | 退出 |

### 测试

```bash
cd agent_mvp
python -m pytest tests/ -v        # 82 项单元测试
python end_to_end_test.py         # 端到端联调（需真实 API Key）
```

---

## 系统设计

### 架构总览

```
cli.py                        ← REPL 入口
  │
  └─ AgentRuntime             ← 主循环（调度中心）
       ├── ContextManager     ← 上下文构建 & 压缩
       ├── LLMProvider        ← LLM 调用抽象
       │    └─ DeepSeekProvider  ← DeepSeek（OpenAI 兼容 SDK）
       ├── ToolRegistry       ← 工具注册中心
       │    ├─ CalculatorTool ← 安全数学求值（ast 白名单）
       │    ├─ SearchTool     ← 模拟搜索引擎
       │    └─ ReadDocsTool   ← 本地文档读取（路径穿越防护）
       ├── SessionManager     ← 多会话管理
       │    └─ SessionStore   ← JSON 文件持久化
       └── Parser             ← LLM 纯文本解析（自定义标签格式）
            └─ Models         ← pydantic 数据模型
```

### 核心流程

```
用户输入 → session.append()
         → ContextManager.build_messages()   拼装 system + 历史
         → LLMProvider.complete()           调用 DeepSeek
         → Parser.parse()                   解析 <call>/<final>/<thinking>
         → 循环:
              FinalAnswer → 返回给用户
              ToolCall    → ToolRegistry.execute() → 结果写回 session
              Thought     → 仅进 trace 日志
         → 超限收尾
```

### 设计要点

| 设计决策 | 理由 |
|----------|------|
| **不用原生 function calling** | 自行实现 `<call>` 格式 + parser，证明解析能力 |
| **thinking 不进 context** | 省 token，避免干扰模型决策；仅进 trace 日志 |
| **calculator 用 ast.parse** | `eval()` 是安全漏洞；`ast.parse` + 白名单节点遍历安全可控 |
| **持久化选 JSON** | 人肉可读、零额外依赖、调试友好 |
| **压缩只做滑窗** | 笔试题场景下"复杂的压缩不用在这里实现" |
| **工具结果用 user 角色** | 走纯文本协议而非原生 function calling，避免 API 强制要求 tool_call_id |

---

## Memory 机制说明

本项目的 "Memory" 指 Agent 在对话中保持和恢复信息的能力，分三个层面：

### 1. 会话持久化 —— 跨进程记忆

**存储位置：** `sessions/<session_id>.json`

**触发时机：**
- 每轮对话结束时自动 `save_current()`
- 重启后 `:list` 读取 `sessions/` 目录下列出所有会话
- `:switch <id>` 从 JSON 加载到内存

**文件格式：**
```json
{
  "id": "a1b2c3d4",
  "title": "天气查询",
  "created_at": "2026-07-13T09:25:25",
  "messages": [
    {"role": "user", "content": "北京天气"},
    {"role": "assistant", "content": "<final>晴...</final>"}
  ],
  "turn_count": 3
}
```

**设计取舍：**
- 不做多用户认证、并发锁、TTL 过期清理
- JSON 而非数据库，面试场景下足够

### 2. 上下文窗口 —— 短期记忆

**放置位置：** `ContextManager.build_messages()` 的输出

**召回时机：** 每次 LLM 调用前从 session 的历史消息中构建

**实现方式：**

```
历史消息 [m1, m2, ..., m14, m15, m16, ...]
                              │
              超过 WINDOW_SIZE=15 条？
                              │
              是 → 滑窗压缩
                   │
                   ├ 摘要占位: "Earlier conversation..."
                   └ 最近 15 条
              否 → 原样传入
```

**设计取舍：**
- 不做事后语义摘要（LLM 压缩），只做截断
- `SUMMARY_PLACEHOLDER` 是静态文本，提示 LLM 前文已丢失
- 有效记忆约 7-8 轮（15 条消息 ÷ 每轮 ~2 条）

### 3. 最大轮次 —— 硬边界

**放置位置：** `ContextManager.MAX_TURNS = 10`

**召回时机：** `turn_count >= max_turns` 时，注入强制收尾提示并禁止工具调用

**行为变化：**
- System prompt 追加 "You MUST provide your final answer now"
- 不再允许工具调用
- 仍携带最近 6 条消息供参考收尾

### 三层面关系图

```
┌─────────────────────────────────────────────────────┐
│                   一次用户请求                       │
│                                                     │
│  turn_count < MAX_TURNS(10)?                        │
│    ├── 是 → ContextManager 从 session.messages      │
│    │       构建消息（滑窗压缩过载） → 调 LLM → 解析   │
│    │       → FinalAnswer? → 保存到 JSON             │
│    │       → ToolCall? → 执行 → 结果写回 session     │
│    │          → 继续下一轮                           │
│    └── 否 → 强制收尾提示 → 要求最终答案               │
│                                                     │
│  重启后 → SessionStore.load() → 恢复 messages        │
│          → 继续对话                                  │
└─────────────────────────────────────────────────────┘
```

---

## 项目结构

```
agent_mvp/
├── requirements.txt         # 依赖
├── .env.example             # 环境变量模板
├── cli.py                   # REPL 入口
├── end_to_end_test.py       # 端到端测试
├── agent/
│   ├── models.py            # pydantic 数据模型
│   ├── parser.py            # LLM 输出解析（<thinking>/<call>/<final>）
│   ├── runtime.py           # ★ Agent 主循环
│   ├── context.py           # 上下文构建 & 滑窗压缩
│   ├── logging_setup.py     # Trace 日志（含脱敏）
│   ├── llm/
│   │   ├── base.py          # LLMProvider 抽象接口
│   │   ├── deepseek_provider.py  # DeepSeek（OpenAI 兼容）
│   │   └── factory.py       # 创建 Provider 实例
│   ├── tools/
│   │   ├── base.py          # Tool 抽象基类
│   │   ├── registry.py      # ToolRegistry 注册中心
│   │   ├── calculator.py    # 安全数学求值（ast 白名单）
│   │   ├── search.py        # 模拟搜索（3 条天气数据）
│   │   └── read_docs.py     # 本地文档读取（路径穿越防护）
│   └── session/
│       ├── session.py       # Session 数据类
│       ├── manager.py       # 多会话管理
│       └── store.py         # JSON 持久化
├── tests/
│   ├── conftest.py          # FakeProvider（测试用 LLM）
│   ├── test_parser.py       # 15 项
│   ├── test_tools.py        # 32 项
│   ├── test_session.py      # 16 项
│   ├── test_context.py      # 11 项
│   └── test_runtime_loop.py # 8 项
├── docs/
│   └── sample.txt           # read_docs 测试用
├── sessions/                # 自动生成（对话持久化）
└── logs/                    # 自动生成（Trace 日志）
```

---

## 红线（不可越界）

- ❌ 禁止 import 任何 Agent 框架（langchain、langgraph、crewai 等）
- ❌ 禁止使用厂商原生 function calling
- ❌ 禁止使用 `eval()`（用 `ast.parse` 代替）
- ✅ 允许：`openai`（作为 HTTP 客户端）、`pydantic`、`python-dotenv`、`pytest`、`rich`
