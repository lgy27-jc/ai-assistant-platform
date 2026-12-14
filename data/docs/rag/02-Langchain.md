# Langchain

## 1 LangChain 介绍

## 1.1 LangChain 发展历史

先看下面这张图, 展示了 LangChain 框架的火热 2022 年 10 月 , LangChain 项目由哈佛大学发起的 LLM 开源框架, 首次在 github 上发布. 2024 年 1 月 8 日 , LangChain v0.1.0 正式发布, 是官方推出的首个稳定版本, 标志着从原型开发迈向生产阶段. 2024 年 5 月 20 日 , LangChain v0.2.0 正式发布, 重点将 LangChain 和 LangChain-Community 完全分离, 标志着框架向模块化和代理中心化的重要转变. 2024年 9月 , LangChain v0.3.0 正式发布, 重点对类型进行升级以及多模态适配, 自此 LangChain已经非常匹

配工业界的开发了 . 2025 年 10 月 23 日 , LangChain v1.0.0 正式发布, 这一版本的发布标志着 LangChain 框架从实验性工具向生产级 AI 智能体开发平台的重大跃迁, 官方将其定位为 "生产就绪", 并带来了架构级重构与工程化升级!!!

截至 2026 年 1 月底, 最新版本更新到 v1.2.7

## 1.2 LangChain 生态

反思: 为什么未来的程序员需要用 LangChain 而不是直接使用 OpenAI, 或者 Huggingface 上面的大模型?

这些大厂和独角兽可以提供基座模型和 API, 但是在产品集成和使用它们之间, 还有大量的工作要做!

LangChain 连接了底层开发细节与上层应用 LangChain 的高层架构:

LangChain 的开发类似于"乐高积木"

## 1.3 LangChain 主流开发架构

Todo: 查询他们的关系 langchain-core: 基础抽象和 LangChain 表达式语言 . langchain-community: 第三方集成, 合作伙伴包 (例如 langchain-openai, langchain-anthropic) langchain: 构成应用程序认知框架的链, 代理, 检索. langgraph: 通过将步骤建模为图中的边和节点, 使用 LLM 构建健壮且有状态的多角色应用程序. langserve: 将 LangChain 链部署为 REST API. 1.4 LangChain 的主要模块:

agents memory chains data_connection model_io LangChain 与搜索

- RAG 功能结合的开发架构

## 1.5 LangChain 核心组件

## 1.5.1 data_connection

LangChain 开发框架需要处理数据的模块由 data_connection 处理. 读取 txt 文件 import openai import os from langchain_community.document_loaders import TextLoader docs = TextLoader("../data/state_of_the_union.txt", encoding="utf-8").load() print(len(docs)) print(type(docs[0])) print(docs[0].page_content[:100]) 输出结果:

<class 'langchain_core.documents.base.Document'> Madam Speaker, Madam Vice President, our First Lady and Second Gentleman. Members of Congress and th

## 1.6 文本切分

之前除了在 dify 中切分过，后续都没有切分，现在我们自己最文档进行切分。

理解长文本为什么要切成小 chunk（LLM 上下文窗口有限 + 检索需要细颗粒度），学会用 RecursiveCharacterTextSplitter 按" 段落→换行→空格→字符"的优先级递归切分以尽量保持语义完整，掌握 chunk_size、chunk_overlap、add_start_index 三个核心参数的权衡（切太大检索不准、切太小信息不全、不重叠会切断语义），并认识 LangChain 的核心抽象 Document = 内容 + 元数据（为后续溯源和过滤服务），从而完成从"处理短文本"到"处理长文本"的跨越，为后面学嵌入、向量库、检索器和 RAG 问答打下地基。

from langchain_text_splitters import RecursiveCharacterTextSplitter, Language # 加载待分割长文本 with open("./data/state_of_the_union.txt", encoding="utf-8") as f:

state_of_the_union = f.read() # 定义文本分割器对象 # length_function=len：按字符数（character）来算长度 # add_start_index=True ：开启后，每个块的 metadata 里会多一个 start_index 字段，记录它在原始文本中的起始字符位置 text_splitter = RecursiveCharacterTextSplitter( chunk_size=100, # 每块的长度 chunk_overlap=20, # 每块的 overlap 长度 length_function=len, # 按字符数（character）来算长度

add_start_index=True, # 开启后，每个分块生成的 metadata 中会额外带一个 start_index 字段，记录这个块在原始完整文本中的起始字符位置。

texts = text_splitter.create_documents([state_of_the_union]) print(texts[0]) print("---------------------------- ") print(texts[1]) print("****************************") print(type(texts)) print(len(texts)) # 切片的长度 print(type(texts[0])) print("---------------------------- ") res = [e.value for e in Language]

print(res) print(len(res)) 输出结果:

page_content='Madam Speaker, Madam Vice President, our First Lady and Second Gentleman. Members of Congress and' metadata='start_index': 0 page_content='of Congress and the Cabinet. Justices of the Supreme Court. My fellow Americans.' metadata='start_index':

<class 'list'> 570 <class 'langchain_core.documents.base.Document'> ['cpp', 'go', 'java', 'kotlin', 'js', 'ts', 'php', 'proto', 'python', 'r', 'rst', 'ruby', 'rust', 'scala', 'swift', 'markdown', 'latex', 'html', 'sol', 'csharp', 'cobol', 'c', 'lua', 'perl', 'haskell', 'elixir', 'powershell', 'visualbasic6'] 28

调用 text-embedding-3-large 嵌入模型 text-embedding-3-large 是阿里的 词嵌入向量模型的名称 # text-embedding-3-large 嵌入模型 import os from openai import OpenAI # 使用阿里云通义千问（支持 embeddings） api_key = os.getenv("QWEN_API_KEY") api_base = os.getenv( "QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1" if not api_key:

raise ValueError("请设置 QWEN_API_KEY 环境变量") client = OpenAI( api_key=api_key, base_url=api_base, timeout=30.0, # 通义千问的 embedding 模型 example_input = [ "Hi there!", "Oh, hello!", "What's your name?", try:

response = client.embeddings.create( input=example_input, # model="text-embedding-v1", # 通义千问的 embedding 模型 使用时候会通过网络自动下载 model="text-embedding-v4", # 通义千问的 embedding 模型 dimensions=2048, print(f"✅ 嵌入向量维度: len(response.data[0].embedding)") print(f" 生成的嵌入数量: len(response.data)") # print(f" data: response.data")

except Exception as e:

print(f"错误: e") ✅ 嵌入向量维度: 2048 生成的嵌入数量: 3 对文本进行 embedding 然后存入 Chroma, 进行语义相似度搜索 Q. 把一篇长文本切成多个小文本块 → 用通义千问 Embedding 模型把每个文本块转换成向量 → 存入 Chroma 向量数据库 → 用户提出问题后，把问题转换成向量并检索语义最相近的文本块。

 # text-embedding-3-large 嵌入模型 import os from openai import OpenAI # 使用阿里云通义千问（支持 embeddings） api_key = os.getenv("QWEN_API_KEY") api_base = os.getenv( "QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1" if not api_key:

raise ValueError("请设置 QWEN_API_KEY 环境变量") client = OpenAI( api_key=api_key, base_url=api_base, timeout=30.0, # 通义千问的 embedding 模型 example_input = [ "Hi there!", "Oh, hello!", "What's your name?", try:

response = client.embeddings.create( input=example_input, # model="text-embedding-v1", # 通义千问的 embedding 模型 使用时候会通过网络自动下载 model="text-embedding-v4", # 通义千问的 embedding 模型 dimensions=512, # 指定为 2048 但是还得看模型的能力 print(f"✅ 嵌入向量维度: len(response.data[0].embedding)") print(f" 生成的嵌入数量: len(response.data)") # print(f" data: response.data")

except Exception as e:

print(f"错误: e") 输出结果:

方法一耗时: 2.1170 秒搜索结果: And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will continue Justice Breyer’s legacy of excellence.... INFO:__main__:方法二：向量化搜索 INFO:httpx2:HTTP Request: POST https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings "HTTP/1.1 200 OK"

方法二耗时: 0.7322 秒找到 3 个相关文档文档 1:

And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will contin... 文档 2:

This is personal to me and Jill, to Kamala, and to so many of you.... 文档 3:

But I want you to know that we are going to be okay.... 带相似度分数的搜索结果:

INFO:__main__:正在嵌入文档 1/1 INFO:httpx2:HTTP Request: POST https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings "HTTP/1.1 200 OK" 文档 1 (相似度分数: 5607.7275):

And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will contin... 文档 2 (相似度分数: 6529.2285):

This is personal to me and Jill, to Kamala, and to so many of you.... 文档 3 (相似度分数: 7666.1108):

But I want you to know that we are going to be okay....

## 1.7 相似度计算

 # pip install chromadb # 目标：对文本进行 embedding 然后存入 Chroma, 进行语义相似度搜索 Q. import os import time import logging from langchain_text_splitters import CharacterTextSplitter from langchain_community.document_loaders import TextLoader from langchain_community.vectorstores import Chroma from langchain.embeddings.base import Embeddings

from openai import OpenAI # 设置日志 logging.basicConfig(level=logging.INFO) logger = logging.getLogger(__name__) # 获取通义千问 API 配置 api_key = os.getenv("QWEN_API_KEY") api_base = os.getenv( "QWEN_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1" if not api_key:

raise ValueError("请设置 QWEN_API_KEY 环境变量") # 创建 OpenAI 兼容客户端（用于通义千问） client = OpenAI( api_key=api_key, base_url=api_base, class QwenEmbeddings(Embeddings):

"""通义千问嵌入向量类""" def __init__(self, client, model_name="text-embedding-v1"):

初始化通义千问嵌入模型 Args:

client: OpenAI 客户端 model_name: 嵌入模型名称（text-embedding-v1 或 text-embedding-v2） self.client = client self.model_name = model_name def embed_documents(self, texts):

嵌入文档列表 Args: texts: 文本列表 Returns: 嵌入向量列表 embeddings = [] for i, text in enumerate(texts):

logger.info(f"正在嵌入文档 i+1/len(texts)") try:

 # 调用通义千问的 embeddings API response = self.client.embeddings.create( model=self.model_name, input=[text], embeddings.append(response.data[0].embedding) except Exception as e:

logger.error(f"嵌入文档失败: e") raise return embeddings def embed_query(self, text):

嵌入单个查询文本 Args:text: 查询文本 Returns: 嵌入向量 return self.embed_documents([text])[0] def main():

"""主函数""" try:

 # 创建通义千问嵌入向量实例 logger.info("初始化通义千问嵌入模型...") embeddings = QwenEmbeddings(client=client) # 加载长文本 file_path = "./data/state_of_the_union.txt" logger.info(f"加载文档: file_path") # 尝试多个可能的路径 if not os.path.exists(file_path):

 # 尝试其他路径 alternative_paths = [ "../data/state_of_the_union.txt", "./state_of_the_union.txt", "state_of_the_union.txt", for alt_path in alternative_paths:

if os.path.exists(alt_path):

file_path = alt_path break else:

raise FileNotFoundError( f"文件不存在，尝试过的路径: [file_path] + alternative_paths" raw_documents = TextLoader(file_path, encoding="utf-8").load() logger.info(f"成功加载 len(raw_documents) 个文档") # 实例化文本分割器 text_splitter = CharacterTextSplitter(chunk_size=200, chunk_overlap=20) # 分割文本 logger.info("分割文档...") documents = text_splitter.split_documents(raw_documents)

logger.info(f"分割后得到 len(documents) 个文本块") # 创建向量数据库 logger.info("创建向量数据库...") db = Chroma.from_documents( documents, embeddings, collection_name="state_of_the_union" logger.info("向量数据库创建成功") # 查询文本 query = "What did the president say about Ketanji Brown Jackson" # 方法一：直接使用文本进行相似语义搜索 logger.info("方法一：直接文本搜索")

start_1 = time.time() docs = db.similarity_search(query) # 直接使用原始的 query 进行搜索没有转换成向量 end_1 = time.time() print(f" 方法一耗时: end_1 - start_1:.4f 秒") if docs:

print(f"搜索结果: docs[0].page_content[:200]...") print("-" * 50) # 方法二：先对文本进行 embedding 向量化，再用向量数据库进行搜索 logger.info("方法二：向量化搜索") start_2 = time.time() # 把问题先转换成向量 embedding_response = client.embeddings.create( model="text-embedding-v1", input=[query] embedding_vector = embedding_response.data[0].embedding

 # 使用转换后的向量进行搜索 docs = db.similarity_search_by_vector(embedding_vector, k=3) end_2 = time.time() print(f"方法二耗时: end_2 - start_2:.4f 秒") print(f"找到 len(docs) 个相关文档") for i, doc in enumerate(docs):

print(f" 文档 i+1:") print(doc.page_content[:150] + "...") # 可选：显示相似度分数 print("" + "=" * 50) print("带相似度分数的搜索结果:") docs_with_scores = db.similarity_search_with_score(query, k=3) for i, (doc, score) in enumerate(docs_with_scores):

print(f" 文档 i+1 (相似度分数: score:.4f):") print(doc.page_content[:150] + "...") except Exception as e:

logger.error(f"程序执行失败: e") raise if __name__ == "__main__":

main() 方法一耗时: 0.6219 秒搜索结果: And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will continue Justice Breyer’s legacy of excellence.... INFO:__main__:方法二：向量化搜索 INFO:httpx2:HTTP Request: POST https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings "HTTP/1.1 200 OK"

方法二耗时: 0.4281 秒找到 3 个相关文档文档 1:

And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will contin... 文档 2:

So what are we waiting for? Let’s get this done. And while you’re at it, confirm my nominees to the Federal Reserve, which plays a critical role in fi... 文档 3:

Tonight I say to the Russian oligarchs and corrupt leaders who have bilked billions of dollars off this violent regime no more.... 带相似度分数的搜索结果:

INFO:__main__:正在嵌入文档 1/1 INFO:httpx2:HTTP Request: POST https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings "HTTP/1.1 200 OK" 文档 1 (相似度分数: 5607.7275):

And I did that 4 days ago, when I nominated Circuit Court of Appeals Judge Ketanji Brown Jackson. One of our nation’s top legal minds, who will contin... 文档 2 (相似度分数: 7769.3701):

So what are we waiting for? Let’s get this done. And while you’re at it, confirm my nominees to the Federal Reserve, which plays a critical role in fi... 文档 3 (相似度分数: 7970.7002):

## 2 LangChain 核心组件

## 2.1 将 prompt 和 LLM 进行一个简单的串联.

LangChain 开发需要"乐高积木 "的搭建过程, 而串联起一个个模块的核心组件就是 Chains. 05_basic_chain.py import os from langchain_core.prompts.prompt import PromptTemplate from langchain_openai import ChatOpenAI # 设置 API Key api_key = os.getenv("DEEPSEEK_API_KEY") api_base = os.getenv("DEEPSEEK_API_BASE") # 正确配置 DeepSeek llm = ChatOpenAI(

model="deepseek-chat", api_key=api_key, # 需要传入 api_key base_url=api_base, # 需要传入 base_url max_tokens=1000, temperature=0.7, timeout=60, # 增加超时时间（秒） template = """你是一位剧作家。根据戏剧的标题，你的任务是为该标题写一个简介。

标题: title 剧作家: 以下是对上述戏剧的简介: """ prompt = PromptTemplate(input_variables=["title"], template=template) print("prompt", prompt) chain = prompt | llm res = chain.invoke("三体人不是无法战胜的") print(res.content) 输出结果:

- 简介： ** 《三体人不是无法战胜的》是一部探索科幻与人性交织的舞台剧。在这个未来的地球上，三体文明的到来打破了人类的平静。随着这场星际冲突的展开， 地球看似无力抵抗，但一群来自不同背景的人类团结在了一起，用他们的智慧、勇气和同情心，踏上了对抗三体人的艰险旅程。

剧中，科学家、军人、普通市民纷纷登场，每个人都面临着个人价值和人类命运的抉择。随着冲突的升级，人类不仅要克服技术上的不足与外星文明的强大威胁，更要深入挖掘自身潜力和团结的力量。

最终，剧中的人物发现，除了科技与军事力量，人类还有一种独特的武器——人性中的善意、毅力与合作精神，这些因素可能才是真正无法战胜的力量。这个故事不仅仅是一场外星侵略的对抗，更是一场关于希望、求生与团结的扣人心弦的探讨。

《三体人不是无法战胜的》强调了在未知挑战面前，人类如何用不懈努力和团结精神追求胜利的可能性。这部剧将带领观众思考：究竟什么才是一个文明的真正力量所在？

## 2.2 实现多个 chains 的顺序连接.

06_sequential_chain.py # 新版本： 不做任何隐式输出 # 所有日志 = 你自己控制 # 官方思路是：“日志属于观测层，不属于执行层” import os from langchain_core.prompts import PromptTemplate from langchain_openai import ChatOpenAI # 初始化 LLM llm = ChatOpenAI( model="deepseek-chat", api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=os.getenv("DEEPSEEK_API_BASE"),

temperature=0.7, max_tokens=1000, # Prompt 1：剧情简介 prompt_1 = PromptTemplate.from_template( """你是一位剧作家。根据戏剧的标题和设定的时代，你的任务是为该标题写一个简介。

标题: title 时代: era 剧作家: 以下是对上述戏剧的简介:""" # Prompt 2：评论 prompt_2 = PromptTemplate.from_template( """你是《纽约时报》的戏剧评论家。根据该剧的剧情简介，你需要撰写一篇关于该剧的评论。

剧情简介:

synopsis 来自《纽约时报》戏剧评论家对上述剧目的评价:""" # LCEL 链 chain = ( "synopsis": prompt_1 | llm,

- prompt_2

- llm # 执行 res = chain.invoke("title": "三体人不是无法战胜的", "era": "二十一世纪的新中国") print(res.content)

- 标题：当谎言成为救赎：《三体人不是无法战胜的》在绝望中寻找人性的裂缝**

- 作者：《纽约时报》首席戏剧评论** 在百老汇与西区剧场日益沉迷于 IP 改编与安全叙事的当下，一部来自中国的原创科幻戏剧《三体人不是无法战胜的》，以其罕见的智识锋芒与情感温度，向观众提出了一个令人不安却振奋的问题：当绝对的力量碾压而来，人类的“不可战胜性”究竟是物理定律的例外，还是文明深处那一点不肯熄灭的、关于谎言与自由的火焰？

这部由新生代编剧执笔、在北京首演的作品，拒绝了传统科幻史诗的宏大悲壮，转而将镜头对准一群凡人的挣扎。天体物理学家林远和他的秘密小组——退役军官、民间黑客、一位参与过“面壁计划”的老者——他们不是在建造戴森球或曲率飞船，而是在编织一场精妙的认知骗局。他们试图让三体人相信，人类已掌握超越物理规律的技术。这是一个疯狂的计划，其疯狂之处不在于技术难度，而在于它赌上了人类最被外星文明鄙视的特质：欺骗的能力。

这正是该剧最令人振奋的洞见。在刘慈欣的原著宇宙中，三体人的“透明思维”曾是人类无法逾越的鸿沟；但本剧的编剧巧妙地将这一劣势转化为武器。当智子用完美的逻辑扫描人类的技术参数时，它无法解析的，恰恰是那些不完美的、充满矛盾与私欲的人类行为——恐惧、犹豫、乃至在胡同口煎饼摊前的一次沉默对视。剧中最精彩的一幕，莫过于林远在粒子对撞机前的独白：他意识到，三体人能够计算宇宙的熵增，却无法计算一个母亲为了保护孩子而说谎时的心跳。

然而，该剧的野心不止于技术博弈。当计划因内部叛逃而濒临崩溃，当“水滴”探测器逼近太阳系，林远选择公开真相——这场“虚假胜利”原本是绝望的赌注。但奇迹发生了：当全人类因希望而团结，智子竟首次出现数据紊乱。这或许是全剧最具争议也最动人的设定：三体文明的弱点，在于它对人类集体意志的误判。编剧似乎在说， 在绝对理性的宇宙中，非理性的希望本身就是一种武器。

导演在视觉呈现上同样令人印象深刻。红岸基地的废墟与量子实验室的冷光形成鲜明对比，而全息会议中不断跳动的数据流与胡同口煎饼摊的蒸汽交织在一起，构成了一幅当代中国科技腾飞与社会转型的生动图景。演员的表演尤为出色——饰演林远的演员将那种在绝望中保持清醒、在欺骗中坚守真诚的复杂状态演绎得淋漓尽致。他与饰演母亲的女演员在智子监控下的沉默对峙，无需台词，却让观众感受到了文明存亡之际最私密的恐惧与勇气。

当然，该剧并非没有缺陷。第二幕的节奏略显急促，一些技术设定对于不熟悉“三体”宇宙的观众可能稍显晦涩。此外，开放式的结局——人类赢得的究竟是时间，还是永恒的误解？——虽然富有哲学意味，但在戏剧结构上难免让部分期待高潮对决的观众感到不够满足。

但正是这种不满足，恰恰体现了该剧最宝贵的品质：它拒绝提供廉价的慰藉。在一个充满不确定性的时代，当气候危机、技术垄断与地缘冲突让人类再次感到渺小，《三体人不是无法战胜的》提醒我们，真正的力量或许不在于建造更快的飞船或更强大的武器，而在于我们能否在绝对的力量差距面前，依然选择相信那些无法被计算的事物 ——信任、团结，以及那一点看似脆弱却无比坚韧的、欺骗与自我欺骗的能力。

这出戏是一场认知的战争，它没有硝烟，却足以撼动我们对自身的理解。它值得每一位仍在思考“人类为何而战”的观众走进剧场。

## 2.3 获取天气案例

## 2.3.1 高德开放 API

需要实名认证 # 通过高德的开放平台 获取天气预报 # https://lbs.amap.com/ 需要实名认证 import requests, json import os from dotenv import load_dotenv load_dotenv(override=True) def get_weather(city):

查询高德地图天气函数 :param city_adcode: 必要参数，字符串类型，城市的 adcode 编码，例如北京市是 110000 :return：高德地图天气 API 查询结果，JSON 格式字符串，包含实况/预报天气信息 # Step 1. 高德地图天气 API 地址 url = "https://restapi.amap.com/v3/weather/weatherInfo" # Step 2. 设置请求参数（完全按高德官方要求） params = "key": os.getenv("GAODE_API_KEY"), # 高德 Web 服务 API Key "city": city, # 城市

"extensions": "base", # base=实况天气，all=预报天气 "output": "json", # 返回 JSON 格式 # Step 3. 发送 GET 请求 response = requests.get(url, params=params) # Step 4. 解析响应并返回 JSON 字符串 data = response.json() return json.dumps(data, ensure_ascii=False, indent=2) print(get_weather("深圳")) # 查询深圳天气 print(get_weather("北京")) # 查询北京天气

## 2.3.2 不需要实名认证的案例

import requests import urllib3 import json import os from langchain_openai import ChatOpenAI from langchain_core.messages import HumanMessage, ToolMessage from langchain_core.tools import tool # 关闭 HTTPS 警告（因为我们设置了 verify=False） urllib3.disable_warnings() # 1 大模型配置 # 从环境变量中读取 API Key 和 Base URL api_key = os.getenv("DEEPSEEK_API_KEY")

api_base = os.getenv("DEEPSEEK_API_BASE") # 初始化大模型（DeepSeek） llm = ChatOpenAI( model="deepseek-chat", # 使用 deepseek-chat 模型 api_key=api_key, # API Key base_url=api_base, # API 地址 max_tokens=1000, # 最大输出长度 temperature=0.7, # 随机性（越大越发散） timeout=60, # 请求超时时间 # 2 中文城市 → 英文城市 映射 # 因为 open-meteo API 对中文支持不好

 # 所以我们手动做一层转换 CITY_MAP = "深圳": "Shenzhen", "北京": "Beijing", "上海": "Shanghai", "广州": "Guangzhou", "杭州": "Hangzhou", "成都": "Chengdu", # 3 获取城市经纬度 def get_location(city):

根据城市名获取经纬度 :param city: 城市名（支持中文/英文） :return: (latitude, longitude) # 如果是中文，转成英文 city = CITY_MAP.get(city, city) url = "https://geocoding-api.open-meteo.com/v1/search" params = "name": city, # 城市名 "count": 1, # 只返回一个结果 "country": "CN", # 限制中国（避免查到国外同名城市） # 发起请求 resp = requests.get(url, params=params, verify=False)

data = resp.json() # 如果没查到结果，抛异常 if "results" not in data:

raise Exception(f"找不到城市: city") # 取第一个结果 result = data["results"][0] # 返回经纬度 return result["latitude"], result["longitude"] # 4 天气工具（核心） # @tool 的作用：

 # 自动帮你生成：

 # - 工具名称（name） # - 工具描述（description） # - 参数结构（JSON schema） def get_weather(city: str) -> str:

获取天气信息工具 :param city: 城市名（支持：深圳 / Shenzhen） :return: JSON 字符串（必须是字符串！） # 先获取经纬度 lat, lon = get_location(city) # 天气 API url = "http://api.open-meteo.com/v1/forecast" params = "latitude": lat, "longitude": lon, "current_weather": True, # 只要当前天气 headers = "User-Agent": "Mozilla/5.0" # 防止被拒绝请求 # 请求天气数据 resp = requests.get(url, params=params, headers=headers, verify=False)

data = resp.json() # ⚠ 必须返回字符串（LLM 才能理解） return json.dumps(data, ensure_ascii=False) # 5 绑定工具到 LLM # 让 AI 知道：它可以调用 get_weather 这个工具 tools = [get_weather] llm_with_tools = llm.bind_tools(tools) # 6 对话函数（核心逻辑） def chat(user_input):

对话主函数 :param user_input: 用户输入 :return: AI 最终回答 # Step 1：把用户输入包装成消息 messages = [HumanMessage(content=user_input)] # Step 2：第一次调用 LLM（判断是否需要工具） response = llm_with_tools.invoke(messages) # Step 3：如果 AI 想调用工具 if response.tool_calls:

 # 只取第一个工具调用 tool_call = response.tool_calls[0] tool_name = tool_call["name"] # 工具名 tool_args = tool_call["args"] # 参数 # 防止 AI 传脏数据（简单清洗） city = tool_args.get("city", "") city = city.replace("天气怎么样", "").replace("现在", "").strip() # Step 4：执行工具 if tool_name == "get_weather":

result = get_weather.invoke("city": city) # Step 5：把“工具调用记录 + 结果”喂回给 AI messages.append(response) # AI 刚才的决策 messages.append( ToolMessage( content=result, # 工具返回结果 tool_call_id=tool_call["id"], # 对应调用 ID # Step 6：第二次调用 LLM（生成最终答案） final_response = llm_with_tools.invoke(messages) return final_response.content

 # 如果不需要工具，直接返回 return response.content # 7 测试入口 if __name__ == "__main__":

print(chat("深圳天气怎么样？")) 以下是深圳当前的天气情况：

- 深圳天气（2026 年 6 月 16 日 上午）**

- 温度**：**26.4°C**

- 风速**：13.4 km/h（西南风）

- ☁ **天气状况**：有雷暴（天气代码 95，表示中度或强雷暴）

- ☀ **当前为白天**

- 温馨提示：** 目前深圳有雷暴天气，出门请注意安全，建议携带雨具，尽量避免在户外空旷处逗留哦！

## 2.4 Function-call 原理

为了通用性、解耦和复杂任务处理。直接查询的方式在极简单的场景下可行，但在真实世界的复杂应用中会遇到无法逾越的障碍，第一轮解决的是核心的意图识别。

## 3 有项目
