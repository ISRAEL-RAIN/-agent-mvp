# Work Buddy:

##
我现在打算用Claude Code VibeCoding出一个Agent 的MVP，请你为我拆解出每个要求对应的技术栈，然后设计出一个执行方案,要有详细的设计思路然后输出一个方案.md，以下是题目要求：
题目：从零实现一个最小可用 Agent
要求1：从零完成
  不能依赖现有agent框架（langgraph/openhands/openclaw）完成主流程，
  允许使用任何 AI 工具辅助开发，但核心 Agent Runtime 需要自行实现。

要求2：实现基本循环
Loop大致步骤
  Step one 接收用户输入
  Step two 判断是直接回复，还是调用工具
  Step three 调用工具
  Step four 根据工具结果判断是继续loop，还是返回结果给用户
工具相关
    至少实现三个工具
      calculator
      search（可 mock）
      read_docs 
  
  需实现工具注册机制（每个工具包含名称、描述、参数 Schema），LLM 基于 Schema 自主决策调用。需实现 LLM 输出的解析逻辑，提取思考过程、工具调用或最终答案。
session管理
  用户 A 开了窗口 1：让 Agent 查天气记待办
  用户 A 开了窗口 2：让 Agent 写周报记待办
  这两个窗口应该是独立的session，用户A可以随时接着窗口1/2和继续聊，彼此不会影响。
context的有效管理
  最大轮次限制
  用户持续的对话，要能记住之前的状态。
  能支持追问
    纯对话追问
    带着工具的追问
  要如何实现？哪些信息要塞入context更合适？
    用户输入、工具执行结果、Agent 思考过程等，自行判断。
  context过长要有基础的压缩，复杂的压缩不用在这里实现。
额外要求
  基本异常处理
  工具调用trace或执行日志

要求3: 测试用例构建
  构建测试用例，来测试以上功能

##
anthropic + openai SDK为什么是这两个sdk？

##
“ 不能依赖现有agent框架（langgraph/openhands/openclaw）完成主流程，
  允许使用任何 AI 工具辅助开发，但核心 Agent Runtime 需要自行实现。”对于这句话，我可不可以这样理解：AgentRuntime要自行实现，不依赖现有框架。但AgentRuntime所控制的底层策略层可以调包，例如langchain的Session/Context/异常处理等组件。langgaph不能用，langchain的这些底层组件应该可以用吧？

##
在我的这个“本科实习生应聘，完成笔试”的场景下，我的Session 管理和Context 管理需要做到什么程度？

##
read_docs这个工具是什么功能？

##
以上方案结合后续讨论结果给我整理形成CLAUDE.md

##
你输出的这份claude.md实现顺序有讲究吗？为什么把runtime放在最后写？

##
调用search工具的触发条件是什么,我做这个mock，要怎么触发search呢?

##
step3是谁判断是否为final answer的？判断逻辑是什么？

##
我这样vibe coding出来的agent有时会不够优雅，比如全局副作用分散、比如配置文件不够灵活、没有抽象类进行代码和环境的分离等等。你可以联网搜索结合自身理解，给我总结出所有vibe coding开发出来的agent可能出现的不优雅的点

# Claude code

##
这是一份agent开发蓝图，请严格按照vibe coding工程的原则，搭建此agent_MVP项目。遇到技术栈限制、需求不清等情况及时停止寻求人工介入、禁止擅自决定参数。完成每一个step和项目文件后主动暂停寻求人工审核。底层实现细节不要过度设计。

##
按照这个代码不优雅表进行自检，将问题分为高危、中等、低区分列出，针对我的实习生笔试MVP搭建场景，你认为哪些必须调整修改？

##
对于我这个项目，有哪些逻辑和功能模块是现有agent框架可以调包实现，而我使用了python手动实现的？

##
ContextManager和滑窗压缩是怎么实现的？

##
SessionManager和json持久化是怎么实现的？

##
为什么25 * 4不调用calculator？

##
用户的输入如果是：“请告诉我1+1、2*3和5的4次方分别是？”这样的问题，我的agent能应付的过来吗？

##
所以为什么第一轮LLM只调用一次工具，而不是批量调用工具？

##
如果问search里没有的内容会作何反应？

# Kimi

##
tool call为什么在调用LLM之后

##
所以对于weather agent，LLM的意义在于理解用户说了什么、而不在于表达是吗？

##
Formatter 不是LLM他怎么预判用户的问题并预设好答案模板你？
如果用户问的是，我明天需不需要带伞。Formatter是不是就给不出合适的回答了

##
（概念提问）
