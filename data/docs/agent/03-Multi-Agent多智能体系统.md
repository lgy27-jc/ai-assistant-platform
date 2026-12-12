# Multi-Agent多智能体系统

## 1 面试题串讲（请你说一下 Agent 的架构）

面试中经常问到的 Agent 架构（智能体架构），其实是 AI 应用开发中非常重要的一个概念。

如果面试官问你：

 什么是 Agent 架构？

 Agent 和传统 AI 应用有什么区别？

 Agent 的核心组成部分有哪些？

 Agent 是如何调用工具的？

 如何设计一个 Agent 系统？

这些问题本质上都在考察你是否真正理解：如何让大语言模型从一个只会回答问题的工具，变成一个能够自主规划、调用工具、 执行任务并根据结果调整行动的智能系统。

们从架构设计的角度来理解。

1.1 什么是 Agent 架构？

先看两种不同的 AI 应用。

## 1.1.1 传统的 LLM 应用

例如，我们开发一个智能客服：

用户提问： 帮我查询一下订单 10086 的物流状态。

系统处理过程：

用户输入构造 Prompt 调用 LLM 返回回答这种模式本质上是：

输入 → 模型推理 → 输出模型主要负责理解问题和生成回答，整个流程基本由开发人员提前确定。

## 1.1.2 Agent 应用

还是刚才的问题：

帮我查询订单 10086 的物流状态，如果已经签收，告诉我签收时间；如果还没签收，帮我联系物流客服。

Agent 的处理过程可能是：

用户输入 Agent 接收任务 LLM 理解任务制定计划判断下一步调用订单工具获取订单信息 LLM 分析结果已签收 未签收 v v 返回结果 调用物流客服工具

- v

- 获取处理结果返回用户这里有一个非常重要的区别：

传统 LLM 应用的执行流程通常由开发人员预先定义，而 Agent 可以根据任务目标和执行结果，动态决定下一步做什么。

这就是 Agent 的核心思想。

Agent = LLM + 工具调用 + 任务规划 + 状态管理 + 执行反馈。

当然，这是便于理解的概括，并不是所有 Agent 都必须具备完全相同的组件。

1.2 Agent 架构有哪些核心组成部分？

从系统架构设计的角度，通常可以将 Agent 拆分为以下几个核心模块。

## 1.2.1 LLM（大语言模型）

这是 Agent 的核心决策引擎。

主要负责：

 理解用户意图。

 分析任务目标。

 制定执行计划。

 选择合适的工具。

 根据执行结果决定下一步行动。

 生成最终回答。

例如：

用户说：

帮我分析一下贵州茅台最近的股价走势。

LLM 可能判断：

1. 需要获取股票行情。

2. 需要获取历史价格数据。

3. 需要分析价格变化。

4. 根据数据生成分析报告。

注意：LLM 本身并不一定能够获取实时股票行情，它需要借助外部工具。

## 1.2.2 Tools（工具）

工具是 Agent 与外部世界交互的接口。

例如：

工具 功能搜索工具 获取互联网信息数据库工具 查询业务数据 Python 工具 执行代码、计算数据天气工具 查询天气 HTTP 工具 调用外部 API 文件工具 读取和处理文件工具的核心作用是扩展 LLM 的能力边界。

例如：

LLM 可以判断需要查询天气，但真正获取天气数据，需要调用天气 API。

Agent 的工具调用一般遵循这样的过程：

用户提出需求 LLM 判断需要查询天气生成工具调用请求 Tool Executor 执行工具调用天气 API 返回天气数据 LLM 根据结果生成回答这里有个面试知识点：

Function Calling 不等于 Agent。

Function Calling 是大模型调用外部工具的一种能力，而 Agent 是围绕目标进行规划、工具调用、结果反馈和持续执行的系统。

## 1.2.3 Planning（任务规划）

Planning 是 Agent 的重要能力之一。

复杂任务通常不能一步完成，需要拆解为多个子任务。

例如：

用户提出：帮我制定一个北京三日游计划，预算不超过 3000 元。

Agent 可以将任务拆解为：

主任务：制定北京三日游计划子任务 1：查询北京热门景点子任务 2：查询景点之间的交通路线子任务 3：查询酒店价格子任务 4：估算餐饮费用子任务 5：制定三日行程子任务 6：检查总预算 Planning 主要解决的是：

 任务如何拆解？

 子任务执行顺序是什么？

 哪些任务可以并行执行？

 某个任务失败后如何调整计划？

常见的规划方式包括：

 Plan-and-Execute：先制定计划，再逐步执行。

 ReAct：推理与行动交替进行。

 Reflection：执行后反思，根据结果改进。

## 1.2.4 Memory（记忆）

Memory 主要用于保存 Agent 执行过程中需要使用的信息。

通常可以分成两类：

短期记忆（Short-term Memory） 保存当前任务的上下文。

例如：

用户先说：我准备去北京旅游。

接着说：帮我安排三天的行程。

Agent 需要记住前面的对话，理解第二句话中的旅游目的地是北京。

长期记忆（Long-term Memory） 保存跨会话需要使用的信息。

例如：

 用户喜欢历史文化景点。

 用户不喜欢早起。

 用户的旅游预算通常在 3000 元左右。

长期记忆可以通过数据库、向量数据库等技术实现。

## 1.2.5 State（状态管理）

这个模块在实际 Agent 工程开发中非常重要。

它负责维护 Agent 当前的执行状态。

例如：

state = "user_input": "帮我制定北京三日游计划", "plan": [ "查询景点", "查询酒店", "规划路线" ], "current_step": 1, "tool_results": [], "status": "running" 为什么需要状态管理？

因为 Agent 执行的任务可能比较复杂：

 执行到哪一步了？

 哪些工具已经调用？

 哪些任务执行失败？

 是否需要重试？

 是否需要等待用户确认？

这些都需要状态管理机制。

## 1.3 Agent 的核心运行机制：ReAct

如果面试官问你 Agent 是如何工作的，我建议你重点掌握 ReAct 模式。

ReAct 是 Reasoning + Acting 的缩写，即推理与行动。

它的核心思想是： 让大模型在推理和行动之间不断循环，直到任务完成。

例如 用户：

帮我查询北京今天的天气，并推荐适合的穿衣方案。

执行过程：

第一步：Thought（推理） 我需要先查询北京今天的天气。

第二步：Action（行动） 调用天气查询工具。

第三步：Observation（观察） 获取天气数据：

温度 5℃，有风，阴天。

第四步：Thought（再次推理） 天气比较冷，而且有风， 需要推荐保暖衣物。

第五步：Final Answer（最终回答） 今天北京气温较低，建议穿羽绒服， 并适当做好防风措施。

可以发现，Agent 并不是简单地调用一次 LLM 就结束，而是通过：

推理 → 行动 → 观察 → 再推理不断循环。

这也是很多 Agent 框架的核心设计思想。

1.4 从系统架构角度，Agent 系统应该怎么设计？

如果你在面试中被问到：

假设让你设计一个 Agent 系统，你会如何设计？

可以从下面这个架构来回答。

用户交互层 Agent API Agent Runtime v v v LLM 模块 Memory 模块 State 模块 Planner Tool Executor v v v 搜索工具 数据库工具 Python 工具结果反馈 Agent Runtime 最终输出实际工程中，还需要考虑：

1. 权限控制：Agent 能否访问某个工具，需要进行权限校验。

2. 安全控制：防止 Prompt Injection、恶意工具调用等安全问题。

3. 超时与重试：工具调用失败后如何处理。

4. 执行限制：限制最大执行轮数，避免无限循环。

5. 可观测性：记录每次 LLM 调用、工具调用和执行轨迹。

6. 人工介入（Human-in-the-loop）：涉及付款、删除数据等高风险操作时，需要人工确认。

这些内容更能体现你对 Agent 工程化落地的理解。

1.5 Agent、Workflow、Multi-Agent 有什么区别？

这是面试中非常容易混淆的三个概念。

对比维度 Workflow Agent Multi-Agent 执行流程 预先定义 动态决策 多个 Agent 协作任务规划 开发人员设计 LLM 参与规划 多个 Agent 分工工具调用 可以支持 通常支持 通常支持灵活性 相对固定 较高 较高复杂程度 较低 中等 较高举个例子：

Workflow：

用户提问 → 查询数据库 → 调用 LLM → 返回结果。

每一步都是开发人员预先设计好的。

Agent：

用户提问 → LLM 判断任务 → 自主选择工具 → 根据执行结果调整下一步。

Multi-Agent：

例如开发一个旅游规划系统：

 旅游规划 Agent：负责总体行程。

 酒店 Agent：负责酒店推荐。

 交通 Agent：负责交通规划。

 预算 Agent：负责预算计算。

多个 Agent 分工协作，最终完成旅游规划任务。

需要注意，Multi-Agent 不一定比单 Agent 更好。它会增加通信、状态协调、错误处理和系统调试的复杂度。

1.6 面试时如何回答：什么是 Agent 架构？

如果面试官直接问：

请你介绍一下 Agent 架构。

Agent 架构是一种以大语言模型为核心的智能应用架构，它通过结合任务规划、工具调用、记忆管理和状态管理等能力，使大模型不仅能够理解和回答用户问题，还能够自主规划任务、调用外部工具，并根据执行结果动态调整后续行动。

从架构组成上来看，主要包括以下几个部分：

第一，LLM 模块，作为 Agent 的核心决策引擎，负责理解用户意图、任务规划和决策。

第二，Planning 模块，负责将复杂任务拆解为多个子任务，并确定执行顺序。

第三，Tool 模块，负责封装外部能力，例如数据库查询、HTTP API、搜索引擎以及代码执行等。

第四，Memory 模块，负责管理短期记忆和长期记忆，为 Agent 提供上下文信息。

第五，State 模块，负责维护任务执行状态，包括当前执行步骤、工具调用结果以及异常信息等。

在运行机制上，常见的实现方式是 ReAct，即推理与行动交替执行。Agent 首先通过 LLM 分析任务，然后选择合适的工具执行， 将工具返回的结果重新交给 LLM 分析，再决定下一步行动，直到任务完成。

在实际工程落地时，还需要考虑工具权限控制、异常重试、执行轮数限制、日志追踪以及人工审核等问题。

与传统的 LLM 应用相比，Agent 最大的区别在于它具备一定的自主规划和持续执行能力，能够根据任务目标和执行反馈动态决定下一步操作。

## 1.7 注意一个误区

其实，Agent 架构面试最容易出现的误区是：

把 Agent 理解成 LLM + Tools。

这并不完整。

真正需要理解的是：

 LLM 负责思考和决策。

 Planning 负责任务拆解。

 Tools 负责执行具体操作。

 Memory 负责提供上下文。

 State 负责维护执行过程。

 Agent Runtime 负责组织整个执行循环。

这几个模块组合起来，才构成一个完整的 Agent 系统。

另外，结合你正在学习的 Python Agent 开发，我建议接下来重点学习三个方向：

1. ReAct Agent：理解 Agent 的基本运行原理。

2. LangGraph：理解如何通过图结构实现 Agent 工作流、状态管理、循环和人工介入。

3. Multi-Agent：理解多个 Agent 如何分工、通信与协作。

其中，我认为 LangGraph 是最值得深入研究的一个方向。因为它能把刚才讲到的 Planning、State、Tool、Memory 等概念落到实际代码和工程架构中，而不仅仅停留在理论层面。

## 2 Multi-Agent 多智能体系

## 2.1 Multi-Agent 是什么

之前的项目中 出现了多个智能体 ， 但是这些智能体之间没有交互的关系，各自完成各自任务，严格来说这种架构不算多智能体。我们这里说的多智能体是 指的是多个智能体协作完成一个任务。

Multi-Agent 不是简单调用多个大模型，而是通过软件工程方法，把多个具有不同职责的 Agent 组织成一个协作系统。

## 3 为什么需要 Multi-Agent

单 Agent 在复杂任务中容易出现：

## 3.1 Prompt 过长

一个 Agent 同时负责：需求分析、数据检索、内容生成、代码编写、质量审核，导致角色冲突。

## 3.2 工具过多

一个 Agent 同时拥有：搜索工具、数据库工具、文件工具、代码工具、业务接口，容易选择错误。

## 3.3 上下文污染

所有信息混在一起：用户聊天、检索资料、代码日志、审核意见导致 Token 增加，重点信息丢失。

## 3.4 缺少独立审核

生成者检查自己的内容，容易遗漏错误。

## 4 什么时候需要 Multi-Agent

不要为了多 Agent 而多 Agent。

选择顺序：

普通函数可以解决？

固定 Workflow 可以解决？---> 定义好多个函数，编排成工作流的形式单 Agent + Tools 可以解决？

Multi-Agent 适合 Multi-Agent：多专业领域任务、需要上下文隔离、多任务并行、需要独立审核、不同团队维护不同能力

## 5 核心概念 （重点）

## 5.1 Supervisor

Supervisor 是多智能体系统中的协调者，负责拆解任务 把拆解出来的任务分发给 其他智能体。

还可能需要一个能力： 其他智能体 完成任务之后要 进行多个智能体的结果汇总---->汇总之后调用 LLM 生成内容给用户（这个工作可能也会有单独只能去进行汇总）。

负责：理解目标、分配任务、调用专业 Agent、汇总结果、控制流程结构：

用户 Supervisor

- Research Agent 调研

- Coding Agent 编码

- Reviewer Agent 审查结果

## 5.2 Worker Agent

负责具体专业任务。

例如：

Agent 职责 Research 资料检索 Writer 内容生成 Coding 代码实现 Reviewer 质量检查

## 5.3 State

Multi-Agent 系统需要共享状态，本质就是数据共享，在 langgraph 中出现过数据共享，在软件工程中叫做黑板共享模式例如：

class TeamState:

user_request: str plan: list result: str review_status: str 状态用于：保存任务进度、支持恢复、控制流程

## 6 常见架构（了解）

课堂重点掌握三个：

## 6.1 Router

根据任务类型选择 Agent。

用户 Router

- Knowledge Agent

- Data Agent

- Operation Agent 适合：简单分类任务。

## 6.2 Supervisor

中央 Agent 调度多个专业 Agent。

用户 Supervisor Research Writer Reviewer 适合：复杂任务协作。

## 6.3 LangGraph Workflow

使用状态图管理：顺序、分支、循环、审批例如：

Planner Research Writer Reviewer

- PASS --> END

- REVISE --> Writer 企业项目通常采用：

Workflow 控制流程 Agent 处理复杂任务

## 7 案例一：LangChain 1.x Supervisor Multi-Agent

User Supervisor Agent v v v Research Writer Reviewer Agent Agent Agent 目录：

supervisor_demo/ ├── .env ├── model.py ├── agents.py ├── supervisor.py └── main.py

## 7.1 安装

pip install -U \ langchain \ langchain-openai \ langgraph \ python-dotenv pip install -U langchain pip install -U langchain-openai pip install python-dotenv LangChain v1 中推荐使用：

from langchain.agents import create_agent 创建 Agent。

## 7.2 Model.py

import os from dotenv import load_dotenv from langchain_openai import ChatOpenAI load_dotenv() model = ChatOpenAI( model="qwen-turbo", api_key=os.getenv("QWEN_API_KEY"), base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", temperature=0,

## 7.3 agents.py

from model import model def research(task: str):

prompt = f""" 你是 Research Agent。

任务：

task 请输出：

1.核心知识 2.技术流程 3.关键资料不要设计课程。

result = model.invoke(prompt) return result.content def writer(task: str):

prompt = f""" 你是 Writer Agent。

根据需求：

task 生成课程内容。

要求：Markdown 格式包含：

- 课程大纲

- 代码案例

- 课堂练习 result = model.invoke(prompt) return result.content def reviewer(task: str):

prompt = f""" 你是 Reviewer Agent。

检查下面课程：

task 检查：

1.技术正确性 2.结构完整性 3.是否包含代码 4.是否适合教学输出：

PASS 或者 REVISE + 修改建议 result = model.invoke(prompt) return result.content

## 7.4 supervisor.py

from langchain.agents import create_agent from langchain.tools import tool from model import model from agents import research, writer, reviewer def research_tool(task: str):

调用 Research Agent return research(task) def writer_tool(task: str):

调用 Writer Agent return writer(task) def reviewer_tool(task: str):

调用 Reviewer Agent return reviewer(task) supervisor = create_agent( model=model, tools=[research_tool, writer_tool, reviewer_tool], system_prompt=""" 你是 Supervisor Agent。

负责管理课程研发团队。

团队成员：

Research Agent:

负责技术研究。

Writer Agent:

负责课程编写。

Reviewer Agent:

负责质量审核。

工作流程：

1.先调用 Research Agent 2.根据研究结果调用 Writer Agent 3.调用 Reviewer Agent 审核 4.如果 Reviewer 返回 REVISE，重新调用 Writer。

最多调用工具 6 次。

最终输出完整课程。

## 7.5 main.py

from supervisor import supervisor if __name__ == "__main__":

result = supervisor.invoke( "messages": [ "role": "user", "content": """ 设计一个 4 小时 RAG 入门课程。

要求：

1.课程大纲 2.Python 代码案例 3.课堂练习 print("=" * 60) print(result["messages"][-1].content) 上面代码存执行流程：

用户请求 Supervisor Agent

- > Research Agent

- > Qwen API

- > Writer Agent

- > Qwen API

- > Reviewer Agent

- > Qwen API 串行执行多个 Agent 调用，且每个 Agent 内部可能多次调用 LLM 主要性能问题：

 串行执行：Research → Writer → Reviewer 依次执行  工具调用开销：Supervisor 通过工具调用子 Agent，增加了额外层级  重复的模型初始化：每个 Agent 都创建独立的模型实例一次课程生成至少：

Supervisor 1 次 Research 1 次 Writer 1 次 Reviewer 1 次如果 Supervisor 认为需要修改：

Supervisor Writer Reviewer Writer Reviewer 可能达到 6 次甚至更多 LLM 请求。

Qwen-plus 本身响应时间通常几秒，所以整体可能：

4~8 次 × 3~10 秒 ≈ 30 秒~1 分钟 这是正常现象。

上面是 以三个函数替代了 三个 Agent 以最小 MVP 方式实现功能理解 Multi-Agent 架构模式

## 8 案例二：LangGraph 审核循环版（自己学）

## 8.1 Model.py

import os from dotenv import load_dotenv from langchain_openai import ChatOpenAI load_dotenv() model = ChatOpenAI( model="qwen-turbo", api_key=os.getenv("QWEN_API_KEY"), base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", temperature=0,

## 8.2 Agent.py

from model import model # Research Agent def research_agent(topic: str):

prompt = f""" 你是 Research Agent。

任务：

研究下面主题：

topic 输出：

1.核心概念 2.技术流程 3.关键知识点不要写课程。

result = model.invoke(prompt) return result.content # Writer Agent def writer_agent(research: str, topic: str):

prompt = f""" 你是课程设计专家。

根据研究资料：

research 设计课程：

主题：

topic 要求：

1.课程大纲 2.代码案例 3.课堂练习输出 Markdown 格式。

result = model.invoke(prompt) return result.content # Reviewer Agent def reviewer_agent(course: str):

prompt = f""" 你是课程审核专家。

检查课程：

course 检查：

1.知识是否正确 2.结构是否完整 3.是否包含代码 4.是否包含练习如果通过：

输出：

PASS 否则：

输出：

REVISE result = model.invoke(prompt) return result.content

## 8.3 Graph.py

from typing import TypedDict from langgraph.graph import StateGraph, END from agents import research_agent, writer_agent, reviewer_agent # State class CourseState(TypedDict):

topic: str research: str course: str review: str count: int # Research Node def research_node(state: CourseState):

result = research_agent(state["topic"]) return "research": result # Writer Node def writer_node(state: CourseState):

result = writer_agent(state["research"], state["topic"]) return "course": result, "count": state.get("count", 0) + 1 # Reviewer Node def reviewer_node(state: CourseState):

result = reviewer_agent(state["course"]) return "review": result # 条件判断 def check_review(state: CourseState):

review = state["review"] if "PASS" in review:

return "end" if state["count"] >= 2:

return "end" return "rewrite" # 创建 Graph builder = StateGraph(CourseState) builder.add_node("research", research_node) builder.add_node("writer", writer_node) builder.add_node("reviewer", reviewer_node) builder.set_entry_point("research") builder.add_edge("research", "writer") builder.add_edge("writer", "reviewer")

builder.add_conditional_edges( "reviewer", check_review, "rewrite": "writer", "end": END graph = builder.compile()

## 8.4 Main.py

from graph import graph if __name__ == "__main__":

result = graph.invoke( "topic": "设计一个 4 小时 RAG 入门课程", "count": 0, "research": "", "course": "", "review": "", print("=" * 60) print("课程结果") print("=" * 60) print(result["course"]) print(" 审核:") print(result["review"])

## 9 多 Agent 之间如何通信？（面试题）

多 Agent 之间的通信，本质上就是多个智能体之间如何交换信息、共享状态、协调任务。在 Agent 系统设计中，这是一个非常核心的问题。

常见方式主要有以下几类：

## 9.1 直接通信（Agent-to-Agent）

在一个 Agent 中直接调用另一个 Agent，把消息传过去。

类似：

用户任务 Agent

- "帮我分析股票" 分析 Agent

- 返回分析结果任务 Agent 用户例如：analysis_agent.receive( "task": "分析贵州茅台", "context": "长期投资") 特点：

✅ 简单 ✅ 延迟低 ❌ Agent 数量多时容易形成复杂网络适合：小型 Multi-Agent 系统 固定流程任务上一个 Agent 的结果 作为下一个 Agent 的输入数据

## 9.2 消息队列通信（Message Queue）

这是工业系统最常用的方法，Agent 不直接找另一个 Agent，而是把消息放入消息中心。

架构：

Message Broker 消息管理 就是消息队列 Agent A Agent B Agent C 例如：

Agent A:

发送：

"type":"research_task", "company":"Tesla" 消息队列：research_queue Agent B 监听：发现任务 → 执行 → 返回结果常见技术：

 Kafka 如果是大数据中的消息 队列就要使用 kafka  RabbitMQ 也是一个消息中间件，使用金融行业  RocktMQ 阿里巴巴的消息组件  Redis Stream redis 中消息队列使用不多 （不用记） 优点：✅ 解耦 ✅ 支持大量 Agent ✅ 异步执行

## 9.3 共享黑板通信（Blackboard Architecture）

在很多现代 Agent 框架里，尤其是 LangGraph，它的 State（状态）管理机制，本质上就是一种简化版的 Blackboard Architecture（共享黑板架构）。

其他存储介质也可以作为黑板，比如 redis 。

多个 Agent 共享一个知识空间。

类似：

Blackboard 规划 Agent 搜索 Agent 写作 Agent 比如：

共享数据库：

"topic":"北京旅游攻略", "research":

"weather":"晴", "spots":["故宫","长城"] "draft":

"status":"writing" 每个 Agent：

 读取自己需要的信息  修改自己负责的部分类似人类团队：大家围绕一个项目文档协作。

常见：

 Redis  PostgreSQL  Vector Database

## 9.4 发布 / 订阅模式 通信机制（Pub/Sub）

要使用到消息组件它也是消息通信，但是重点不同：发布者不知道谁接收消息，消息中心负责广播给订阅者。

Agent 发布事件，感兴趣的 Agent 自动接收。

行情 Agent 发布：股票价格变化事件订阅者：

交易 Agent 风险控制 Agent 通知 Agent 三个 Agent 都收到：

"event":"price_change", "symbol":"AAPL", "price":200 特点：

 发布者和消费者完全解耦  一个事件可以被多个 Agent 消费  适合事件驱动架构

## 9.5 一个典型 Multi-Agent 架构

比如做一个 AI 旅游助手：

用户 Supervisor Agent 搜索 Agent 规划 Agent 价格 Agent

- 共享记忆--------- Final Agent 流程：

## 1 Supervisor 分解任务

## 2 Search Agent 找资料

## 3 Planner Agent 做路线

## 4 Price Agent 找价格

## 5 Final Agent 汇总

Agent 间通过：

 消息  共享 Memory  API 调用 10.多 Agent 编排与通信 10.1 多 Agent 通信（Communication）关注：Agent 之间如何传递信息核心问题：Agent A 如何把信息发送给 Agent B？

例如：

10.2 消息队列：

Agent A

- message Message Queue Agent B 关注：

 消息格式  传输协议  异步通信  消息可靠性  消息路由技术：

 Kafka  RabbitMQ 10.3 多 Agent 编排（Orchestration）关注：谁负责调度谁，以及任务如何流转核心问题： 一个复杂任务如何拆分，并由不同 Agent 协同完成？

例如：

Supervisor Agent Search Agent Code Agent DB Agent 关注：

 任务拆解  Agent 选择  工作流控制  状态管理  结果汇总技术：

 LangGraph  AutoGen

## 10.4 两者关系

实际上：

多 Agent 系统 Agent 通信 Agent 编排怎么传消息 怎么组织工作 Kafka LangGraph RabbitMQ AutoGen A2A 但是在真实系统中，两者经常同时存在。

例如一个企业级 AI 系统：

Supervisor Agent (编排) Research Agent Coding Agent Kafka Topic Kafka Topic (通信) 上层：Supervisor 决定谁干什么下层：Agent 之间通过消息队列交换数据
