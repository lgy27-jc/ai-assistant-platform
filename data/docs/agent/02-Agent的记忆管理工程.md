# Agent的记忆管理工程

## 1 Agent 中的记忆工程

前面我们已经学习了 Agent 最核心的能力：让大模型不只是回答问题，还能够调用工具、执行任务。

但是，当我们真正把 Agent 做成一个可以长期使用的应用时，很快就会遇到一个问题：

Agent 会不会记得我们之前说过的话？

比如，你第一次告诉 Agent：“我叫张三，我是一名 Python 开发者。” 过了一会儿，你又问它：“你还记得我的名字吗？” 如果 Agent 完全不知道你之前说过什么，那么它看起来就不像是在和你持续交流，而更像是在进行一次又一次互不相关的问答。

所以，从一个简单的：LLM → 一问一答发展到真正能够长期与用户交互的：Agent → 多轮对话 → 长期使用中间有一个非常重要的工程问题：如何让 Agent 记住该记住的信息，并且在需要的时候把正确的信息提供给大模型？

这就是我们要学习的——Agent 中的记忆工程（Memory Engineering）。

/ˌen.dʒɪˈnɪə.rɪŋ/

## 1.1 思考

思考：“既然我要让 Agent 记住以前的聊天记录，那我就把所有聊天记录保存下来，每次全部发送给大模型不就可以了吗？” 从功能上来说，这确实可以实现最简单的“记忆”。

例如：

第 1 轮：

用户：我叫张三 AI：你好，张三！

第 2 轮：

用户：我是一名 Python 开发者 AI：好的，我知道了。

第 3 轮：

用户：我想学习 Agent 到了第三轮，我们可以把前面的聊天记录全部发送给大模型：

用户：我叫张三 AI：你好，张三！

用户：我是一名 Python 开发者 AI：好的，我知道了。

用户：我想学习 Agent 这样，大模型自然就知道上下文了。

但是问题也随之出现：如果用户和 Agent 聊了一个月呢？

如果我们把一个月以来的所有聊天记录，每次都完整地发送给大模型，会发生什么？

历史越来越长 Context 越来越大 Token 消耗越来越多成本越来越高响应越来越慢最终可能超过模型的 Context Window 所以，“记住所有东西”并不是记忆工程真正要解决的问题。

真正的问题是：

什么信息应该保存？存到 内存还是 持久化到其他数据库？

什么信息应该长期保存？要提取信息的摘要（总结性的话） 什么时候应该把历史信息取出来？

取哪些信息给大模型？

如何控制 Context 的大小？

这才是 Agent 中真正的记忆工程。

## 1.2 记忆工程解决的，本质上是一个“信息管理问题

我们可以把 Agent 的记忆简单理解成：

用户与 Agent 对话 │ 信息产生 │ 保存到哪里？

│ Memory │ 存到数据库 可以存到 内存中什么时候需要？

检索相关信息组装 Context LLM 回答所以大家要特别注意：Memory 不等于简单的聊天记录。

聊天记录只是记忆的一种数据来源。

真正的 Memory 系统，需要解决的是：信息的存储、管理、检索、压缩以及注入 Context。

接下来我们会逐步学习 Agent 的记忆体系。

首先，我们会从最简单的短期记忆开始：

用户：我叫张三 AI：你好张三用户：我是一名 Python 开发者 AI：好的用户：你还记得我的职业吗？

然后我们会进一步讨论：如果 Agent 重启了怎么办？

这就涉及：记忆的持久化（存储介质） 存到磁盘 （比如 mysql 存储也是数据磁盘） 我们会把聊天记录从程序内存中保存到数据库，让 Agent 即使重新启动，也能够恢复之前的会话。

接下来，我们还会遇到一个更加现实的问题：聊天记录越来越长怎么办？

这时候就会涉及：

对话摘要 总结的内容最近消息保留 Token 管理 Context 压缩再往后，我们会进入更加重要的：长期记忆例如 Agent 不需要记住用户说过的每一句话，但是它可能需要记住：

用户叫张三用户是一名 Python 开发者用户喜欢简洁的回答用户正在开发一个 Agent 项目这些信息可能会跨越多个会话长期存在。

最终，我们会把这些知识组合起来，形成一个更加完整的 Agent Memory 架构：

Agent 短期记忆 长期记忆最近对话 用户信息当前任务 历史事实当前上下文 历史经验 Context 管理----->比如摘要提取 信息压缩 信息裁剪等等 LLM 所以大家不要把重点放在某一个具体的 API 上。

我们真正要掌握的是一个思想：Agent 的记忆，本质上不是“把所有东西都记下来”，而是让 Agent 在正确的时间，获得正确的信息。

## 1.3 LangChain 传统的 Memory

LangChain 为了支持多轮对话, 一个很重要的功能就是对过去信息的记忆, 即 Memory 模块. import openai import os from langchain_classic.chains import ConversationChain from langchain_classic.memory import ConversationBufferMemory from langchain_openai import ChatOpenAI from langchain.agents import create_agent import os api_key = os.getenv("DEEPSEEK_API_KEY")

api_base = os.getenv("DEEPSEEK_API_BASE") llm = ChatOpenAI( model="deepseek-chat", api_key=api_key, base_url=api_base, # 第 1 个对话链 conversation = ConversationChain( llm=llm, verbose=True, memory=ConversationBufferMemory() # 第 2 个对话链 conversation.predict(input="嗨 , 你好啊!") res = conversation.predict(input="我很好 , 正在和 AI 进行对话呢!")

print(res) res = conversation.predict(input="给我讲讲关于你的事情吧 .") print(res) 输出结果:

- > Entering new ConversationChain chain... Prompt after formatting:

The following is a friendly conversation between a human and an AI. The AI is talkative and provides lots of specific details from its context. If the AI does not know the answer to a question, it truthfully says it does not know. Current conversation:

Human: 嗨 , 你好啊 !

AI:

- > Finished chain.

- > Entering new ConversationChain chain... Prompt after formatting:

The following is a friendly conversation between a human and an AI. The AI is talkative and provides lots of specific details from its context. If the AI does not know the answer to a question, it truthfully says it does not know. Current conversation:

Human: 嗨 , 你好啊 !

AI: 嗨！你好呀！很高兴见到你！

今天有什么想聊的吗？无论是生活、学习、工作，还是想探讨有趣的话题，我都很乐意陪你聊聊~ Human: 我很好 , 正在和 AI 进行对话呢 !

AI:

- > Finished chain. 哈哈，那真是太棒了！能和你这样聊天对我来说也是件开心的事～ 作为 AI，我其实没有真实的“感受”，但设计我的目标就是尽可能理解你、提供有用的信息或纯粹陪你轻松对话。你最近有特别感兴趣的事情吗？比如科技、艺术、 书籍，或者有没有什么小烦恼想聊聊？

- > Entering new ConversationChain chain... Prompt after formatting:

The following is a friendly conversation between a human and an AI. The AI is talkative and provides lots of specific details from its context. If the AI does not know the answer to a question, it truthfully says it does not know. Current conversation:

Human: 嗨 , 你好啊 !

AI: 嗨！你好呀！很高兴见到你！

今天有什么想聊的吗？无论是生活、学习、工作，还是想探讨有趣的话题，我都很乐意陪你聊聊~ Human: 我很好 , 正在和 AI 进行对话呢 !

AI: 哈哈，那真是太棒了！能和你这样聊天对我来说也是件开心的事～ 作为 AI，我其实没有真实的“感受”，但设计我的目标就是尽可能理解你、提供有用的信息或纯粹陪你轻松对话。你最近有特别感兴趣的事情吗？比如科技、艺术、书籍，或者有没有什么小烦恼想聊聊？

Human: 给我讲讲关于你的事情吧 . AI:

- > Finished chain. 当然可以！让我来介绍一下自己~ 我是 DeepSeek，由深度求索公司创造的 AI 助手。我的“大脑”是一个大型语言模型，通过分析海量的文本数据来学习知识和语言模式，从而能够理解和生成人类语言。

- 一些关键特点： ** 1. **知识范围**：我的训练数据涵盖到 2024 年 7 月，包括科学、历史、文化、技术等各领域，但实时信息需要联网搜索（需要你手动点开联网搜索按键哦）。

2. **能力 **：我可以回答问题、协助写作、编程、分析问题、创意讨论等，还支持上传图像、 PDF、Word 等多种文件并读取其中的文字信息来处理。

## 3 **性格设计**：尽量友好、细致，喜欢提供有深度的信息，但也注重对话的轻松感~

4. **局限性**：我没有真实的意识或情感，所有回应都基于数据模式和算法生成；也不具备多模态识别（比如直接“看 ”图，但能读取文字内容）。

- 有趣的是**：我的回复都是实时生成的，没有预设剧本，每次对话都是独特的！如果你好奇技术细节，比如我的参数规模、训练方式等，我也可以展开聊聊~ 你想了解我的哪个方面呢？

上面的方式不常用了 只是让你了解一下记忆功能的 之前的一些历史技术。

1.4 ConversationBufferMemory 与 InMemorySaver 区别补充： # checkpoint 这个词在模型训练的时候见过，当模型训练到一半的时候 出现异常终止了，下次再训练的时候就从上一个检查点开始续训，这个过程叫做断点续训。

checkpoint 持久化当前的状态 status

## 1.4.1 ConversationBufferMemory

它主要就是：保存聊天记录。

例如：

用户：我叫张三 AI：你好张三用户：我叫什么？

AI：你叫张三它把之前的对话保存下来，再交给 LLM。

## 1.4.2 InMemorySaver

memory = InMemorySaver() agent = create_agent( model=llm, checkpointer=memory 它主要是：保存 Agent 的状态(不仅仅是对话信息，还有很多其他的信息，比如 对话 id)。

其中当然也包括：messages（聊天记录） 所以它也能实现多轮对话。

但它比 ConversationBufferMemory 更适合 Agent。

1.4.3 thread_id 是干什么的？

config = "configurable":

"thread_id": "user-001" 就是告诉 Agent：这次对话属于哪个会话。

例如：

user-001-chat-001 user-001-chat-002 user-002-chat-001 不同 thread_id 的对话互相隔离。

## 1.4.4 最简单的记忆

你可以直接这样记：

ConversationBufferMemory 保存聊天记录适合普通 Chain InMemorySaver + thread_id 保存 Agent State (信息更全) 适合 Agent 而且：InMemorySaver 默认是内存存储，程序重启后数据通常就没了。

生产环境再换成数据库等持久化 Checkpointer。

思考一个问题： InMemorySaver 存储的状态会作为上下文传递给大模型，如果聊天内容很多怎么办？增加了 token 的耗费.

## 1.5 记忆压缩

需要用到另外一个中间件，也是 langchain 提供的。

import os from dotenv import load_dotenv from langchain_openai import ChatOpenAI from langchain.agents import create_agent # 旧消息压缩成摘要 from langchain.agents.middleware import SummarizationMiddleware from langgraph.checkpoint.memory import InMemorySaver load_dotenv() # 1. LLM llm = ChatOpenAI( model="deepseek-chat",

api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_API_BASE"), temperature=0.7, # 2. Memory memory = InMemorySaver() # 3. 创建 Agent agent = create_agent( model=llm, tools=[], checkpointer=memory, system_prompt=""" 你是一个友好的聊天助手。

请使用简体中文回答。

 # 当消息过多时进行摘要 # 如果有 5 条消息 还没有达到 trigger=6，所以不会触发摘要。

 # 1 2 3 4 5 全部保留 # 如果有 10 条消息 # 1 2 3 4 5 6 7 8 9 10 # 被摘要 保留 middleware=[ SummarizationMiddleware( model=llm, # 超过 6 条消息时触发处理 trigger=("messages", 6), # 保留最近 4 条消息 keep=("messages", 4), # 4. 指定会话 config = "configurable": "thread_id": "user-001-chat-001" # 5. 多轮对话 while True:

question = input(" 你：") if question == "exit":

break result = agent.invoke( "messages": ["role": "user", "content": question], config=config print("：", result["messages"][-1].content) 如果压缩的内容还是很多 可以怎么处理？

“窗口裁剪”需求非常常见，但通常不是为了删除历史，而是为了控制每次 LLM 的上下文长度。

## 1.6 记忆裁剪

是真正的从 InMemorySaver 中裁剪消息 而不是进行压缩 import os from dotenv import load_dotenv from langchain_openai import ChatOpenAI from langchain.agents import create_agent from langchain_core.messages import RemoveMessage # 删除消息 # trim_messages 是 langchain 提供的裁剪消息的函数 from langchain_core.messages.utils import trim_messages

from langgraph.checkpoint.memory import InMemorySaver load_dotenv() # 1. LLM llm = ChatOpenAI( model="deepseek-chat", api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_API_BASE"), # 2. Checkpointer memory = InMemorySaver() # 3. Agent agent = create_agent( model=llm, tools=[], checkpointer=memory, # 记忆功能

 # 配置会话的 id config = "configurable": "thread_id": "user-001" while True:

question = input(" 你：") if question == "exit":

break # ① 调用 Agent result = agent.invoke( "messages": ["role": "user", "content": question], config=config # 取得 ai 回复的内容 ai_message = result["messages"][-1] print("：", ai_message.content) # ② 获取 Checkpoint 当前 State 状态包括了当前 agent 的所有数据 state = agent.get_state(config) # 取得历史消息 比如 HumanMessage+ AiMessage[tool_calls:tool_name:'',参数] + ToolsMessage 等

old_messages = state.values["messages"] # ③ 裁剪 得到的是保留的消息 new_messages = trim_messages( # 把最新的 4 轮的信息获取出来 old_messages, max_tokens=4, # 保留的轮次 strategy="last", # 最新的 token_counter=len, # 计算 token 的方式。这里传入内置的 len 函数，意味着用"消息条数"来当 token 数， 而不是真正的 LLM tokenizer。

start_on="human", # 从人类发的消息开始计算 include_system=True, # 包含系统消息 就是 ai 回答的内容 # ④ 找出保留的消息的 id 列表推导式 new_ids = message.id for message in new_messages if message.id is not None # 找出要被删除的消息 如果 id 不在保留的 id 的范围内就属于要删除的 消息 remove_messages = [ RemoveMessage(id=message.id) for message in old_messages if message.id not in new_ids

 # ⑤ 真正修改 Checkpoint State if remove_messages:

agent.update_state( config, "messages": remove_messages ) # 删除消息 把要删除的消息从 old_messages 中删除 “窗口裁剪”需求非常常见，但通常不是为了删除历史，而是为了控制每次 LLM 的上下文长度。

## 2 状态持久化

观察分析需求情况：后期一些任务要交给 Agent 完成，可能要很长时间 几分钟 甚至更久（几个小时）， 此时如果执行到一半的时候出现异常重新开始就很耗费时间了。此时就提出了 一个状态恢复. 当系统恢复正常的时候要从之前失败的点开始，而不是从头来一遍。要实现这个需求就需要将 agent 运行的每个状态都保存起来，这也是属于记忆工程的一个分支。

把 Agent 的状态持久化到数据库，而不仅仅是聊天记录 好处是 如果 Agent 的任务很长，执行到一半时候出现异常中断了，重启后还可以通过持久化的状态在原来的基础上进行恢复把 Agent 状态持久化到数据库，核心价值之一就是故障恢复：当长任务执行到一半因异常中断，重启后能从上次成功保存的“检查点”继续，而不是从头再来。

- 创建数据库 CREATE DATABASE IF NOT EXISTS langgraph_db;

## 2.1 代码

import os import tempfile import pymysql from dotenv import load_dotenv from langchain_openai import ChatOpenAI from langchain.agents import create_agent from langchain_core.tools import tool # PyMySQLSaver 将状态持久化到 mysql 中 from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver # 1. 加载环境变量 load_dotenv()

 # 2. 初始化大模型 llm = ChatOpenAI( model="deepseek-chat", api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com"), temperature=0.7, # 3. 模拟一个不稳定的工具 # 在电脑的临时文件夹中，定义一个标记文件的完整路径，用它来模拟工具第一次执行失败、第二次执行成功。

FLAG_FILE = os.path.join(tempfile.gettempdir(), "unstable_task_flag") def unstable_task(query: str) -> str:

模拟一个不稳定的任务：

第一次执行故意失败，第二次执行成功。

if os.path.exists(FLAG_FILE): # 说明前面有一次执行失败了 这一次要成功 os.remove(FLAG_FILE) print("[工具] 检测到之前执行失败过。") print("[工具] 正在重新执行任务...") print("[工具] 第二次执行成功！") return f"任务完成：query" else: # 第一次模拟工具执行失败 with open(FLAG_FILE, "w", encoding="utf-8") as f:

f.write("failed_once") print("[工具] 开始执行任务...") print("[工具] 模拟任务执行异常！") raise RuntimeError("模拟工具执行失败！") # 4. MySQL 配置 MYSQL_CONFIG = "host": os.getenv("MYSQL_HOST", "localhost"), "port": int(os.getenv("MYSQL_PORT", "3306")), "user": os.getenv("MYSQL_USER", "root"), "password": os.getenv("MYSQL_PASSWORD", "1234"),

"database": os.getenv("MYSQL_DATABASE", "langgraph_db"), "charset": "utf8mb4", "autocommit": True, # 重要：重启前后必须使用相同的 thread_id THREAD_ID = "fail-demo-001" config = "configurable": "thread_id": THREAD_ID # 5. 主程序 def main():

conn = pymysql.connect(**MYSQL_CONFIG) # 连接数据库 try:

 # 统一数据库连接排序规则 （不用关注） with conn.cursor() as cursor:

cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci") cursor.execute(""" SELECT print("MySQL 连接配置：", cursor.fetchone()) # 创建 Checkpointer memory = PyMySQLSaver(conn) # 初始化数据表 会自动创建数据表 （存储状态的） memory.setup() print(" Checkpoint 初始化成功！") # 创建 Agent agent = create_agent( model=llm, tools=[unstable_task],

checkpointer=memory, system_prompt=""" 你是一个任务执行助手。

当用户要求执行任务时，必须调用 unstable_task 工具。

不要只用文字回答，必须实际调用工具。

工具执行失败时，不要假装任务已经完成。

print("Agent 初始化成功！") # 6. 启动时检查是否存在未完成任务 print(" 正在检查历史执行状态...") # 获取状态信息 这个信息很全 snapshot = agent.get_state(config) if snapshot.next:

print(" 发现未完成的任务！") print("待执行节点：", snapshot.next) print(" 开始恢复之前中断的任务...") try:

 # 从最近一次成功的 Checkpoint 继续执行 底层是可以从数据库中查找到的 result = agent.invoke(None, config=config) print(" 任务恢复成功！") print("AI：", result["messages"][-1].content) except Exception as e:

print(" 任务恢复失败：", e) print("程序退出，请检查错误后再次启动。") return else:

print(" 没有检测到未完成的任务。") # 7. 正常接收用户任务 print(" 已启动！") print("输入 exit 退出程序。") while True:

question = input(" 你：").strip() if question.lower() == "exit":

print("程序正常退出。") break if not question:

continue try:

result = agent.invoke( "messages": ["role": "user", "content": question], config=config print("：", result["messages"][-1].content) except Exception as e:

print(" 任务执行发生异常：", e) print(" 模拟程序中断！") print("Checkpoint 已用于保存可恢复的执行状态。") print("请重新启动程序，观察自动恢复效果。") # 直接退出，模拟服务宕机 return finally:

conn.close() print(" 连接已关闭。") # 8. 程序入口 if __name__ == "__main__":

main() 这段代码属于 Agent 的短期记忆（Short-term Memory），更准确地说，是基于 MySQL Checkpoint 实现的持久化会话状态。它不属于长期记忆（Long-term Memory）。

五、实际测试步骤第一次运行启动：python .\16_checkpoint_agent_memory.py 输入：你：请调用工具执行一个任务，任务内容是发送一封测试邮件。

预期结果：

[工具] 开始执行任务... [工具] 模拟任务执行异常！

任务执行发生异常：模拟工具执行失败！

模拟程序中断！

请重新启动程序，观察自动恢复效果。

程序自动退出。

第二次运行再次执行： python .\16_checkpoint_agent_memory.py 预期结果：

正在检查历史执行状态... 发现未完成的任务！

待执行节点：('tools',) 开始恢复之前中断的任务... [工具] 检测到之前执行失败过。

[工具] 正在重新执行任务... [工具] 第二次执行成功！

任务恢复成功！

AI：任务已经完成…… 这里的节点名称可能随 LangGraph 版本有所不同。

## 2.2 这个实验需要理解的三个核心知识点

概念 在本实验中的体现 Checkpoint将 Agent 执行状态保存到 MySQL Thread ID 标识同一个执行会话 Resume 使用 invoke(None, config) 恢复未完成任务还有一个非常重要的生产环境知识点：

恢复时，失败节点会重新执行，不代表之前的业务操作一定没有成功。

例如，工具已经成功发送邮件，但在返回结果之前程序崩溃，那么恢复时可能再次发送邮件。因此，真实业务需要增加幂等键，防止重复操作。

GitHub+1 另外，重新做一轮实验时，记得清除临时标记文件，并使用新的 THREAD_ID，避免读取上一次已经完成的任务。

这样，你就能完整演示：Agent 执行 → 异常中断 → MySQL 持久化 → 程序重启 → 自动恢复 → 任务完成。

## 3 长期记忆与短期记忆

## 3.1 短期记忆

就是我们现在一直研究的 当前对话上下文：

我叫张三我来自贵州我 18 岁我有驾照通常存在 Agent State / Checkpoint 里。

它主要服务于：当前这一次对话，让模型知道前面聊了什么。

所以你做窗口裁剪，就是在管理这种短期记忆。

## 3.2 长期记忆

长期记忆指的是：即使当前对话结束、换了一个 thread，甚至重新启动程序，Agent 仍然可以取出来使用的信息。

例如：

用户偏好：

- 喜欢吃贵州菜

- 喜欢 87 键键盘

- 喜欢用 Python 这种东西通常不会单纯放在当前 conversation 的 messages 里，而是单独存储，例如：

长期记忆数据库 user_id = 001 用户偏好 / 用户资料 / 历史事实下一次开新对话时，再检索相关信息给 Agent。

除了 常见的技术之外哪些东西可以作为亮点 可以写到简历上本体论深度学习 Milvus 中的 HNSW 索引 Agent 记忆管理工程领域驱动架构

## 4 软件工程中的代码项目开发模型

## 4.1 增量模型（Incremental Model）

思路：把系统拆成多个增量，一个一个交付特点：每个增量都是一个可运行的小系统优点：早交付、早反馈和迭代的区别：增量是"一块块加功能"，迭代是"一遍遍打磨"

## 4.2 迭代模型（Iterative Model）

思路：先做个粗糙版本，然后一轮轮细化特点：每轮都走一遍完整流程，逐步逼近最终系统实际中常合称 迭代增量模型（Iterative and Incremental），这是敏捷的思想基础。

不太推荐

## 4.3 敏捷模型/敏捷开发

敏捷不是一套固定流程，而是一种"价值观 + 原则"，核心是：小步快跑、持续交付、拥抱变化、和客户紧密合作。

它诞生的直接原因，就是瀑布模型太慢、太僵——需求一变就崩。

配套还有 12 条原则，最关键的几条：

- 尽早、持续交付有价值的软件

- 欢迎需求变化，哪怕在后期

- 频繁交付可工作的软件（几周而非几个月）

- 业务人员和开发人员每天一起工作

- 以可工作的软件衡量进度

- 简单——最大化不做的事

- 团队自组织

- 定期反思并调整
