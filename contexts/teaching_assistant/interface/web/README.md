# 试用页接入说明（前端）

试用页是**两跳**：`/ui` 返回一个几十字节的跳转页（顺手把预热排到后台），真正的前端是
仓库里的 `frontend/`（免构建的静态 SPA），由后端在 `/api/v1/teaching/preview/` **同源托管**。
没有 npm、没有构建、没有独立端口，改完存盘刷新即可生效（`--reload` 模式下甚至不用重启）。

**为什么从「另起静态服务」改成同源托管**：原跳转页写死后端 8000、前端 5173，
要求用户另外跑 `python -m http.server 5173`；只起后端时那个地址直接 404（实测）。
更麻烦的是后端一换端口，页面能打开但接口全连不上——因为前端把 API 地址钉死在 `:8000`。
同源之后 `site.origin` 就是真实端口，换端口自动跟随，也不需要第二个进程。

本文档只讲「地址从哪来、要改改哪里」，接口字段以 `docs/api-contract.md` §2 为准。

## 一、地址分三层

最终地址 `http://127.0.0.1:8000/api/v1/teaching/ui` 由三段拼成，分别写在三个地方：

| 层 | 写在哪 | 当前值 | 说明 |
|---|---|---|---|
| 页面入口 | `contexts/teaching_assistant/interface/routes.py` 中 `@router.get("/ui")` | `/ui` | 这个端点不进 OpenAPI（`include_in_schema=False`），因为它不是契约的一部分 |
| 路由前缀 | `api/routes/__init__.py` 中 `"contexts.teaching_assistant.interface.routes", "/api/v1/teaching"` | `/api/v1/teaching` | **公共层**，改动要找组长 |
| 主机与端口 | 启动命令，不在代码里 | `--port 8000` | 见 `README.md` 的「60 秒启动」 |

还有第四处：前端的挂载点。

```python
# contexts/teaching_assistant/interface/routes.py
router.mount("/preview", StaticFiles(directory=str(_FRONTEND_DIR), html=True))
```

跳转页用它**相对**寻址：

```javascript
// contexts/teaching_assistant/interface/web/index.html
location.replace("./preview/index.html#center/teaching");
```

`/ui` 在 `/api/v1/teaching/` 下，所以 `./preview/` 正好落在挂载点。
这里**不许写死端口**——这条链能跨端口工作，全靠它是相对路径。改动挂载路径时，
`index.html` 里的 `./preview/` 必须同步改，否则跳转 404。

前端自己调接口的基址在 `frontend/config.js`：

```javascript
baseUrl: preview ? `${site.protocol}//${site.hostname}:8000` : site?.origin ?? "http://127.0.0.1:8000"
```

非 5173 时取 `site.origin`，也就是当前页面的源，所以端口变了、换机器、换 IP 都不用改这里。

## 二、按目的改哪里

| 目的 | 改哪里 | 要注意 |
|---|---|---|
| 换端口 | 只改启动命令里的 `--port` | 同源托管 + `site.origin`，其他一处都不用动 |
| 改前端页面/样式 | `frontend/` 下的文件 | 免构建、无 CDN，存盘刷新即生效 |
| 改入口跳转 | `interface/web/index.html` | 必须保持**相对路径**，写死端口就回到死链 |
| 改挂载点（`/preview` → 别的） | `routes.py` 的 `mount` **和** `index.html` 里的 `./preview/` | **两处必须同步**，只改一处跳转就 404 |
| 改路由前缀（`/api/v1` → `/v2`） | 公共层，找组长 | 相对路径会自动跟随，前端不用改 |
| 让别人从局域网访问 | 启动时加 `--host 0.0.0.0` | ⚠️ 无鉴权、`sid` 即身份，等于把该学员会话全公开，别放到公网 |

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

## 四、sid（学员 ID）从哪来

**URL 上的 `?sid=` 已经不起作用了**，保留它只是为了旧链接不报错。

现在的取值只有一条路：真实登录。

1. 登录（或刷新时 `GET /auth/me`）返回的学员信息里带 `studentId`，`account.js` 把它填进该账号的接口客户端；
2. 后端 `resolve_student_id` 以 token 身份为准，客户端传了不一致的 `studentId` 直接 403；
3. `frontend/config.js` 的 `studentId` 默认空，不再有演示学员 `stu_1`。

所以**要换学员测试，退出后用另一个账号重新登录**，改 URL 没用了。这跟旧的单文件页面不同：旧页面是
`params.get("sid") || localStorage["mpz_sid"] || "stu_1"`，那套代码已经随 `index.html` 重写一起删掉了。

## 五、实测表现（2026-12-12，7 个课程集合 / 1012 块）

| 场景 | 耗时 |
|---|---|
| 服务冷启动后第一问 | **约 115 秒** |
| 之后每次提问 | 1.9 – 2.3 秒 |

冷启动那两分钟全花在加载 bge-m3 和首次集合 load 上。**旧版页面没有请求超时控制**（`fetch` 未设 `AbortController`），所以这段时间页面只会一直转圈，不报错、也不中断。（旧版实测；新版预热状态请求 5 秒超时、提问 300 秒超时，预热期间提交首问会显示「正在准备课件…」）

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

1. **打开页面就后台预热**（`infrastructure/warmup.py`，`GET /ui` 与 `GET /warmup` 里调 `start_warm_up`）。
   把这段从"第一问"挪到"页面加载之后"，进程内只跑一次。
   代价：**点开页面就占内存 + 十几秒 CPU**，只看一眼也照付
   （括号里这组数测于 bge-m3：约 2.3GB / 20 秒；换成 768 后常驻降到 0.75GB，这组数字未同口径重测）。
2. **首次进入或完整刷新时，页面在后台查询一次预热状态**（`GET /warmup`，非契约，返回
   `{status: idle|running|done|failed, elapsedSeconds, error}`）。用户可直接输入问题或查看历史。
   同一登录状态下，在站内切换模块再返回时复用检查结果。
3. **若初次检查为 `idle` 或 `running`，提交首问时再确认状态**。仍未就绪时显示「正在准备课件…」，
   约每秒复查一次，只更新提示文字。就绪后发送一次原问题。若预热失败、状态查询失败或超时
   （单次 5 秒），或轮询等待达到 10 分钟，页面转由正常问答接口处理。

### 12-13 实测（热盘，同一台机器）

| 场景 | 耗时 |
|---|---|
| 预热本身（`GET /ui` → `status=done`） | **17.2 秒** |
| 预热完成后的第一问 | **3.5 秒** |
| 之后每次提问 | 1.7 – 3.5 秒 |
| **启动器**：起服务 → 等到 `done` | **13.8 秒**（离线模式，比 17.2 少约 3.4 秒） |
| **启动器**：页面已在手边时第一问 | **3.5 秒**，第二问 1.8 秒 |
| **启动器**：端口已有服务时 | **0.25 秒**直接返回 |

热盘 17 秒、冷盘 60~90 秒的差额全在**读 2.3GB 权重 + 杀软扫描**上，
不在代码里。所以换权重格式没有收益：`.bin` 本身就是 zip，`torch.load(mmap=True)`
已经是零拷贝顺序读；实测把它转成 `model.safetensors` 热读还是 2.7 秒（同一量级），
2.12GB 的副本没有任何回报，已删掉。

### 启动器的边界（重要）

启动器只在**人手工起服务**时有用。`docker-compose.yml` 里 backend 的
`CMD` 是直接跑 uvicorn（还带 `--workers 2`），那条路径不经过启动器，所以：

| 场景 | 首问体验 |
|---|---|
| 本地手动（用启动器） | 3.5 秒 |
| 本地手动（裸 uvicorn + 点开页面） | 等预热剩余时间，冷盘 60~90 秒 |
| 容器/服务器（CMD 直接 uvicorn） | 仍是"谁先问谁付"；且 2 个 worker 各自一份模型（内存约 7GB），预热只焐热其中一个 |

要让容器里也归零，只有动公共层的一条路：把预热挪到 `api/main.py` 的 lifespan。
（启动器本身不能直接塞进容器：它会 spawn 子进程并等就绪，`CMD` 里那样跑会多一层
进程且不该开浏览器。真要复用，得先给它加一个不开浏览器、前台不返回的 `--serve-only`
模式，那是新增功能，不是现成的。）代价是每次起服务无条件吃 2.3GB + 14 秒。

演示或给人试用前，用启动器起一次，别裸起 uvicorn 再点页面。

## 六、三个已知现象，不是 bug

1. **依据里可能出现别的课的章节**。检索合并 7 个集合的结果，分数高的跨课切片会作为第 2、3 条依据出现（例：问「多态」第 2 条可能是 Agent 课的 0.528）。判定交给模型，答案本身仍以本课资料为主。
2. **答案可能说「资料讲得有限」**。这是模型判定资料不足时的正常输出，不是接口错误；完全没有依据的问题走固定兜底文案且 `sources: []`，此时**不调用模型**。
3. **数据落在本地 sqlite**。页面看到的历史来自 `conversation_message` 表，换机器或清库后历史为空，与前端无关。

## 七、启动

### 一条命令（补齐环境 → 起服务 → 等就绪 → 开页面）

Windows 上**双击 `contexts/teaching_assistant/start_local.cmd`** 就够了，不需要先装依赖。
macOS / Linux 用同一个脚本的 `.sh` 版本：

```bash
./contexts/teaching_assistant/start_local.sh          # 首次会建运行时并装依赖
TA_PYTHON=/usr/local/bin/python3.12 ./contexts/teaching_assistant/start_local.sh
```

手动跑（用你自己机器上的 3.10~3.13）：

```bash
python contexts/teaching_assistant/start_local.py
```

两个启动器做同样四件事：找 3.10–3.13、建独立运行时、装依赖、把参数原样交给
`start_local.py`。**规则必须两边同步改**（版本闸门、探查顺序、安装根目录），
否则同一个仓库在两套系统上会给出不同行为——`test_start_local.py` 里有一条用例锁着版本闸门。

`.cmd` / `.sh` 会先用本机 Python 建一个独立运行时（`%LOCALAPPDATA%\ai-assistant\venv`、
macOS/Linux 是 `~/.ai-assistant/venv`），之后所有依赖都装在那里面，不动系统 Python、不动 PATH。
为什么不用现成的解释器：装 400MB 依赖进"PATH 上碰巧第一个"的 Python，既污染环境又不可复现。

### Python 版本：3.10 – 3.13，实测过三个

**3.14 及以上会被直接拦下**并提示装 3.12——torch 没有对应轮子，放进去只会得到一屏
pip 报错，看不出是版本问题。`.cmd` 和 `.sh` 的探查顺序都是 3.12 → 3.11 → 3.10 → 3.13，
同时装了多个版本时优先 3.12。

| 版本 | 装依赖（400MB） | 预热（新 venv、冷盘首次） | 第一问 | 第二问 | 判定 |
|---|---|---|---|---|---|
| 3.10.22 | 210s | 28s | 1.9s | 1.3s | 可用 |
| **3.12.16** | 207s | 30.2s | 3.5s | 1.5s | 可用（推荐） |
| 3.13.5 | 212s | 29.9s | 2.0s | 1.4s | 可用 |
| 3.11 | 未测 | — | — | — | 依赖矩阵与 3.12 同档，推测可用 |
| 3.14+ | 拦下 | — | — | — | torch 无轮子 |

三个版本跑同样两题（「集合怎么去重」「Python 的封装」），检索 top3 及其分数**逐字相同**
（0.533/0.509/0.505 与 0.594/0.544/0.532），答案也一致。所以版本不影响答案，
只影响启动耗时——那点差异在冷盘和杀软扫描的噪声范围内，不是版本的功劳。

**一个 `.cmd` 的边界**：它用 `py` 启动器找解释器，而 `py` 只认**官方安装包／微软商店**装的
Python。conda、uv 装的那些在 `py -0p` 里显示成 `Astral/CPython3.x`，`py -3.x` 匹配不到
（本机实测：`py -3.12` 报 `No suitable Python runtime found`，尽管 3.12.16 确实装着）。
所以用 conda/uv 的机器，要么装个官方 3.12，要么显式指定：

```bat
set TA_PYTHON=D:\conda\envs\assistant\python.exe
contexts\teaching_assistant\start_local.cmd
```

`.sh` 没有这个坑：它按 `python3.12 → python3.11 → python3.10 → python3.13 → python3 → python`
探 PATH，conda / pyenv / uv 的 Python 只要在 PATH 上就能被找到，匹配不到再 `TA_PYTHON` 兜底。

启动器按顺序做：

0. **一次性补齐环境**（第二次起完全跳过，总耗时 15 秒）：

   | 缺什么 | 怎么补 | 首次耗时 |
   |---|---|---|
   | 独立运行时 | 用本机 3.10~3.13 建 venv | 约 10 秒 |
   | 依赖 | `pip install -r requirements.txt`（国内源） | 2~4 分钟 / 400MB |
   | 模型 | 从 ModelScope 拉 bge-base-zh-v1.5 | 25 秒 / 391MB |
   | 向量库 | 解压 `snapshot/teaching_vectors_d768.zip` | 1 秒 / 7.4MB |
   | 配置文件 | 复制 `config/default.env` 成根 `.env` | 瞬时 |
   | 业务库 | `alembic upgrade head` | 2 秒 |

   **磁盘与网络**（首次才需要，之后可全离线）：

   | 项 | 要求 | 不满足会怎样 |
   |---|---|---|
   | 磁盘 | 落盘约 **1.7GB**（venv 1340MB 含依赖 + 模型 391MB + 库 20MB），加上 pip 的 400MB wheel 缓存，预检按 2.4GB 卡，建议留 4GB | 启动器会先查剩余空间并直说"只剩 X MB"，不会让你在 pip 或下载的中途失败 |
   | C 盘紧张 | `set AI_ASSISTANT_HOME=D:\ai-assistant` 再启动（macOS/Linux：`export`） | venv 和模型会一起搬到那块盘（`.cmd`、`.sh` 与脚本读同一个变量） |
   | 网络 | 首次能访问 pypi（走清华源）与 modelscope | 依赖/模型下不来；完全离线的机器用 `--model-dir` 指一份拷过来的模型目录 |

1. 端口已有服务就**复用它**（实测 0.25 秒返回，不会重复起进程、不会重复吃内存）；
2. 没有就起服务，**服务一就绪就立刻触发预热**，然后一直等到 `status=done` 才打开浏览器；
3. 起服务时若检测到权重已在 HF 缓存，自动带上 `HF_HUB_OFFLINE=1`
   （实测省约 3 秒；缓存不全时自动不设，不会让首次下载直接报错）；
4. **预热完成后自动把服务窗口最小化**，不用再手动点一下（12-13 实测 13.6 秒预热完 → 自动缩到任务栏）。
   加载那十几秒的进度照旧在窗口里滚，用户看得到；加载完这个窗口就没用了。
   要盯日志就用 `--keep-console`，它会一直留着。
   复用在跑的服务、或预热失败时**不会**最小化——前者不该动别人的窗口，后者要留着看报错。

**为什么值得用它**：预热起点从"你打开浏览器"提前到"服务可用"。
裸起 uvicorn 时你打完一行问题只要 10 秒，模型要 17 秒，第一问必然干等；
用启动器时页面打开时模型已经就绪，第一问就是 3.5 秒（12-13 实测 13.8 秒预热完
→ 第一问 3.5 秒 → 第二问 1.8 秒）。

参数：`--port 8001`、`--no-browser`（只打印地址）、`--timeout 300`、
`--keep-console`（预热完不缩窗口）、`--refresh-vectors`（课件改过，重建向量库约 4 分钟）、
`--model-dir <目录>`（离线机器：指向拷过来的模型目录，**跳过下载**，目录不完整会直接报错而不是去下）。

**卡住时它现在会直说，不再让人猜：**

| 现象 | 启动器说什么 | 怎么办 |
|---|---|---|
| 8000 有人在听但 `/health` 不通 | 「两种可能：别的程序占着／本项目的旧服务卡住了」 | **先关掉任务栏里那个 python 窗口**再启动。别直接换 `--port`：两个实例共用 `./milvus.db`，milvus-lite 单进程独占，新实例会抢锁失败、第一问直接 500 |
| `.env` 里 key 是空的 | 「配置不完整，先别起服务」，**并拒绝启动** | 填上 `DEEPSEEK_API_KEY` 再重启 |
| `.env` 写的是旧模型 | 「.env 写的是 BAAI/bge-m3，实际用 …bge-base-zh-v1.5」 | 不用改，这是有意的强制对齐 |
| Python 是 3.14+ | 「太新，torch 还没有对应轮子」 | 装 3.12 再用它跑 |
| 模型下到一半断了 | 「第 N 次中断…3 秒后接着下」 | 不用管，会从断点续 |
| 已存在的 venv 是坏版本 | 「Existing runtime uses an unsupported Python, rebuilding it」/「现有运行时用的不是 3.10–3.13，删掉重建」 | 不用管，启动器自己删掉重建 |
| 英文 Windows（代码页不是 936） | 没有报错——`.cmd` 先 `chcp 65001` 并把输出钉成 UTF-8 | 正常；若仍看到 `?`，是终端字体不支持中文，不影响运行 |
| macOS/Linux 报 `bad interpreter: ^M` | 文件被按 Windows 行尾检出，`/bin/sh` 把 CR 当命令的一部分 | `.gitattributes` 已钉 `eol=lf`；老克隆重新检出：`git rm --cached -r . && git reset --hard` |
| Debian/Ubuntu 建 venv 失败 | 「sudo apt install python3-venv」 | 装 `python3-venv`（精简镜像常缺这个包） |
| 仓库里的快照换了（体积不同） | 无明显提示，直接重新解压一次 | 不用管，这是跟上新库；你自己 `--refresh-vectors` 建的库不会被覆盖 |

缺 key 为什么直接拒绝启动、而不是警告后放行：页面能打开会让人以为一切正常，
直到问出第一句才 401——那时往往正在演示或截屏。宁可现在就停住。

### 窗口即服务的生命周期

**那个窗口关掉，服务就停了**，页面立刻变成 `ERR_CONNECTION_REFUSED`。
脚本打印完页面地址后并不会退出，uvicorn 就跑在这个窗口里；关窗口等于杀进程，
不是"脚本跑完了"。

预热完成后它会**自己缩到任务栏**（不是消失了）。所以正常形态是：任务栏里留着一个
`python.exe` 窗口，服务就在跑；要停就把它关掉，要回看日志就点开它。
macOS/Linux 上没有"缩窗口"这一步（没有对应 API），前台就是前台：`Ctrl+C` 停服务，
或者另开一个终端 `curl http://127.0.0.1:8000/health` 看它还活着没有。

也正因为如此，**别把服务起在一个用完就收的临时终端里**——那个终端的生命周期
就是服务的生命周期，窗口一收，下次刷新就是拒绝连接。

向量库随仓库分发：`contexts/teaching_assistant/snapshot/teaching_vectors_d768.zip`（7.4MB，1012 块），
启动器发现根目录没有 `milvus.db` 就自动解压。包里还带一份 `snapshot-meta.json`，
记着"这份库是按哪份课件建的"。

**课件改过要重建**：`--refresh-vectors` 会真跑一遍 ingest（重新切块 + 重新编码，CPU 约 4 分钟），
不是把旧快照再解压一次。重建完要重打包并提交，否则别人拿到的还是旧库：

```bash
python contexts/teaching_assistant/make_snapshot.py           # 打包（自动只取 768 集合、跳过 LOCK、写入课件指纹）
python contexts/teaching_assistant/make_snapshot.py --check    # 校验现有快照是否纯净
```

不手写 `zip -qr`：那会把 m3 的 d1024 集合、以及 Milvus 运行时的 `LOCK` 一起打进去，
而且不带 `snapshot-meta.json`——三个坑都只在别人机器上才暴露。
（打包前先停服务，Milvus Lite 关闭时才把数据完整落盘。）

**快照过期不会报错，只会让检索结果和课件对不上**，所以启动器用**内容指纹**比对：
`snapshot-meta.json` 记的是打包时 `data/docs/**/*.md` 的 sha256，启动时现算一次对比，
不一致才提示"要重建"。**不比对文件时间**——`git clone` 会把 mtime 全改成 checkout 时刻，
按时间戳判断会在每台新机器上误报一次。快照本身换了（体积不同）会自动重新解压，
但用户自己 `--refresh-vectors` 建的库不会被仓库快照覆盖。

模型是 `BAAI/bge-base-zh-v1.5`（768 维 / 391MB），放在 `%LOCALAPPDATA%\ai-assistant\models\`，
由启动器从 ModelScope 拉取。离线机器可以把整个目录拷过去，再用 `--model-dir` 指过去。

## 八、模型选型实测（12-13，三档同口径）

同一台机、CPU、热盘、同一份 1012 块课件、40 题（33 题判 top1 课程 + 4 题应拒答），
只测检索层不调 LLM：

| 指标 | bge-small 512 | **bge-base 768（现在用这个）** | bge-m3 1024（原来） |
|---|---|---|---|
| 权重体积 | 92MB | 391MB | 2166MB |
| 下载 · ModelScope | 8s | 25s | 100s |
| 下载 · hf-mirror | 59s | 卡死（9 分钟只到 67MB） | 未测 |
| 冷启动到能编码 | 9.35s | 9.33s | 11.93s |
| 常驻内存 | 466MB | 748MB | 1904MB |
| 建库 1012 块 | 52s | 213s | 未测（复用旧库） |
| 单题检索 P50 | 0.028s | 0.066s | 0.168s |
| **top1 命中 /33** | 29 | **31** | 32 |
| 最优阈值 | 0.48 | 0.52 | 0.56 |

三条结论：

1. **下载慢的根因是源，不是体积**。同一条网：hf-mirror 0.15~0.27MB/s，ModelScope 17~21MB/s。
   这也是选择 768 而不是继续用 m3 之后仍然要改的地方——用错源，391MB 也能卡死 9 分钟。
2. **冷启动 9.3 秒的主因是 `import torch`**，三档差不到 2.6 秒。换模型救不了首问等待，预热才行。
3. **阈值不能跨模型沿用**。768 的分数整体压低，命中题最低 0.484，直接套 0.5 会白掉 2 题，
   所以 `TEACHING_SCORE_THRESHOLD` 从 0.5 调到 0.48。

768 明确不如 m3 的地方，只有两处，都记在 `TEST-QUESTIONS.md`：
撞词题 B1（「集合怎么去重」被 ops 反超 0.023）和 A15（RAG 链路把 agent 排第一）。
其余差异在 33 题样本上不显著。

样本量边界：33 题里差 1~3 题统计上分不出，这张表能看方向和机制性退步，不能看排名细差。
