# LangGraph

1. 为什么需要 LangGraph？

和之前的 LangChain 的前缀是一样的 最开始一个 个人项目, 后面这个作者成立一家公司运营，这家公司就是 LangChain（公司的名字），LangGraph 也是这家公司的。

可以把 LangGraph 理解为：专门用来管理 AIAgent 工作流程的框架。

它主要解决一个问题：当 AI 需要完成一件复杂的事情，需要经过多个步骤、调用多个工具、根据结果做不同判断时，如何让整个过程有序、 可控地运行。

1.1 为什么需要 LangGraph？

先看一个简单的例子。

假设你要开发一个 AI 旅游助手，用户说： 帮我规划一个去上海的三日游。

AI 需要完成以下工作：

 理解用户的旅游需求。

 查询上海的景点。

 查询景点附近的酒店。

 根据景点和酒店的位置规划路线。

 如果预算超标，重新调整方案。

 最后生成旅游攻略。

这不是简单地让大模型回答一个问题，而是一个包含多个步骤的 工作流程。

如果只使用普通的大模型 API，我们需要自己编写大量代码来控制：

 下一步应该执行什么？

 上一步执行结果如何传递给下一步？

 如果某一步失败了怎么办？

 如果需要重新执行某一步怎么办？

 如果需要人工确认怎么办？

这些问题就是 LangGraph 想要解决的。

1.2 LangGraph 是怎么解决的？

它把整个 AI 工作流程抽象成三个核心概念：

① 节点（Node） 节点就是一个具体的任务。

例如：

 查询景点  查询酒店  规划路线  生成攻略每个节点可以调用大模型，也可以执行 Python 代码或调用外部工具。

② 边（Edge） 边就是节点之间的连接，决定任务执行的先后顺序。

例如：查询景点 → 查询酒店 → 规划路线 → 生成攻略。

还可以设置条件：如果预算超标，就返回重新规划；如果预算合理，就继续生成攻略。

③ 状态（State） 状态可以理解为整个工作流程共享的记事本，本质就是每个环节产生的数据例如：

 用户的旅游需求 ： 用户的输入数据  查询到的景点  酒店信息  当前预算  已完成的任务每个节点都可以读取状态，也可以更新状态，让后续节点使用。

1.3 LangGraph 和普通 Agent 有什么区别？

可以这样理解：

普通 Agent LangGraph 让 AI 自主决定下一步做什么 可以明确设计执行流程简单任务比较方便 复杂任务更容易管理流程控制相对有限 支持条件分支、循环状态管理需要自己处理 提供统一的状态管理机制复杂流程不容易控制 支持暂停、恢复和人工介入注意：LangGraph 并不是用来替代大模型的，它也不是一个大模型。它是帮助我们组织和管理 Agent 工作流程的工具。

## 1.4 最后用一句话总结

大模型负责思考和决策，工具负责执行具体任务，而 LangGraph 负责组织、协调和管理整个执行过程。

如果把开发一个 AI Agent 比作管理一个团队：

 大模型：团队里的聪明员工。

 工具：员工可以使用的各种工具。

 LangGraph：团队的工作流程和任务调度系统。

所以，当你开发的 Agent 只是简单地问答、调用一两个工具时，不一定需要 LangGraph。

但当 Agent 开始涉及多步骤任务、复杂判断、循环执行、长期状态管理和人工审批时，LangGraph 就会非常有价值。

一句话理解：LangGraph 帮助我们把复杂的 AI 任务组织成一个可执行、可控制的工作流。

1.5 为什么不直接使用 Python 基础的语法完成呢？

Python 本身完全可以实现复杂流程。

RAG 流程：检索（知识图谱/向量库/myql）--->增强生成(调用大模型)---->给到用户例如：

 # 第一步：判断用户的问题属于哪一类 # 例如：知识类问题，或者需要查询业务数据库的问题 question_type = classify(question) # 第二步：根据问题类型，选择不同的数据获取方式 if question_type == "knowledge":

 # 如果是知识类问题，就从知识库中检索相关资料 context = retrieve(question) else:

 # 如果是业务类问题，就查询数据库，获取真实的业务数据 context = query_database(question) # 第三步：检查获取到的信息是完整 # 如果信息不够准确、相关性不高，就尝试重新检索 while not is_good_enough(context):

 # 根据当前问题重新组织或优化查询问题 question = rewrite(question) # 使用优化后的问题，再次从知识库中检索相关信息 context = retrieve(question) # 第四步：将获取到的信息交给大模型，生成最终回答 answer = generate(context) 这段代码本身并没有问题。但随着项目变复杂，我们还需要考虑：

1.5.1 如何统一管理不同步骤之间的数据？

例如，第一步识别出用户要 查询考试时间，第二步 查询数据库，第三步生成回答。

每个步骤都需要用到前面步骤产生的数据。普通 Python 可能需要不断传递参数：

question_type = classify(question) data = query_database(question, question_type) result = check_data(data, question) answer = generate_answer(question, data, result) 步骤变多以后，参数可能越来越多，难以管理，容易传递错误，所以要花时间去检测，但是如果每个函数传递的参数统一那就可以避免这种问题的出现了，此时LangGraph 就提供了一个 状态管理机制 来解决这个问题。

LangGraph 可以通过一个共享的 State（状态） 保存流程中需要的数据：

state = "question": "计算机考试什么时候举行？", "question_type": "exam_date", "context": "", "answer": "" 每个节点（暂时理解为函数）都可以读取状态中的数据，并更新自己负责的字段。可以把 State 理解为：整个工作流程共享的一份数据记录。

## 1.5.2 如何追踪每个节点的执行情况？（了解）

假设用户发现答案不对，你需要排查问题出在哪里。是问题分类错了？数据库没查到数据？还是最后生成的回答有误？

如果整个流程只是一大段代码，排查起来可能比较困难。使用 LangGraph，可以将每个处理步骤组织成独立的节点，并结合运行日志、追踪工具（langsmith）等观察：

 哪个节点执行了？

 节点输入和输出是什么？

 哪个步骤报错了？

 为什么流程走到了这个分支？

简单说，就是让你更容易定位问题发生在哪一步。

注意：节点化本身不代表自动记录了所有细节，具体追踪能力取决于日志和监控配置。

## 2 理解 LangGraph 的三个核心概念

面试：LangGraph 核心组件有那三个？

## 2.1 LangGraph 的基本组成

LangGraph 的核心思想可以概括为：

State+Node（函数）+Edge（边） = 可执行的工作流图 State：流程中需要传递的数据。

Node：负责完成具体任务的节点。

Edge：决定节点之间的执行关系。

例如：

State 用户问题 → [分类节点] 条件边判断 [知识检索] [数据库查询] [生成答案] 图不仅描述有哪些任务，还描述任务之间的关系。

## 2.2 案例需求

我们要实现一个简化的 AI 学习助手。

系统需要：

 接收用户问题。

 判断问题类型。

 知识问题进入知识检索节点。

 教务问题进入数据库查询节点。

 检查查询结果是否需要优化。

 不满足要求时改写问题并重试。

 满足要求后生成答案。

为了让示例能够独立运行，我们使用模拟数据和确定性的质量判断逻辑。后续可以将模拟节点替换成真实的大模型、向量数据库和业务系统。

## 2.3 完整代码

安装依赖：

pip install -U langgraph 第一次见到是 内存记忆管理完整代码：

 # 导入 TypedDict，用于定义 State 中各个字段的名称和数据类型 from typing import TypedDict # 导入 LangGraph 的核心组件：

 # StateGraph：用于创建工作流图 # START：表示工作流的入口 # END：表示工作流的结束 from langgraph.graph import StateGraph, START, END # 1. 定义 State：统一管理整个工作流中的共享数据 class AgentState(TypedDict, total=False):

 # 用户提出的问题 question: str # 问题分类结果，例如 academic [/ˌækəˈdemɪk/ 学术的]（课程相关）或 knowledge（一般知识） question_type: str # 从知识库或数据库中获取的信息 context: str # 最终生成的回答 answer: str # 是否需要优化查询问题，True 表示需要重新查询 need_optimize: bool # 已经重试的次数，用于控制循环 retry_count: int # 2. 定义节点：每个节点负责完成一项具体任务 def classify_question(state: AgentState):

 # 从当前 State 中读取用户的问题 question = state["question"] # 简单演示问题分类：

 # 如果问题中包含“课程”或“考试”，就归类为课程相关问题 if "课程" in question or "考试" in question:

 # 返回需要更新的 State 字段 return "question_type": "academic" # 其他问题归类为一般知识问题 return "question_type": "knowledge" def retrieve_knowledge(state: AgentState):

 # 知识检索节点：

 # 实际项目中可以在这里调用向量数据库或知识库进行检索 # 此处直接返回固定文本，模拟检索结果 return "context": "知识库：LangGraph 用图管理 AI 任务流程。" def query_database(state: AgentState):

 # 数据库查询节点：

 # 实际项目中可以在这里查询教务系统或其他业务数据库 # 此处直接返回固定文本，模拟数据库查询结果 return "context": "教务系统：本课程考试时间为 11 月 15 日。" def check_quality(state: AgentState):

 # 质量检查节点：

 # 从 State 中读取当前的重试次数，如果还没有该字段，就默认为 0 retry_count = state.get("retry_count", 0) # 教学演示逻辑：

 # 第一次检查时 retry_count 为 0，需要重试；

 # 重试一次后 retry_count 为 1，不再需要重试 # 注意：这里是模拟判断，实际项目中可以根据检索结果的相关性、 # 完整性等指标，判断是否需要重新查询 return "need_optimize": retry_count < 1 def rewrite_question(state: AgentState):

 # 查询结果不理想时，重新组织用户的问题 # 读取当前重试次数，默认为 0 retry_count = state.get("retry_count", 0) # 更新 State 中的两个字段：

 # 1. 在原问题后增加提示，让问题表达得更明确 # 2. 将重试次数加 1 return "question": state["question"] + " 请提供更准确的信息", "retry_count": retry_count + 1, def generate_answer(state: AgentState):

 # 根据前面检索或查询得到的 context，生成最终回答 # 此处直接拼接文本进行演示；实际项目中可以调用大模型生成答案 return "answer": f"根据查询结果：state['context']" # 3. 创建工作流图 # 使用 AgentState 指定整个工作流共享的数据结构 builder = StateGraph(AgentState) # 初始化状态图 # 将各个处理函数注册为节点 # 第一个参数是节点名称，第二个参数是负责执行任务的函数 builder.add_node("classify", classify_question) # 问题分类 builder.add_node("retrieve", retrieve_knowledge) # 知识库检索

builder.add_node("query_db", query_database) # 数据库查询 builder.add_node("check", check_quality) # 检查查询结果 builder.add_node("rewrite", rewrite_question) # 改写问题 builder.add_node("generate", generate_answer) # 生成最终回答 #此时所有的节点都添加到 状态图中 但是还没有组织 这些节点先后顺序关系 要通过边来组织 # 4. 设置工作流入口 # 工作流启动后，首先执行 classify 节点 # add_edge(START, "classify") —— 固定路由

builder.add_edge(START, "classify") # 5. 设置问题分类分支 def route_by_type(state: AgentState):

 # 根据 classify 节点写入 State 的 question_type， # 决定接下来执行哪个节点 if state["question_type"] == "knowledge":

return "go_retrieve" # 一般知识问题，进入知识库检索节点 return "go_query_db" # 课程相关问题，进入数据库查询节点 # 为 classify 节点添加条件边 # route_by_type 负责判断走哪条分支；

 # 后面的字典将判断函数返回的结果映射到实际节点 builder.add_conditional_edges( "classify", #从这个节点出发 也就是这个节点返回出来的值给到 函数 route_by_type route_by_type, #根据 route_by_type 函数的返回值，决定走到 retrieve 还是 query_db。

"go_retrieve": "retrieve", # 返回 "retrieve" → 走 retrieve 节点[这个是节点的名字] "go_query_db": "query_db", # 返回 "query_db" → 走 query_db 节点 # 6. 查询完成后，统一进入质量检查节点 # 无论执行的是知识库检索，还是数据库查询， # 查询完成后都进入 check 节点检查结果 builder.add_edge("retrieve", "check") # add_edge 只是注册边 与顺序没关系 # 只要执行到 query_db 节点，执行完之后就一定会走 check 节点。

builder.add_edge("query_db", "check") # 只要 进入 query_db 节点 就可以走 check 节点 # 7. 根据质量检查结果，决定重试还是生成答案 def route_by_quality(state: AgentState):

 # 读取 check 节点写入 State 的判断结果 if state["need_optimize"]:

return "go_rewrite" # 结果还不理想，改写问题后重新查询 return "go_generate" # 结果满足要求，生成最终答案 # 为 check 节点添加条件边 builder.add_conditional_edges( "check", route_by_quality, "go_rewrite": "rewrite", "go_generate": "generate", # 8. 建立循环：问题改写后，重新进行分类 # rewrite 执行完毕后，回到 classify 节点 # 重新分类，并再次选择知识库检索或数据库查询 builder.add_edge("rewrite", "classify")

 # 9. 设置工作流出口 # generate 节点完成后，工作流结束 builder.add_edge("generate", END) # 10. 编译并执行工作流 # compile() 将图结构编译成可以执行的工作流 graph = builder.compile() # invoke() 启动工作流，并传入初始 State # 初始状态中只提供用户问题和初始重试次数；

 # 其他字段会在执行过程中由各个节点逐步补充 result = graph.invoke( "question": "这门课程什么时候考试？", "retry_count": 0, # 从执行结束后的 State 中读取最终答案和重试次数 print(result["answer"]) print("重试次数：", result["retry_count"]) 根据代码画出上面的流程预期输出：

根据查询结果：教务系统，本课程考试时间为 11 月 15 日。

重试次数：1 注意：这里的检索、质量检查和答案生成均为教学模拟，并未真正连接数据库或调用大模型。

## 3 进一步理解 LangGraph

## 3.1 LangGraph 能解决什么问题？ （面试问题）

## 3.1.1 流程组织

将复杂任务拆分成明确的节点，避免所有逻辑集中在一个大函数中。

## 3.1.2 状态管理

通过统一的 State 结构组织不同节点之间的数据传递。

## 3.1.3 条件路由

条件路由可以产生条件边可以根据分类结果、业务规则或模型判断选择不同执行路径。

## 3.1.4 循环与重试

产生循环边支持将流程连接成循环，并根据条件决定何时继续或退出。

## 3.2 State、Checkpointer 和 记忆 的区别

这三个概念在实际开发中容易混淆。

State： 当前执行流程的数据，一般是我们自己定义好的数据 Checkpointer： 保存图执行过程中的状态快照，以便后续继续执行、恢复或检查。

对话记忆：前面的langchain 中的状态数据有 messages[HumanMessages，AIMessages，ToolMessages] 让应用在不同轮次的交互中利用历史消息或提炼后的用户信息。

例如，学生今天询问考试时间，明天又询问复习计划。

如果希望系统能够利用昨天的对话，需要进一步设计对话历史、存储方式和记忆检索策略，而不能仅依赖一个普通的 State 定义。

3.2.1 如何处理中断、恢复与人工审批 ？

中断恢复：比如一个任务 需要 1 小时 执行到 30 分钟的时候出现异常中断了，需求是重新执行的时候要从之前的中断之前前的最后一个成功点的基础上继续执行，而不是从 0 开始人工审批 ：一个任务执行到中途的某个环节需要人工审批，人工审批之后才能继续后续的任务。

比如:生成文章 而且可以发布的一个 Agent , 根据主题生成文章---->自己做一遍质量检查

- >现在生成叫做草稿，这个草稿内容需要人工审批---->人工审批通过之后--->继续发布任务假设 AI 学习助手不只是查询考试时间，还可以帮用户报名考试。用户点击“报名”后，系统可能需要先让用户确认，再真正提交报名。

流程就会变成：

 AI 收集报名信息。

 系统检查信息是否完整。

 暂停流程，等待用户(管理员)确认。

 管理员确认后，继续提交报名。

如果涉及退款、转账等高风险操作，也可能需要人工审核，LangGraph 支持通过中断机制暂停执行，并在满足条件后恢复流程，这就像办事办到需要签字的环节时，先停下来等人确认，确认之后再继续办理。

3.2.2 如何保存执行状态并在之后继续运行？

假设 AI 已经完成了报名信息收集，但需要等用户第二天审批，如果程序关闭了，第二天重新启动时，系统还需要知道：

 用户之前填写了什么？

 已经执行到了哪一步？

 是否已经审批？

 接下来应该执行什么？

LangGraph 可以配合 Checkpointer（检查点机制） 保存特定会话的图状态，在正确配置持久化存储和会话标识后，支持之后恢复执行。

需要注意：State 是运行流程中的状态数据，Checkpointer 则负责保存检查点；它们不是一回事。恢复执行也不意味着所有外部操作都会自动回滚或重做，因此实际业务还需要考虑重复提交等问题。

其实上 中断恢复 在 langchain 中讲过类似的代码

## 3.2.3 人工审批代码案例

把状态数据缓存到 mysql 中 import pymysql from contextlib import contextmanager from typing import Iterator, TypedDict from pymysql.cursors import DictCursor from langgraph.graph import StateGraph, START, END from langgraph.types import interrupt, Command from langgraph.checkpoint.mysql import base as mysql_base

from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver # 1. MySQL 数据库配置 DB_URI = "mysql://root:1234@127.0.0.1:3306/langgraph_demo" # 与现有 MySQL 检查点表的排序规则保持一致 TARGET_COLLATION = "utf8mb4_unicode_ci" # 2. 兼容 MySQL 8.4 的排序规则问题 patched_select_sql = mysql_base.SELECT_SQL.replace( "channel VARCHAR(150) CHARACTER SET utf8mb4 PATH '$'",

"channel VARCHAR(150) CHARACTER SET utf8mb4 " f"COLLATE TARGET_COLLATION PATH '$'" if patched_select_sql == mysql_base.SELECT_SQL:

raise RuntimeError( "没有找到需要修改的 SQL 片段，请检查 " "langgraph-checkpoint-mysql 版本。" from typing import Generator from contextlib import contextmanager class CompatiblePyMySQLSaver(PyMySQLSaver):

def _select_sql(where: str) -> str:

return patched_select_sql.replace("WHERE", where) def from_conn_string( cls, conn_string: str ) -> Generator["CompatiblePyMySQLSaver", None, None]:

with pymysql.connect(

- cls.parse_conn_string(conn_string), autocommit=True ) as conn:

with conn.cursor(DictCursor) as cur:

cur.execute(f"SET SESSION collation_connection = 'TARGET_COLLATION'") yield cls(conn) # 3. 定义 State class ArticleState(TypedDict, total=False):

 # 文章信息 topic: str # 文章主题 article: str # 文章内容 # 审批信息 approval_status: str # 审批状态 approval_comment: str # 审批意见 # 工作流状态 status: str # 4. 定义 Node def generate_article(state: ArticleState):

AI 生成文章。

当前使用模拟数据，实际项目中可以替换成大模型调用。

topic = state["topic"] article = f""" # topic 这是一篇关于topic的文章。

本文将从背景、现状和未来发展三个方面进行分析。

 ## 一、背景 topic正在受到越来越多的关注。

 ## 二、现状随着技术不断发展，相关应用场景也在不断扩大。

 ## 三、未来发展未来，topic将拥有更多的发展机会。

print("========== 文章生成完成 ==========") print(article) return "article": article, "approval_status": "待审批", # 要么拒绝 要么通过 "approval_comment": "", "status": "等待人工审批", # 工作流的状态 def human_review(state: ArticleState):

人工审批节点。

interrupt() 暂停工作流， 等待管理员提交审批结果和审批意见。

print("========== 等待人工审批 ==========") # 暂停工作流，向外部返回待审批信息 # 执行到这里的时候 工作流不能继续 使用 interrupt 函数中断工作流 approval = interrupt( # 下面的信息要给到审核人员去看的 "message": "文章已经生成，请管理员审批。", "article": state["article"], "approval_status": "待审批", "options": ["同意", "拒绝"], # 恢复执行后，接收管理员传入的数据 result = approval["result"] comment = approval["comment"]

print("========== 收到审批结果 ==========") print("审批结果：", result) print("审批意见：", comment) if result == "同意":

return "approval_status": "已同意", "approval_comment": comment, "status": "审批通过", else:

return "approval_status": "已拒绝", "approval_comment": comment, "status": "审批拒绝", def publish_article(state: ArticleState):

发布文章节点。

实际项目中可以调用公众号或网站发布接口。

print("========== 发布文章 ==========") print(state["article"]) print(" 文章发布成功！") return "status": "已发布" def reject_article(state: ArticleState):

拒绝发布节点。

print("========== 文章审核未通过 ==========") print("拒绝原因：", state["approval_comment"]) return "status": "已驳回" # 5. 条件路由 def approval_router(state: ArticleState):

if state["approval_status"] == "已同意":

return "go_publish" return "go_reject" # 6. 构建工作流 builder = StateGraph(ArticleState) # 注册节点 builder.add_node("generate", generate_article) builder.add_node("review", human_review) builder.add_node("publish", publish_article) builder.add_node("reject", reject_article) # 固定边 builder.add_edge(START, "generate")

builder.add_edge("generate", "review") # 审批后的条件边 builder.add_conditional_edges( "review", approval_router, "go_publish": "publish", "go_reject": "reject" builder.add_edge("publish", END) builder.add_edge("reject", END) # 7. 主程序 def main():

print("========== AI 文章审批系统 ==========") # 每次操作都输入 thread_id 其实就是之前说的 会话 id # 恢复时必须使用启动时相同的 thread_id thread_id = input("请输入工作流 thread_id：").strip() if not thread_id:

print("thread_id 不能为空！") return # 配置会话的 id config = "configurable": "thread_id": thread_id # InMemorySaver with CompatiblePyMySQLSaver.from_conn_string(DB_URI) as checkpointer:

 # 初始化 MySQL 检查点表 如果数据库中没有数据表 就会自动创建 checkpointer.setup() # 编译工作流 graph = builder.compile(checkpointer=checkpointer) print(" 请选择操作：") print("1. 创建文章并启动审批") print("2. 恢复工作流并进行人工审批") print("3. 查看当前工作流状态") # 目的是记录操作日志 要做什么操作 choice = input(" 请输入操作编号：").strip() # 操作 1：创建文章并启动工作流 if choice == "1":

topic = input("请输入文章主题：").strip() if not topic:

print("文章主题不能为空！") return result = graph.invoke("topic": topic, config=config) print("========== 工作流执行结果 ==========") print(result) print(" 工作流已暂停，等待管理员审批。") # 操作 2：恢复工作流并进行人工审批 elif choice == "2":

 # 先检查当前工作流状态 snapshot = graph.get_state(config) if not snapshot.next:

print(" 当前工作流没有待恢复的任务！") return if snapshot.values.get("approval_status") != "待审批":

print(" 当前工作流不处于待审批状态！") print("当前状态：", snapshot.values.get("approval_status")) return print("========== 管理员审批 ==========") print("待审批文章：") print(snapshot.values.get("article", "")) print(" 请选择审批结果：") print("1. 同意") print("2. 拒绝") approval_choice = input(" 请输入审批编号：").strip() if approval_choice == "1":

approval_result = "同意" elif approval_choice == "2":

approval_result = "拒绝" else:

print("无效的审批编号！") return approval_comment = input(" 请输入审批意见：").strip() if not approval_comment:

print("审批意见不能为空！") return # 恢复工作流，将管理员输入传入 interrupt() result = graph.invoke( Command( resume="result": approval_result, "comment": approval_comment config=config, print("========== 审批完成 ==========") print("最终工作流状态：") print(result) # 操作 3：查看当前工作流状态 elif choice == "3":

snapshot = graph.get_state(config) print("========== 当前工作流状态 ==========") print("：") print(snapshot.values) print(" 下一步执行节点：") print(snapshot.next) print(" 审批状态：") print(snapshot.values.get("approval_status", "暂无")) print(" 工作流是否暂停：") print(bool(snapshot.next)) else:

print("无效的操作编号！") if __name__ == "__main__":

main()

## 3.2.4 中断恢复（人工审批）

就是工作流中断之后 如何从之前的成功的节点继续开始？中断有多种方式，一种是出现异常导致中断另外一种是业务需求需要暂时中断，比如说人工审批场景。此时可以将工作流的每个步骤都持久化到 mysql（这个操作叫做保存检查点[checkpointer]）。

Main.py from database import DB_URI, CompatiblePyMySQLSaver from workflow import builder from approval import approve_article # 1. 主程序 def main():

print("========== AI 文章审批系统 ==========") # 2. 获取 thread_id thread_id = input(" 请输入工作流 thread_id：").strip() if not thread_id:

print("thread_id 不能为空！") return config = "configurable": "thread_id": thread_id # 3. 创建 MySQL Checkpointer with CompatiblePyMySQLSaver.from_conn_string(DB_URI) as checkpointer:

 # 初始化检查点表 一共有四张表 checkpointer.setup() # 注意： 在数据表创建完了之后执行(在数据库连接工具中去执行) # ALTER TABLE checkpoint_writes ADD COLUMN created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6);

 # 增加一个时间字段 方便观察 # 编译工作流 graph = builder.compile(checkpointer=checkpointer) # 4. 操作菜单 print(" 请选择操作：") print("1. 创建文章并启动审批") print("2. 恢复工作流并进行人工审批") print("3. 查看当前工作流状态") choice = input(" 请输入操作编号：").strip() # 操作 1：创建文章 if choice == "1":

topic = input(" 请输入文章主题：").strip() if not topic:

print("文章主题不能为空！") return # 会在 checkpoint_writes 表中创建两条记录 分别对应两个检查点 # SELECT thread_id,task_id,idx,channel,created_at FROM checkpoint_writes where thread_id='1001'ORDER BY created_at;

result = graph.invoke("topic": topic, config=config) print("========== 工作流执行结果 ==========") print(result) print(" 工作流已暂停，等待管理员审批。") # 操作 2：人工审批 elif choice == "2":

approve_article(graph, config) # 操作 3：查询工作流状态 elif choice == "3":

snapshot = graph.get_state(config) print("========== 当前工作流状态 ==========") print("：") print(snapshot.values) print(" 下一步执行节点：") print(snapshot.next) print(" 审批状态：") print(snapshot.values.get("approval_status", "暂无")) print(" 工作流是否暂停：") print(bool(snapshot.next)) print(" 工作流整体状态：") print(snapshot.values.get("status", "暂无"))

else:

print("无效的操作编号！") # 5. 程序入口 if __name__ == "__main__":

main() database.py import pymysql from contextlib import contextmanager from typing import Generator from pymysql.cursors import DictCursor from langgraph.checkpoint.mysql import base as mysql_base from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver # 1. MySQL 配置 DB_URI = "mysql://root:1234@127.0.0.1:3306/langgraph_demo"

TARGET_COLLATION = "utf8mb4_unicode_ci" # 2. MySQL 8.4 排序规则兼容补丁 patched_select_sql = mysql_base.SELECT_SQL.replace( "channel VARCHAR(150) CHARACTER SET utf8mb4 PATH '$'", "channel VARCHAR(150) CHARACTER SET utf8mb4 " f"COLLATE TARGET_COLLATION PATH '$'" if patched_select_sql == mysql_base.SELECT_SQL:

raise RuntimeError( "没有找到需要修改的 SQL 片段，请检查 " "langgraph-checkpoint-mysql 版本。" # 3. 自定义 MySQL Checkpointer class CompatiblePyMySQLSaver(PyMySQLSaver):

兼容 MySQL 8.4 排序规则问题的 Checkpointer。

1. 修改查询 SQL，显式指定 COLLATE。

2. 设置 MySQL 会话排序规则。

def _select_sql(where: str) -> str:

return patched_select_sql.replace("WHERE", where) def from_conn_string( cls, conn_string: str ) -> Generator["CompatiblePyMySQLSaver", None, None]:

with pymysql.connect(

- cls.parse_conn_string(conn_string), autocommit=True ) as conn:

with conn.cursor(DictCursor) as cur:

cur.execute( f"SET SESSION collation_connection = " f"'TARGET_COLLATION'" yield cls(conn) # 注意： 在数据表创建完了之后执行 # ALTER TABLE checkpoint_writes ADD COLUMN created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6);

 # 增加一个时间字段 方便观察 approval.py from langgraph.types import Command def approve_article(graph, config):

人工审批文章。

graph：已经编译好的 LangGraph config：当前工作流的 thread_id # 1. 获取当前工作流状态 snapshot = graph.get_state(config) # 没有待执行节点，说明工作流未启动或已经结束 if not snapshot.next:

print(" 当前工作流没有待恢复的任务！") return # 检查是否处于待审批状态 if snapshot.values.get("approval_status") != "待审批":

print(" 当前工作流不处于待审批状态！") print("当前审批状态：", snapshot.values.get("approval_status")) return # 2. 展示待审批文章 print("========== 管理员审批 ==========") print(" 待审批文章：") print(snapshot.values.get("article", "")) print(" 请选择审批结果：") print("1. 同意") print("2. 拒绝") approval_choice = input(" 请输入审批编号：").strip() if approval_choice == "1":

approval_result = "同意" elif approval_choice == "2":

approval_result = "拒绝" else:

print("无效的审批编号！") return # 3. 获取审批意见 approval_comment = input(" 请输入审批意见：").strip() if not approval_comment:

print("审批意见不能为空！") return # 4. 恢复工作流 result = graph.invoke( # Command 是 LangGraph 提供的一个命令对象，用于控制工作流的执行行为。

 # 在这段代码中，它最重要的作用是：向之前被 interrupt() 暂停的工作流传递恢复数据，让工作流继续执行。

 # resume [/rɪˈzuːm/]：恢复被 interrupt() 暂停的工作流。

Command(resume="result": approval_result, "comment": approval_comment), config=config, print("========== 审批完成 ==========") print("最终工作流状态：") print(result) return result workflow.py from typing import TypedDict from langgraph.graph import StateGraph, START, END from langgraph.types import interrupt # 1. 定义工作流 State

class ArticleState(TypedDict, total=False):

 # 文章信息 topic: str article: str # 审批信息 approval_status: str approval_comment: str # 工作流状态 status: str # 2. 定义 Node def generate_article(state: ArticleState):

生成文章。

当前使用模拟数据，实际项目中可以替换为大模型调用。

topic = state["topic"] article = f""" # topic 这是一篇关于topic的文章。

本文将从背景、现状和未来发展三个方面进行分析。

 ## 一、背景 topic正在受到越来越多的关注。

 ## 二、现状随着技术不断发展，相关应用场景也在不断扩大。

 ## 三、未来发展未来，topic将拥有更多的发展机会。

print("========== 文章生成完成 ==========") print(article) # 这里返回结束出现了第三个检查先 就是对应 当前节点的检查点 return "article": article, "approval_status": "待审批", "approval_comment": "", "status": "等待人工审批", def human_review(state: ArticleState):

 # 重点：当人工审批通过之后 会找到这个节点 然后从 第 66 行开始执行 也就是 interrupt 之后人工审批节点。interrupt() 暂停工作流， 等待外部提交审批结果。

print("========== 等待人工审批 ==========") # checkpoint_writes 会增加一条数据 __interrupt__ # SELECT thread_id,task_id,idx,channel,type FROM checkpoint_writes where thread_id='1001'ORDER BY created_at;

approval = interrupt( "message": "文章已经生成，请管理员审批。", "article": state["article"], "approval_status": "待审批", "options": ["同意", "拒绝"], # 工作流恢复后，获取外部传入的审批结果 result = approval["result"] comment = approval["comment"] print("========== 收到审批结果 ==========") print("审批结果：", result) print("审批意见：", comment) if result == "同意":

return "approval_status": "已同意", "approval_comment": comment, "status": "审批通过", return "approval_status": "已拒绝", "approval_comment": comment, "status": "审批拒绝", def publish_article(state: ArticleState):

发布文章节点。

实际项目中可以调用公众号或网站发布接口。

print("========== 发布文章 ==========") print(state["article"]) print(" 文章发布成功！") return "status": "已发布" def reject_article(state: ArticleState):

拒绝发布节点。

print("========== 文章审核未通过 ==========") print("拒绝原因：", state["approval_comment"]) return "status": "已驳回" # 3. 条件路由 def approval_router(state: ArticleState):

if state["approval_status"] == "已同意":

return "go_publish" return "go_reject" # 4. 构建工作流 builder = StateGraph(ArticleState) # 注册节点 builder.add_node("generate", generate_article) builder.add_node("review", human_review) builder.add_node("publish", publish_article) builder.add_node("reject", reject_article) # 固定边 builder.add_edge(START, "generate")

builder.add_edge("generate", "review") # 条件边 builder.add_conditional_edges( "review", approval_router, "go_publish": "publish", "go_reject": "reject" builder.add_edge("publish", END) builder.add_edge("reject", END)

## 4 课堂作业

## 4.1 课堂练习

请基于已有代码，完成以下任务。

练习一：增加一种问题类型新增一种“规划问题”。

当用户询问“帮我制定一周学习计划”时，进入 planning 节点。

要求：

 定义一个新的节点函数。

 将节点注册到图中。

 修改分类逻辑。

 修改条件边的映射。

练习二：增加重试上限将最大重试次数设置为 2 次。

要求：

 使用 retry_count 记录次数。

 超过限制后停止重试。

 给出合理的失败提示或降级回答。

练习三：设计一个新的 Agent 流程任选一个场景：

 AI 客服  智能学习助手  文档问答  企业报销助手画出流程图，标记 State、Node、Edge，并说明每个节点负责什么。

## 4.2 总结

记住以下六点：

 LangGraph 用于组织和执行有状态的工作流。

 State 描述流程需要传递的数据。

 Node 负责执行具体任务。

 Edge 决定节点之间的执行关系。

 条件边实现分支，循环边实现重复执行。

 compile() 构建可执行图，invoke() 启动一次图执行。

最终目标：不仅能够看懂 LangGraph 代码，还能够根据业务需求独立设计工作流。

## 4.3 LangChain 与 LangGraph 的区别 （面试题）

对比 LangChain LangGraph 主要定位 AI 应用组件与集成,提供了很多工具给我们使用比如 rag中的各种切片工具，调用大模型的 ChatOpenAI 等有状态工作流与 Agent 执行典型用途 模型调用、工具、检索、Prompt 多步骤任务、条件路由、循环流程组织可通过代码或其他方式组合 通过节点和边显式定义图状态管理取决于所使用的组件和应用设计 通过 State 组织节点间的数据传递持续执行需要结合相应机制 支持结合 Checkpointer 等能力两者不是互相替代的关系，可以结合使用。

例如，LangChain 可以提供模型调用和检索组件，LangGraph 则负责安排它们在什么条件下执行。

5. LangChain 是什么（可以整理成面试题）？

可以将 LangChain 理解为构建大模型应用的一组组件和集成工具。

它可以帮助我们：

 调用 OpenAI、DeepSeek 等模型。

 组织 Prompt 和消息。

 调用工具与外部 API。

 接入检索器和向量数据库。

 构建 RAG 应用。

例如：

from langchain_openai import ChatOpenAI model = ChatOpenAI( model="你的模型名称", api_key="你的 API 密钥", base_url="你的模型服务地址", response = model.invoke("什么是人工智能？") print(response.content) 这段代码展示的是模型调用过程。

注意：这里使用 OpenAI 兼容接口作为示例，具体参数取决于模型服务提供商。

核心理解：LangChain 帮助我们构建 AI 应用的各个功能模块。

## 6 LangSmith（了解）

不是用来“做功能”的，而是用来“看你做得对不对”的 6.1 它到底是干嘛的？

你可以把它理解成：AI 系统的“监控 + 调试平台” 6.2 它解决什么问题？

当你用：

 LangChain  LangGraph  RAG  Agent 你一定会遇到问题：

 为什么这个回答是错的？

 是 Prompt 问题？还是检索问题？

 到底走了哪条流程？

 哪一步变差了？

LangSmith 专门解决这些问题

## 6.3 它能做什么

可以看到完整链路：

用户问题 → Prompt → LLM 调用 → 检索内容 → 最终答案就像： AI 版“调用链日志”

## 6.3.1 调试（Debug）

你可以看到：

 每一步输入是什么  每一步输出是什么  Prompt 长什么样  模型返回了啥哪一步错，一眼就知道

## 6.3.2 评估（Evaluation）

你可以：

 对比不同 Prompt 效果  批量测试问题  自动打分这个非常适合：做产品优化

## 6.4 结合刚刚那个案例（重点）

你的流程是：分类 → 检索 → 判断 → 改写 → 再检索 → 生成答案

## 6.4.1 没有 LangSmith

❌ 你只看到：print(answer) 完全不知道中间发生了什么

## 6.4.2 有 LangSmith

可以看到 [分类节点] 输入：用户问题输出：knowledge [检索节点] 返回：3 条文档 [质量检查] 结果：不合格 [改写问题] 新问题：xxx [再次检索] 返回：更好的内容 [最终生成] 整个流程透明化
