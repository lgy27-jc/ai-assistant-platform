# 大模型Agent_Skills

## 1 什么是 Agent Skill

## 1.1 从 LLM 到 Agent

普通大模型工作方式：用户问题 →模型回答→结束特点：一次性。

## 1.2 Agent

工作方式：用户目标 →任务拆解 →调用工具 → 执行流程→ 验证结果→完成任务就是工作流的方式去进行特点：持续完成工作。

## 1.3 Agent 遇到的新问题

当任务越来越复杂例如：“帮我开发一个用户管理模块” 需要做的事情有：

 分析需求  设计数据库  编写代码  测试  部署问题出现：

## 1.3.1 问题 1：AI 不会稳定执行流程

第一次：很好。

第二次：遗漏步骤。

第三次：换一种方式。

## 1.3.2 问题 2：Prompt 越来越复杂

以前：帮我写代码现在：你是一名高级工程师，请遵循公司的代码规范，先分析需求，再设计方案，必须考虑异常，必须写测试，必须... Prompt变成：“人工操作手册”。

## 1.4 Skill 出现

核心思想：不要每次告诉 AI 怎么做，而是给 AI 一套可复用的方法。

Skill就是：AI 完成某类任务的方法论，可以把 Skill 写好保存起来。

类比：员工入职。

没有Skill：新人：“帮我做代码审查” 不知道流程。

有 Skill给他：《代码审查 SOP》 SOP:[Standard Operating Procedure] 标准操作流程里面：

## 1 检查安全

## 2 检查规范

## 3 检查性能

## 4 输出报告

1.5 Skill 是什么？

一句话：Skill 是一个可以被 Agent 自动发现、调用和执行的能力模块。

包含 三个核心：能力描述+ 执行流程 +约束规则 (面试) 有些工程师会收集自己的能力库 就是积累Skills

## 2 Skill Demo

## 2.1 场景：自动代码审查

公司需求：希望 AI每天自动 Review代码。

要求：必须检查：

## 1 安全漏洞

## 2 代码质量

## 3 性能问题

输出：统一报告。

## 2.2 没有 Skill

用户：帮我Review这段代码代码：

defget_user(id):

sql="select*fromuserwhereid="+id returndb.execute(sql) AI可能，回答：

存在 SQL 注入风险建议使用参数化查询看起来正确。

但是问题，下一次可能遗漏：

 权限问题  性能问题  异常处理为什么？因为：AI没有固定流程。

## 2.3 创建 Code Review Skill

目录：

code-reviewer/ └── SKILL.md SKILL.md name: code-reviewer description:

Review source code for security, quality and performance issues. # Goal 系统化审查代码， 发现潜在问题， 输出 Review 报告。

 # Workflow

## 1 阅读代码

## 2 分析安全问题

## 3 分析质量问题

## 4 分析性能问题

## 5 输出报告

 # Constraints 必须：

- 标记严重等级

- 指出代码位置

- 给修改建议禁止：

- 只给评价

- 不说明原因

## 2.3.1 user_service.py

def get_user(id):

sql = "select * from user where id=" + id return db.execute(sql) def delete_user(id):

sql = f"delete from user where id=id" return db.execute(sql)

## 2.3.2 Skills/code-reviewer/Skill.md

name: code-reviewer description:

Review source code for security, quality and performance issues. # Goal 系统化审查代码， 发现潜在问题， 输出 Review 报告。

 # Workflow

## 1 阅读代码

## 2 分析安全问题

## 3 分析质量问题

## 4 分析性能问题

## 5 输出报告

 # Constraints 必须：

- 标记严重等级

- 指出代码位置

- 给修改建议禁止：

- 只给评价

- 不说明原因

## 2.3.3 Skills/sql-optimizer/Skill.md

name: sql-optimizer description:

用于分析 SQL 语句， 优化数据库查询性能。

 # Goal 优化 SQL 性能。

 # Workflow

## 1 分析 SQL 结构

## 2 查找性能问题

## 3 给出优化方案

 # Constraints 必须：

- 说明原因

- 给优化建议

## 2.3.4 Skills/test-generator/Skill.md

name: test-generator description:

用于根据代码生成单元测试。

 # Goal 生成高质量测试代码。

 # Workflow

## 1 分析代码逻辑

## 2 找出边界情况

## 3 设计测试案例

## 4 输出测试代码

 # Constraints 必须覆盖：

- 正常情况

- 异常情况

- 边界情况

## 2.3.5 skill_registry.py

import os import yaml # Skill 存放目录 # 每一个 Skill 都是一个独立目录，例如：

 # skills/ # ├── code-reviewer/ # │ └── SKILL.md # ├── test-generator/ # └── SKILL.md # r"D:\项目阶段-skills_service.py" SKILL_PATH = r"D:\项目阶段-skills" def load_all_skills():

加载所有 Skill 信息功能：

## 1 扫描 skills 目录

## 2 找到每个 Skill 的 SKILL.md 文件

## 3 解析 SKILL.md 顶部的 Frontmatter 信息

## 4 提取 Skill 名称、描述、文件路径

返回： skills 列表示例返回：

"name": "code-reviewer", "description": "用于代码审查", "path": "skills/code-reviewer/SKILL.md" "name": "sql-optimizer", "description": "用于分析 SQL 语句，优化数据库查询性能。", "path": "skills/sql-optimizer/SKILL.md" # 保存所有 Skill 信息 skills = [] # 遍历 skills 目录下的所有文件夹 # 例如：

 # skills/ # code-reviewer/ # test-generator/ for folder in os.listdir(SKILL_PATH):

 # 拼接 SKILL.md 完整路径 # 例如： skills/code-reviewer/SKILL.md skill_file = os.path.join(SKILL_PATH, folder, "SKILL.md") # 判断当前目录是否存在 SKILL.md # 有些目录可能不是 Skill 目录，需要过滤 if os.path.exists(skill_file):

 # 读取 SKILL.md 全部内容 # SKILL.md 结构：

 # name: xxx # description: xxx # Workflow... with open(skill_file, encoding="utf-8") as f:

content = f.read() # 提取 Frontmatter 部分 # SKILL.md 前面的：

 # name:

 # description:

 # 是 YAML格式的元数据 # split("---")[1] # 获取两个---之间的内容 frontmatter = content.split("---")[1] # 使用 yaml 解析 Frontmatter # 将：

 # name: code-reviewer # description: xxx # 转换成 Python 字典：

 # "name":"code-reviewer", # "description":"xxx" data = yaml.safe_load(frontmatter) # 保存 Skill 基本信息 # 注意： 这里暂时只保存 Skill 元数据 # 不加载完整 Skill 内容 # 这是 Agent Skill 的核心思想： 先发现 Skill # 再按需加载详细内容 skills.append( "name": data["name"], "description": data["description"], "path": skill_file, # 返回所有可用 Skill return skills

def build_skill_description(skills):

将 Skill 列表转换成给 LLM 看的描述文本作用：Skill Router 需要知道： 当前系统有哪些 Skill。

例如：

code-reviewer: 检查代码安全和质量 test-generator: 生成单元测试这些信息会发送给 LLM， 用于判断应该选择哪个 Skill。

参数： skills: load_all_skills()返回的 Skill 列表返回： 格式化后的 Skill 描述文本 # 保存最终生成的 Skill 说明 result = "" # 遍历所有 Skill for skill in skills:

 # 拼接 Skill 信息 # 最终格式：

 # Skill 名称: code-reviewer # 说明: 用于代码审查 result += f""" Skill 名称:

skill['name'] 说明:

skill['description'] # 返回所有 Skill 描述 return result

## 2.3.6 main.py

import os import json from langchain_openai import ChatOpenAI from langchain_core.messages import SystemMessage, HumanMessage from skill_registry import load_all_skills, build_skill_description # 初始化模型 llm = ChatOpenAI( model="deepseek-chat", api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_API_BASE"),

temperature=0.3, # 加载 Skill 列表 skills = load_all_skills() # 将这些 Skill 的信息 再一次组装 给到 大模型 skill_info = build_skill_description(skills) # 用户任务 user_task = """ 帮我检查一下这个用户查询代码有没有问题 # 第一阶段 # Skill 选择 router_prompt = f""" 你是 Skill Router。根据用户任务选择最合适 Skill。

可用 Skill:

skill_info 用户任务:

user_task 只返回 JSON：

"skill_name":"", "reason":"" router_result = llm.invoke([SystemMessage(content=router_prompt)]) choice = json.loads(router_result.content) selected_skill = choice["skill_name"] print("选择 Skill:", selected_skill) # 第二阶段 # 加载 Skill skill = None for item in skills:

if item["name"] == selected_skill:

with open(item["path"], encoding="utf-8") as f:

skill = f.read() break # 第三阶段 # 执行 Skill # 这里写的是绝对路径 原因是 为了 debug 的时候不出错 如果不用 debug 就可以写相对路径 code_path = r"D:\项目阶段-skills_service.py" with open(code_path, encoding="utf-8") as f:

code = f.read() execution_prompt = f""" 你是一个 Agent。

请按照 Skill 执行任务。

Skill:

skill 用户任务:

user_task 代码:

code 输出最终报告。

result = llm.invoke([SystemMessage(content=execution_prompt)]) print("==========结果==========") print(result.content)

## 2.3.7 运行结果

选择 Skill:code-reviewer ==========结果========== # 代码审查报告 ## 审查范围

- `get_user(id)`

- `delete_user(id)` ## 问题清单 ### 严重（Critical） ####1. SQL 注入漏洞 —— `get_user`

- 位置**：`get_user` 第 2 行 ```python sql= "select* from userwhere id=" +id

- 原因**：`id` 通过字符串拼接直接进入 SQL 语句。若 `id` 来自用户输入（如 `1or 1=1`、`1;drop table user--`），攻击者可读取、篡改甚至删除任意数据。这是最典型的注入点。

- 建议**：使用参数化查询（预编译），让数据库驱动负责转义：

```python def get_user(id):

sql="select *fromuser where id= %s" return db.execute(sql,(id,))

- > 占位符按驱动调整：MySQL 用 `%s`，SQLite 用 `?`，PostgreSQL 用 `%s`。

 ####2. SQL 注入漏洞 —— `delete_user`

- 位置**：`delete_user` 第 2 行 ```python sql= f"deletefromuser where id=id"

- 原因**：f-string 拼接同样存在注入风险。删除语句被注入后果更严重，可能造成**全表删除**（如 `id ="1or 1=1"`）。

- 建议**：同样改为参数化查询：

```python def delete_user(id):

sql="delete fromuserwhere id =%s" return db.execute(sql,(id,)) ### 高（High） ####3. 缺少输入校验与类型约束

- 位置**：两个函数均未校验 `id`

- 原因**：`id` 未做类型/范围检查，非整数、空值、超长字符串都会直接进入 SQL。即使参数化后，也应在入口处拒绝非法输入。

- 建议**：

```python if not isinstance(id, int) orid <=0:

raise ValueError("invalid id") ####4. 删除操作缺少权限与确认机制

- 位置**：`delete_user`

- 原因**：删除是破坏性操作，代码中没有任何鉴权、软删除或审计记录，误删/越权删除无法追溯。

- 建议**：加入调用方鉴权；考虑软删除（`is_deleted` 标记）或记录操作日志。

 ### 中（Medium） ####5. `select*` 返回全部字段

- 位置**：`get_user` 第 2 行

- 原因**：`select *` 会带出密码哈希、手机号等敏感字段，且表结构变更时接口行为不稳定。

- 建议**：显式列出所需字段，如 `selectid, name, email fromuserwhere id =%s`。

 ####6. 缺少异常处理

- 位置**：两个函数

- 原因**：`db.execute` 抛出的数据库异常会直接向上冒泡，可能泄露 SQL 细节或导致调用方崩溃。

- 建议**：捕获并转换为业务异常，同时记录日志，避免把原始 SQL 暴露给上层。

 ### 低（Low） ####7. 命名与可读性

- 位置**：参数名 `id`

- 原因**：`id` 是 Python 内置函数名，作为参数名会遮蔽内置 `id()`，降低可读性并可能引入隐患。

- 建议**：改为 `user_id`。

 ####8. 缺少返回类型与文档

- 位置**：两个函数

- 原因**：无类型注解、无 docstring，调用方难以判断返回值语义（单条？列表？受影响行数？）。

- 建议**：补充类型注解与简短说明。

 ## 修改后参考实现 ```python defget_user(user_id: int):

"""按 id 查询用户，返回单条记录或 None。""" ifnot isinstance(user_id, int) or user_id <=0:

raise ValueError("invalid user_id") sql="select id, name,email fromuser where id =%s" return db.execute(sql,(user_id,)) defdelete_user(user_id: int):

"""按 id 删除用户，返回受影响行数。""" ifnot isinstance(user_id, int) or user_id <=0:

raise ValueError("invalid user_id") sql="delete from userwhere id= %s" return db.execute(sql,(user_id,)) ## 结论

- 等级 | 数量 | 关键问题 |

- 严重 | 2| 两处 SQL 注入 |

- 高 | 2| 无输入校验、删除无鉴权/审计 |

- 中 | 2| `select*`、无异常处理 |

- 低 | 2| 命名、缺文档 |

- 核心结论**：该代码存在**两处可直接利用的 SQL 注入漏洞**，属于必须立即修复的安全缺陷。请优先将字符串拼接改为参数化查询，再补充输入校验与删除操作的鉴权/审计。

## 2.4 使用 Skill

用户：帮我 Review这段代码 Agent：

第一步：识别，这是代码审查任务第二步：匹配 code-reviewer Skill 第三步：加载 Workflow Constraints 第四步：执行。

输出：

代码审查报告

## 1 安全问题

Critical SQL Injection 建议使用参数化查询

## 2 质量问题

缺少输入校验

## 3 性能问题

暂无

## 3 Demo 总结

Skill带来的变化：

没有 Skill 有 Skill 流程 随机 固定经验 依赖 Prompt 沉淀 Skill 输出 不稳定 标准化复用 低 高核心：Skill 不是让 AI 更聪明，而是让 AI 更可靠。

## 4 Agent 如何调用 Skill

## 4.1 调用流程

完整过程：

用户请求→任务识别→判断是否需要 Skill→Skill匹配→加载Skill→执行Workflow→返回结果

## 4.2 Skill 发现机制

Agent看到，用户：帮我检查代码安全问题分析关键词：

 检查  代码  安全匹配：security-reviewSkill 4.3 为什么不会加载所有 Skill？

假设企业有：1000个 Skill。

如果全部加载：成本巨大。

所以采用：渐进式加载。

流程：先加载 Skill名称和描述→发现匹配→加载详细内容优势：

 节省 Token  提升效率  支持大量 Skill

## 5 Skill 内部结构

一个完整 Skill：

my-skill/ ├──SKILL.md ├──scripts/ 存放真正执行的程序，现成的的课执行程序 ├──references/ Skill执行时需要参考的知识，比如，公司代码规范：coding-standard.md └──assets/ 存放资源文件 例如 报告模板：review-template.md

## 5.1 SKILL.md

核心文件。

结构：

name:

description:

 #Goal 目标 #Workflow 流程 #Constraints 约束

## 5.2 Frontmatter

前置元数据，简单理解就是 写在文件最顶部，用来描述这个文件“基本信息”的一段配置数据。

例如：

name: code-reviewer description:

Review code quality and security. 作用：name Skill身份。

description 决定：什么时候调用。

## 5.3 Workflow

Workflow是 Skill灵魂。

优秀Workflow：

不是：帮用户完成任务而是：

## 1 收集输入

## 2 分析问题

## 3 执行步骤

## 4 验证结果

## 5 输出结果

## 6 如何设计一个优秀 Skill

## 6.1 原则 1：单一职责

错误：万能开发助手 Skill 正确：

代码审查 Skill 测试生成 Skill 需求分析 Skill

## 6.2 原则 2：明确触发条件

差：帮助处理代码好：

用于审查代码安全问题， 检查漏洞和质量风险

## 6.3 原则 3：流程必须可执行

差：做好代码审查好：

1.扫描安全问题 2.检查规范 3.分析性能 4.生成报告

## 7 总结

为什么需要Skill：AI 缺少稳定做事流程。

Skill是什么：AI 的可复用工作方法。

Skill 核心组成 （面试）：

Description 能力描述 Workflow 工作流程 Constraints 约束规则优秀Skill：让 AI 像一个经过培训的员工。

## 8 课堂作业：设计一个企业级需求分析 Skill

## 8.1 作业背景

你是一名 AIAgent 架构师。

某公司希望使用 Agent 自动完成产品需求分析工作。

过去：产品经理提交需求后，需要人工整理：

 用户是谁  要解决什么问题  需要哪些功能  如何设计业务流程  有哪些风险现在希望设计一个：Requirement Analysis Skill（需求分析 Skill） 让 Agent 自动完成需求分析。

## 8.2 用户输入

用户可能输入：

例如：我要开发一个校园二手交易平台或者：我要开发一个在线医疗预约系统或者：我要开发一个企业内部知识库系统

## 8.3 Skill 目标

设计一个 Skill，使 Agent 能够：

根据用户需求：自动生成结构化需求分析报告。

## 8.4 输出要求

Agent必须输出：

## 8.4.1 项目概述

包括：

 项目目标  解决的问题  目标用户

## 8.4.2 用户角色分析

例如：

角色 描述 核心需求学生 发布商品 方便交易管理员 管理平台 维护秩序

## 8.4.3 核心功能分析

例如：

用户系统商品管理订单系统支付系统评价系统要求说明：

 功能名称  功能说明  优先级

## 8.4.4 业务流程设计

例如：

用户注册浏览商品提交订单支付评价

## 8.4.5 非功能需求

分析，包括：

 性能  安全  可用性  扩展性

## 8.4.6 风险分析

例如：

风险 影响 建议用户数据泄露 高 增加权限控制并发不足 中 增加缓存

## 8.4.7 技术建议

包括：

 前端方案  后端方案  数据库建议  AI能力建议

## 8.5 Skill 设计要求

需要创建：

目录：

requirement-analysis/ ├── SKILL.md ├── references/ │ └── requirement-template.md └── assets/ └── report-template.md

## 8.6 SKILL.md 要求

必须包含：

## 8.6.1 Frontmatter

填写：

name:

description:

要求：

description必须说明：

 Skill用途  适用场景  触发条件

## 8.6.2 Goal

说明：这个 Skill解决什么问题。

例如：

帮助产品经理分析用户需求， 生成结构化需求分析报告。

## 8.6.3 Workflow

必须设计不少于 5个步骤。

例如：

Step1:

理解用户需求 Step2:

识别目标用户 Step3:

拆解业务功能 Step4:

分析业务流程 Step5:

生成需求报告

## 8.6.4 Constraints

必须设计约束。

例如：

必须：

- 输出结构化报告

- 明确用户角色

- 给出风险分析禁止：

- 直接开始写代码

- 缺少业务分析

- 输出空泛建议

## 8.7 references 设计任务

创建：references/requirement-template.md 内容：

定义需求分析标准。

例如：

需求分析必须包含：

## 1 用户角色

## 2 功能列表

## 3 业务流程

## 4 风险分析

## 5 技术建议

目的理解：references 用于给 Skill 提供专业知识。

## 8.8 assets 设计任务

创建：assets/report-template.md 定义输出格式。

例如：

 # 需求分析报告 ## 项目概述 ## 用户角色 ## 核心功能 ## 业务流程 ## 风险分析 ## 技术建议目的理解：assets 用于规范输出结果。

## 8.9 Agent 测试任务

完成 Skill后使用以下三个需求测试：

## 8.9.1 测试 1

输入：我要开发一个大学生社交平台检查：是否输出：

 学生用户  内容发布  社交关系

## 8.9.2 测试 2

输入：我要开发一个企业 AI知识库检查是否输出：

 企业员工  知识管理  权限控制

## 8.9.3 测试 3

输入：我要开发一个生鲜电商平台检查是否输出：

 用户  商家  配送  库存
