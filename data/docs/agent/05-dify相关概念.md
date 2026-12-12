# dify相关概念

## 1 课程目标

- 企业知识库

- 理解文档切片

- 理解Agent 是什么

- 理解召回相关概念，如召回率

## 2 Dify 基础介绍

2.1 先思考一个问题：我们为什么需要 Dify？

在正式认识 Dify 之前，我们先思考一个问题。

现在大家应该都用过 ChatGPT、DeepSeek、豆包、通义千问这些 AI 产品 (LLM)。

我们可以直接对 AI 说：“帮我写一篇小红书文案。”AI 就可以帮我们生成一篇文章。

我们还可以说：“帮我总结一下这份 PDF。”AI 也可以完成。

甚至我们可以让 AI：“帮我分析一下这份销售数据。”它也可以进行分析。

所以很多人会产生一个疑问：既然 ChatGPT 已经这么强了，那为什么还需要 Dify？

这个问题非常重要。

因为：ChatGPT 是一个已经做好的 AI 产品，而 Dify 更像是一个让我们自己搭建 AI 应用的平台。

这就是我们理解 Dify 的第一个关键点。

3. Dify 到底是什么？

Dify 是一个帮助我们快速开发 AI 应用的平台,有点像扣子（coze）,他们都属于低代码平台，只需要写少量的代码或者不写代码。

3.1 什么叫 AI？

这里的 AI，主要指我们现在非常熟悉的大语言模型。

比如：

 GPT  Claude  Gemini  DeepSeek 这些模型本质上都是 AI 的“大脑”。

它们拥有很强的：

理解能力 文字生成能力 推理能力 总结能力但是大家注意：一个大语言模型，本身并不等于一个完整的 AI 应用。

## 3.2 大模型 ≠ AI 应用

我们举一个非常简单的例子。假设我们有一个 GPT 模型。

它就像一个非常聪明的人。你问它：“什么是劳动合同？” 它可以回答你。你问：“帮我写一份劳动合同。” 它也可以回答你。

但是如果我们想做一个真正给企业员工使用的：“企业劳动合同智能助手” 那么事情就没这么简单了。

我们可能希望这个 AI 应用：

## 1 只回答劳动合同相关的问题，其他的一概不回答 （进行限制约束）

## 2 能够读取公司的规章制度，查询公司的知识库

## 3 能够读取公司的劳动合同模板 （知识库）

## 4 能够根据公司的内部制度回答问题

## 5 不知道的问题不要胡乱回答 会出现幻觉 概率分布的问题

## 6 用户上传合同以后能够进行分析

## 7 能够根据固定格式生成结果

## 8 能够把结果保存下来

## 9 能够通过网页或者 API 给其他系统调用

这个时候，我们就不能只靠一个“大模型”。我们需要在大模型的基础上，再增加很多东西。

而：Dify 就是帮助我们把这些东西组合起来，最终形成一个真正可以使用的 AI 应用。

3.3 Dify 可以理解成什么？

把大模型想象成一个“发动机”。发动机本身非常重要。

但是：只有发动机，我们能直接开车吗？不能。

我们还需要：

 车身  方向盘  刹车  变速箱最后才能组成一辆真正可以开的汽车。

在 AI 世界里也是一样。大模型就像：发动机。

而 Dify 更像是：帮助我们快速组装 AI 汽车的一套平台。我们不需要从发动机开始自己造。

而是可以直接把：大模型(llm) 充当大脑角色 + 知识库(企业自己的私有数据存储库) + 提示词（prompt） + 工作流（工作流程的编排，先做什么后做什么） + 工具(最常见的就是函数) + API（接口） 这些东西组合起来。最终形成一个可以真正给用户使用的 AI 应用。

## 4 Dify 安装

wsl 子系统要安装好---->桌面版本的docker---->配置国内镜像 "builder":

"gc":

"defaultKeepStorage":"20GB", "enabled":true "experimental":false, "registry-mirrors":[ "http://hub-mirror.c.163.com", "https://mirrors.tuna.tsinghua.edu.cn", "http://mirrors.sohu.com", "https://ustc-edu-cn.mirror.aliyuncs.com", "https://ccr.ccs.tencentyun.com", "https://docker.m.daocloud.io", "https://docker.awsl9527.cn"

## 4.1 docker compose up -d

可以批量管理镜像和容器，需要文件 docker-compose.yaml 之前使用 docker run --name 名字 -p 端口:端口 -d 镜像 ，可以一次启动一个容器现在我们使用 docker compose up -d 这种方式可以一起启动多个容器，这些容器肯定需要名字、端口、镜像等信息，这些信息使用文件 docker-compose.yaml 存储了。所以 使用 Docker compose up-d 的时候 必须要使用 docker-compose.yaml 下载dify 的项目，使用稳定版本。

下载F:-1.10.0 解压到F 盘 之后 在docker 的命令切面切换到docker 中（F:-1.10.0>）--->复制 Dify 平台要启动需要 一些docker 容器支持 比如：

 redis:image:redis:6-alpine 需要redis 服务器  nginx:image:nginx:latest nginx 反向代理服务  pgvector: image:pgvector/pgvector:pg16 pgvector 是 PostgreSQL 的一个开源扩展，用于在数据库中直接存储和查询向量数据，核心用途是为 AI 应用提供向量相似性搜索能力 可以把文本、图片等内容转换成向量之后存储  chroma: image:ghcr.io/chroma-core/chroma:0.5.20 这也是一个向量数据库  minio:container_name:milvus-minio ： 对象存储服务，可以图片、音频、视频等，还有一种是

 第三方提供的付费的服务 比如 阿里云的 oss 复制 .env.example 改名为 .env ---->切换到 docker 中执行 dockercomposeup-d 之后还要修改一个文件，否则可能运行出问题 F:-1.10.0 特别注意：

- 下载的过程很长，可能半个小时

- 下载完毕之后 会自动启动容器

- 有同学的电脑 可能启动不了，那是硬件问题， 可以使用 组员的（让他帮你开个账号就可以直接使用了）

## 5 访问 dify 界面

项目启动之后直接在浏览器访问 http://localhost/apps

- 需要登录密码之类的 要注册登录一下。

- 配置自己的模型

## 5.1 添加成员

如果你的电脑跑不起来 没关系 不要去折腾硬件， 直接访问组员的就行，如果没人给你访问那就是你关系不到位。

## 6 创建一个简单的应用

- temperature ：控制大模型生成内容的发散程度，越大越发散。

发散程度越高 回答的内容越发散，比如可以回答天马行空的内容，适合创作。

temperature 越低回答就越保守，适合需要严谨的场景（法律、金融、医疗）

- 重复惩罚： 控制模型生成内容的重复累赘的程度，值越大重复越少

- 联网搜索： 调用大模型的时候 大模型内部会去通过网络查询实时资料

## 6.1.1 发布应用

发布成 api 模式 可以提供接口给到 用户是使用了,发布成功之后就是如下的界面访问的地址（接口）： http://localhost/v1/chat-messages

## 6.1.2 获取 api_key

我的 apikey: app-QwnPQMAofYUfv3LV8A9Fur8X

## 6.1.3 代码访问请求

可以使用代码来发起请求，接下来的代码 知道我标注成红色即可 /项目阶段/rag/00_demo.py # pip install requests import requests import json # 1. 配置你的接口地址和 API Key url = "http://localhost/v1/chat-messages" api_key = "app-dMEC02t7wvgd1wfSlG12WPQA" # 替换成你真实的 API Key # 2. 设置请求头 headers = "Authorization": f"Bearer api_key", "Content-Type": "application/json"

 # 3. 构造请求体 (Payload) payload = "inputs": , "query": "What are the specs of the iPhone 13 Pro Max?", "response_mode": "streaming", # 流式输出 "conversation_id": "", "user": "abc-123", "files": [ "type": "image", "transfer_method": "remote_url", "url": "https://cloud.dify.ai/logo/logo-site.png", print("开始请求 Dify 接口...")

 # 4. 发起 POST 请求，注意 stream=True try:

response = requests.post(url, headers=headers, json=payload, stream=True) # 检查 HTTP 状态码 if response.status_code != 200:

print(f"请求失败，状态码: response.status_code") print(response.text) else:

 # 5. 逐行处理流式返回的数据 (SSE 格式) for line in response.iter_lines():

if line:

decoded_line = line.decode("utf-8") # 过滤掉服务端发来的心跳包 if decoded_line.startswith("event: ping"):

continue # 解析 data: 后面的 JSON 数据 if decoded_line.startswith("data: "):

data_str = decoded_line[6:] # 去掉 "data: " 前缀 try:

data_json = json.loads(data_str) # 捕捉最终输出的文本块 (event 为 message) if data_json.get("event") == "message":

answer_chunk = data_json.get("answer", "") # print 后面加 end="" 和 flush=True 实现打字机效果 print(answer_chunk, end="", flush=True) except json.JSONDecodeError:

pass # 忽略无法解析的 JSON 数据 print("[接收完毕]") except Exception as e:

print(f"发生异常: e")

## 6.2 企业知识库

一句话定义：把企业散落在各处（文档、数据库、聊天记录）的“死数据”，变成 AI 能随时调用的“活知识”。

通俗理解：就像给公司建了一个“超级大脑图书馆”。这个图书馆里不仅有书（Word/PDF），还有报表（Excel）、聊天记录（飞书/钉钉）。AI 不是把书背下来，而是建立了索引目录——当你有问题时，AI 先去查目录，找到对应的几本书， 翻到相关页，再结合自己的理解回答你。

核心价值：防止 AI 瞎编（幻觉），确保回答有据可依（引用来源）

## 7 在 dify 中搭建本地知识库

## 7.1 第一步：导入需要的文档

## 7.2 第二步：选择父子分段

## 7.3 第三步：选择 embeding 模型

注意 要选择下面四个中的其中一个，第一个可能出错

## 7.4 第四步：选择检索方式 （选择混合检索）

## 8 在 dify 中搭建应用

## 8.1 自定义工具

可以在工具中调用接口 "openapi": "3.1.0", "info":

"title": "教育平台课程查询 API", "description": "直接调用 mbz-edu.cn 教育平台，获取前台课程列表。", "version": "1.0.0" "servers": [ "url": "https://www.mbz-edu.cn/eduservice", "description": "第三方教育平台" "paths":

"/coursefront/getFrontCourseList/1/12/undefined":

"post":

"tags": [ "课程查询" "summary": "获取前台课程列表", "description": "根据课程分类查询教育平台前台课程列表。", "operationId": "get_front_course_list", "requestBody":

"required": true, "content":

"application/json":

"schema":

"$ref": "#/components/schemas/FrontCourseListRequest" "example":

"subjectId": "", "subjectParentId": "1934275035996008450" "responses":

"200":

"description": "查询成功", "content":

"application/json":

"schema":

"type": "object", "additionalProperties": true "400":

"description": "请求参数错误" "401":

"description": "未授权" "500":

"description": "服务器内部错误" "components":

"schemas":

"FrontCourseListRequest":

"type": "object", "properties":

"subjectId":

"type": "string", "description": "课程分类 ID，默认空字符串", "default": "" "subjectParentId":

"type": "string", "description": "课程父级分类 ID", "default": "1934275035996008450" "required": [ "subjectParentId"

## 8.2 开始节点

## 8.3 条件分支节点

## 8.4 知识库检索节点

## 8.5 http 请求节点

## 8.6 工具节点

## 8.7 代码执行节点（在 http 请求之后）

import json import re import html def clean_html(raw):

if raw is None:

return "" if isinstance(raw, (dict, list)):

raw = json.dumps(raw, ensure_ascii=False) else:

raw = str(raw) raw = re.sub(r'<br*/?>', '', raw, flags=re.I) raw = re.sub( r'</*(p|div|h[1-6]|li)*>', raw, flags=re.I raw = re.sub(r'<[^>]*>', '', raw) raw = html.unescape(raw) raw = raw.replace('0', ' ') lines = [ line.strip() for line in raw.splitlines() if line.strip() return ''.join(lines) def main(arg1) -> dict:

 # 解析外层参数 if isinstance(arg1, dict):

data = arg1.get("arg1", arg1) else:

data = arg1 if isinstance(data, str):

data = json.loads(data) items = data.get("data", ).get("items", []) result = [] for item in items:

if not isinstance(item, dict):

continue title = str(item.get("title") or "") description = clean_html(item.get("description")) result.append( "title": title, "content": description, "metadata":

return "result": result

## 8.8 代码执行节点（在工具节点之后）

import json def main(arg1) -> dict:

data = arg1.get("arg1", arg1) if isinstance(arg1, dict) else arg1 if isinstance(data, str):

data = json.loads(data) if isinstance(data, list):

data = data[0] if data else response_data = data.get("data", ) items = response_data.get("items", []) if isinstance(response_data, dict) else [] result = [] for item in items:

if not isinstance(item, dict):

continue result.append( "content": ( "课程名称：" + str(item.get("title") or "") + " 课程介绍：" + str(item.get("description") or "") "metadata":

return "result": result https://www.mbz-edu.cn/eduservice/coursefront/getFrontCourseList/1/12/undefined POST subjectId:"",subjectParentId:"1934275035996008450"

## 9 文档切片（Document Chunking）

一句话定义：把一本厚厚的书，拆成一张张“便利贴”，方便 AI 快速查找。

为什么要切片？因为 AI 的“工作记忆”（上下文窗口）有限，且不适合一次性读完整本书。你问“公司请假流程”， AI 不需要知道公司食堂在哪，所以需要先把文档拆成小段落。

切片的“艺术”：

切太短（如按句切）：丢失上下文。例如“因为下雨”和“所以取消”，分开看就莫名其妙。

切太长（如按章切）：检索精度低，返回的片段包含大量噪声，浪费 AI 算力。

最佳实践：按语义完整性切（如按段落或标题），并且让片段之间有重叠（如片段1 是1-10 句，片段2 是8-18 句），防止边界信息丢失。

这个截图是 Dify 知识库（Knowledge Base）创建时的「分段设置」。它的作用是：把你上传的文档切成很多小块（Chunk），方便后面的向量检索（Embedding）和大模型问答。

简单理解：原始文档 → 分段 → 每段生成向量（后面会学习） → 用户提问 → 找最相关的段（召回） → LLM 做润色--> 回答给用户如果分段设置不好，会导致：

 找不到答案（召回失败）  找到错误上下文  回答不完整

## 9.1.1 分段模式 （切片的模式）

通用：通用文本分块模式，检索（搜索过程） 和 召回(要查询的内容) 的块是相同的意思：上传文档后，Dify 按照规则切割文本。

例如论文：

## 3.1 GPU 模型迁移至 NPU 的操作步骤

## 1 确保模型在 CPU 上运行正常

## 2 获取模型在 GPU 上的性能基线

## 3 修改模型代码

可能切成：

Chunk-1:

## 3.1 GPU 模型迁移至 NPU 的操作步骤

Chunk-2:

## 1 确保模型在 CPU 上运行正常

Chunk-3:

## 2 获取模型在 GPU 上的性能基线

以后用户问：GPU 模型如何迁移到 NPU？

Dify 搜索这些Chunk，然后交给大模型。

## 9.1.2 分段标识符

截图：

这个非常重要。

它表示：按照什么符号优先切割文本。

代表：换行符。

例如：原文：

第一章 系统架构

## 1.1 微服务设计

采用 Spring Cloud 架构

## 1.2 数据库设计

采用 MySQL 按照换行切：

Chunk1:

第一章 系统架构 Chunk2:

## 1.1 微服务设计

Chunk3:

采用 Spring Cloud 架构常见设置：

标识符 含义 适合换行 普通文档空行 论文、技术文档 。句号 短文本 ### Markdown 标题 技术文章对于你的情况（AI 课程、架构师论文、技术资料）：

更推荐：

因为技术文档一般：

章节标题正文小节标题正文这样上下文更完整。

## 9.1.3 分段最大长度

截图：1024 characters 意思：每个Chunk 最多多少字符。

## 9.1.4 太小的问题

比如：200 字符可能：

Chunk1:

## 3.1 GPU 模型迁移步骤

没有正文。

AI 不知道："步骤是什么" 导致回答：根据资料，没有找到相关内容

## 9.1.5 太大的问题

比如：5000 字符一个Chunk 里面：

第一章第二章第三章第四章搜索时：关键词命中了，但是带了一堆无关内容。

影响：检索准确率下降 、Token 浪费

## 9.1.6 分段重叠长度

截图：50 characters 这个叫：ChunkOverlap 作用：防止切割的时候把一句话拆开。

例如，原文：Spring Cloud 是一套微服务治理框架，主要用于服务注册发现、配置管理、服务调用。

如果切：

Chunk1:

Spring Cloud 是一套微服务治理框架， 主要用于服务注册发现 Chunk2:

配置管理、服务调用问题：Chunk2 不知道，谁的配置管理？

于是增加重叠：50 字符。

变成：

Chunk1：Spring Cloud 是一套微服务治理框架，主要用于服务注册发现 Chunk2：主要用于服务注册发现、配置管理、服务调用两个块共享部分内容。

推荐：

文档 Overlap 普通文章 50 技术文档 100~200 论文 100 代码 200

## 9.2 文本预处理规则

## 9.2.1 替换掉连续的空格、换行符和制表符

截图：✅开启作用：清理格式。

例如原文：Spring Cloud 是一套框架变成：

Spring Cloud 是一套框架建议开启。

## 9.2.2 删除所有 URL 和电子邮件地址

截图：关闭。作用：删除：

https://github.com/xxx test@qq.com 什么时候开？

如果你的资料：

 产品手册  网页内容  爬虫数据可以开。

如果你的资料：API 文档 、GitHub 教程 、软件安装文档 不要开。你的 AI 技术资料：建议关闭。

## 9.2.3 摘要自动生成

作用：Dify 会给每个Chunk 生成摘要。

例如：原文：

Spring Boot 启动流程包括：

初始化容器， 加载 Bean， 执行后置处理器... 自动生成：

摘要：

介绍 Spring Boot 启动生命周期优点：搜索更容易。

缺点：

 增加 Embedding 成本  增加处理时间什么时候开？

适合： 长文章、 企业知识库、法律文件不太适合：课程资料、技术文档你的情况：建议关闭。

## 9.2.4 使用 Q&A 分段

这个是特殊模式。

普通：

问题搜索知识块回答 Q&A 模式：你的文档必须类似：

Q:什么是 Spring Cloud?

A:Spring Cloud 是... Dify 会识别：

问题 → 答案适合：客服知识库。

例如：

Q: 如何退款？

A: 登录后台... 不适合：论文、教材。

## 9.3 索引方式

检索方式 这里有两个：

## 9.3.1 高质量（推荐）

截图：调用嵌入模型处理文档以实现更精确的检索，可以帮助 LLM 生成高质量的答案。

这个是：向量索引（Vector Index） 简单理解：把文字转换成数学向量。

例如：你的文档：NPU 模型迁移需要先完成 GPU 性能基线测试 Embedding 之后：变成：[0.234,0.567,-0.123,...] 用户问：GPU 迁移到 NPU 怎么做？

问题也变成向量：[0.231,0.561,-0.119,...] 计算相似度：发现：两个向量很接近于是找到对应Chunk。

优点：✅ 理解语义比如文档：大模型推理部署到昇腾 NPU 用户问：如何把 AI 模型放到华为芯片运行？

虽然没有关键词："昇腾" "NPU" 但是向量能理解。

缺点，需要：

 Embedding 模型  计算资源  存储向量对于你的场景：你的资料：

 AI 课程  架构师论文  技术文档必须选择：✅ 高质量

## 9.3.2 经济

这个不是向量检索。

它类似：关键词搜索。

例如，用户：NPU 迁移 步骤系统搜索，包含：

NPU 迁移步骤的文字。

优点：省钱。

缺点：不理解语义。

比如，文档：神经网络模型部署到昇腾平台用户：怎么部署 AI 模型到华为芯片？可能找不到。

你的场景：不建议。

## 9.3.3 Embedding 模型

图中看到：multimodal-embedding-v1 这个是，负责：文字 →向量的模型。

举例：你的知识：GPU 模型迁移至NPU 操作步骤 Embedding：

生成：[0.2345,0.1123,0.9856] 以后搜索靠这个。

## 9.3.4 搜索设置

这里是重点。

截图，选择：向量检索下面还有：

 全文检索  混合检索

## 9.3.5 向量检索

截图说明：通过生成查询嵌入并查询与其向量表示最相似的文本分段流程用户：什么是 RAG？

转换：问题向量搜索：最相似 Chunk 适合：知识问答。

比如，用户：如何优化 Transformer 推理？

找到：模型量化、KV Cache、TensorRT 优化优点：语义强。

缺点，对于：编号、代码、专有名词：

可能弱。比如，用户：错误码 ERR_10023 全文搜索更强。

## 9.3.6 全文检索

类似：百度搜索。

例如，搜索：SpringBootApplication 它直接找这个字符串。

优势：精确。

适合：

 API 名称  类名  错误码  产品型号

## 9.3.7 混合检索（推荐）

截图下面：混合检索 推荐这个实际生产最常用。

它结合：向量检索+全文检索（关键字检索） 例如：用户：Qwen3 模型如何部署到NPU？

全文找到：Qwen3 NPU 向量理解：模型迁移、推理部署两个结果合并。

你的资料：我建议：✅ 混合检索 AI 课程知识库。因为里面有大量：

 模型名字  参数名称  API  技术术语纯向量容易漏。

## 9.3.8 Rerank 模型

截图：开启 Rerank 模型 、qwen3-rerank 这是非常重要的。

理解：Embedding 负责初筛 Rerank 负责：精排举例用户：GPU 模型迁移NPU 有哪些步骤？

第一次向量搜索,找到10 个：

ChunkA ：GPU 介绍 ，ChunkB：NPU 迁移步骤，ChunkC：GPU 价格比较， ChunkD：模型部署流程 Embedding 觉得：都相关。

然后,Rerank：

重新评分： ChunkB 0.95 ChunkD 0.88 ChunkA 0.60 ChunkC 0.20 最终给LLM：B+D 开启Rerank，优点：✅ 准确率提升明显缺点：增加一点延迟。如果是自己部署：建议开启。

如果云端API：也建议开启。

## 9.3.9 Top K

截图：意思：一次检索返回几个Chunk。

例如：用户：什么是 RAG？

TopK=3 返回：

Chunk1 Chunk2 Chunk3 给大模型。

太小例如：K=1 风险：只找到一个片段。

答案：可能缺上下文。

太大例如：K=20 问题：塞入太多垃圾信息,LLM 反而混乱。

推荐：

场景 Top K FAQ 3 技术文档 5 论文资料 5-8 企业知识库 5 你的：AI 课程资料,建议：Top K=5

## 9.3.10 Score 阈值

它表示：最低相似度。例如设置：0.7 意思：低于0.7 不要。

开启优点：避免乱找。

缺点：可能漏答案。

举例用户：昇腾部署问题找到：相似度 0.65 如果阈值：0.7 直接丢弃。

建议刚开始：关闭。

等知识库稳定后：测试开启。

## 9.4 召回相关概念（重点：召回率）

在 AI 知识库问答中，“召回” 指从海量文档切片中，捞取最相关的几个片段给 AI 阅读。

核心指标有两个（常互为矛盾）：

指标 通俗解释 极端例子（病态） 召回率（Recall） “该找的是否都找到了” 答对的 / 所有对的我把全部文档都捞出来——召回率100%（因为全捞了），但 AI 看不完这么多，回答质量极差。

精 确 率 （Precision） “找到的是否都正确” 找对的 / 所有找到的我只捞最像的1 条——精确率可能 100%，但万一漏掉了关键信息，回答就残缺。

实际平衡策略：先保证召回率（宁可多捞点，漏掉致命），再通过重排序（Rerank）把最相关的排前面，给 AI 看 topK 条。

比如：召回 30 条（高召回率），再用重排序模型挑出最相关的 5 条给 AI（保证精确率）。

## 9.5 端口被占用后启动

C:>netstat-ano|findstr:8000 TCP 0.0.0.0:8000 0.0.0.0:0 LISTENING 28352 TCP 127.0.0.1:8000 127.0.0.1:57265 TIME_WAIT 0 TCP 127.0.0.1:8000 127.0.0.1:59211 TIME_WAIT 0 TCP 127.0.0.1:57928 127.0.0.1:8000 TIME_WAIT 0 C:>taskkill/PID 28352/F 成功: 已终止 PID 为 28352 的进程。
