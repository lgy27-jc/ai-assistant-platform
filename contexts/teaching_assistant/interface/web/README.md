# 试用页接入说明（前端）

`index.html` 不是前端工程：它是**一个单文件 HTML**，由 FastAPI 直接返回给浏览器。
没有 npm、没有构建、没有独立端口，改完存盘刷新即可生效（`--reload` 模式下甚至不用重启）。

本文档只讲「地址从哪来、要改改哪里」，接口字段以 `docs/api-contract.md` §2 为准。

## 一、地址分三层

最终地址 `http://127.0.0.1:8000/api/v1/teaching/ui` 由三段拼成，分别写在三个地方：

| 层 | 写在哪 | 当前值 | 说明 |
|---|---|---|---|
| 页面路径 | `contexts/teaching_assistant/interface/routes.py` 中 `@router.get("/ui")` | `/ui` | 这个端点不进 OpenAPI（`include_in_schema=False`），因为它不是契约的一部分 |
| 路由前缀 | `api/routes/__init__.py` 中 `"contexts.teaching_assistant.interface.routes", "/api/v1/teaching"` | `/api/v1/teaching` | **公共层**，改动要找组长 |
| 主机与端口 | 启动命令，不在代码里 | `--port 8000` | 见 `README.md` 的「60 秒启动」 |

页面自己调接口的基址是第四处，写在 HTML 里：

```javascript
// contexts/teaching_assistant/interface/web/index.html（约第 308 行）
var API = "/api/v1/teaching";
```

它是**同源相对路径**，所以端口变了、换机器、换 IP 都不用改这里。

## 二、按目的改哪里

| 目的 | 改哪里 | 要注意 |
|---|---|---|
| 换端口 | 只改启动命令里的 `--port` | 其他一处都不用动 |
| 让别人从局域网访问 | 启动时加 `--host 0.0.0.0` | 同时确认防火墙放行该端口 |
| 改路由前缀（`/api/v1` → `/v2`） | `api/routes/__init__.py` **和** `index.html` 里的 `var API` | **两处必须同步**。只改一处，页面能打开，但所有请求 404 |
| 改页面路径（`/ui` → 别的） | `routes.py` 的 `@router.get("/ui")` | 只是路径，不影响接口 |
| 改页面样式或交互 | 只改 `index.html` | 单文件，无依赖、无 CDN，断网可用 |

## 三、页面用到的接口

前缀统一为 `/api/v1/teaching`，响应外层都是 `{code, message, data, traceId}`：

| 方法 | 路径 | 用途 |
|---|---|---|
| `POST` | `/ask` | 提问，body `{studentId, question, conversationId?}` |
| `GET` | `/conversations?studentId=&page=&size=` | 会话列表（只返回每个会话最后一条消息） |
| `GET` | `/conversations/{conversationId}?studentId=` | 单个会话的消息，用来补会话标题 |
| `DELETE` | `/conversations/{conversationId}?studentId=` | 删除会话 |

`studentId` 四个入口都必传，且**不能是空白字符串**——传 `"   "` 会被拦成 400/40000。

`conversationId` 必须属于该 `studentId`：拿别人的 ID 提问返回 404/40400，且不会写入任何消息，前端按「会话不存在」处理即可。

## 四、sid 的取值顺序

```javascript
var SID = params.get("sid") || localStorage.getItem("mpz_sid") || "stu_1";
```

优先级是 **URL 参数 > localStorage > 默认 `stu_1`**，且取到的值会写回 localStorage。

所以第一次用 `?sid=stu_2` 打开后，之后不带参数再开还是 `stu_2`。要换人测试必须带参数，或者清 localStorage。

## 五、实测表现（2026-12-12，7 个课程集合 / 1012 块）

| 场景 | 耗时 |
|---|---|
| 服务冷启动后第一问 | **约 115 秒** |
| 之后每次提问 | 1.9 – 2.3 秒 |

冷启动那两分钟全花在加载 bge-m3 和首次集合 load 上。**页面没有请求超时控制**（`fetch` 未设 `AbortController`），所以这段时间页面只会一直转圈，不报错、也不中断。

### 冷启动耗时拆解（12-12 独立进程实测）

| 阶段 | 耗时 |
|---|---|
| `import torch` | 3.9 秒 |
| 加载 BGE-M3（1024 维，约 2.3GB 权重） | **16 – 20 秒** |
| 建 LLM 客户端 | 2.5 – 3.2 秒 |
| 一次最短模型调用 | 2.4 – 3.1 秒 |
| 合计 | **约 25 – 31 秒** |

比 115 秒少的那截，在磁盘冷读和杀软扫权重文件上；`HF_HUB_OFFLINE=1` 只省 4.5 秒（20.6→16.1），
**瓶颈是读 2.3GB 权重，不是联网检查**。

### 已经做的三件事

1. **打开页面就后台预热**（`infrastructure/warmup.py`，`GET /ui` 里调 `start_warm_up`）。
   把这段从"第一问"挪到"页面加载之后"，进程内只跑一次。
   代价：**点开页面就占约 2.3GB 内存 + 20 秒 CPU**，只看一眼也照付。
2. **预热状态可查**（`GET /warmup`，非契约）。页面每秒轮询，返回
   `{status: idle|running|done|failed, elapsedSeconds, error}`。
   加载期间**锁住输入框**并显示"已 N 秒"，加载完自动放开并聚焦；
   失败则提示"第一问会当场加载"并放开。**这只改善感知，不减少真实耗时**。
3. **第一问的提示**：预热没跑完就问，仍提示"首次提问要先加载课件模型"；
   预热已完成的会话不再提示这句，直接显示"正在检索课件"。

为什么加载期间干脆不让问：冷盘加载 60~90 秒，而用户打字只要 10 秒，
第一问照样要干等同样久，观感就是"点了没反应"。锁住至少让人知道在等什么。
兜底：状态停在 `running` 超过 10 分钟，页面自动放开输入，不会永久锁死。

### 12-13 实测（热盘，同一台机器）

| 场景 | 耗时 |
|---|---|
| 预热本身（`GET /ui` → `status=done`） | **17.2 秒** |
| 预热完成后的第一问 | **3.5 秒** |
| 之后每次提问 | 1.7 – 3.5 秒 |

热盘 17 秒、冷盘 60~90 秒的差额全在**读 2.3GB 权重 + 杀软扫描**上，
不在代码里。所以换权重格式没有收益：`.bin` 本身就是 zip，`torch.load(mmap=True)`
已经是零拷贝顺序读；实测把它转成 `model.safetensors` 热读还是 2.7 秒（同一量级），
2.12GB 的副本没有任何回报，已删掉。

还没做、需要动公共层的：把预热移到应用启动（`api/main.py` 的 lifespan），
那样才是"起服务时付一次"，用户打开页面时模型已就绪，第一问也变 3 秒。
代价：每次起服务都无条件吃 2.3GB + 20 秒，跑测试也会（需要按 `embedding_provider`
判断，测试用 `fake` 时跳过）。

演示或给人试用前，先自己开一次页面把它焐热，否则第一个用户要先看 20~90 秒进度条。

## 六、三个已知现象，不是 bug

1. **依据里可能出现别的课的章节**。检索合并 7 个集合的结果，分数高的跨课切片会作为第 2、3 条依据出现（例：问「多态」第 2 条可能是 Agent 课的 0.528）。判定交给模型，答案本身仍以本课资料为主。
2. **答案可能说「资料讲得有限」**。这是模型判定资料不足时的正常输出，不是接口错误；完全没有依据的问题走固定兜底文案且 `sources: []`，此时**不调用模型**。
3. **数据落在本地 sqlite**。页面看到的历史来自 `conversation_message` 表，换机器或清库后历史为空，与前端无关。

## 七、启动

```bash
cd /c/Users/Windows/Desktop/ai-assistant-platform
PYTHONPATH=. D:/conda/envs/assistant/python.exe -m uvicorn api.main:app --port 8000
```

浏览器打开 `http://127.0.0.1:8000/api/v1/teaching/ui?sid=stu_1`。

向量库是仓库根目录的 `milvus.db`，已入库 1012 块；换机器要重新跑入库，CPU 上约 13 分钟。
