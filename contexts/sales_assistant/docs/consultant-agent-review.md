# 售前咨询业务代码优化报告

2026-12-14，`feature/consultant-agent`。审查范围为 `git diff 76920f5...d73e34f -- contexts/sales_assistant` 的 46 个文件，以及本次工作区修改。分支内涉及该目录的提交为 `84a75df`、`e1ab930`、`7a62ae1`。审查依据为用户对直接查课的要求、[售前说明](../README.md)、[接口契约](../../../docs/api-contract.md)、[贡献指南](../../../CONTRIBUTING.md)、[领域检查单](../../../docs/domain-checklist.md)和项目营销开发指南。

## 业务结果

用户说「后端开发」时可以按真实分类浏览，说「每章作业详解」时直接在全量公开课程中按标题查询。更换课程后，留资明细记录新课程 ID，不再带入不相关的岗位。点击旧表格会核验访客、窗口、表格和行，再用行内的字符串 ID 查询详情。重试原消息仍返回原回执。

### 为什么会漏课

旧实现先按上轮岗位查课。分类请求失败时，`if scoped or listing.degraded: return scoped` 可能提前返回空元组。同步脚本又把整个一级分类写成一个岗位，导致其他二级分类也被当成该岗位。还有一类课程的一级或二级 ID 没有出现在当前公开分类接口中，依赖分类树会遗漏它们。

匿名只读核验发现，码帮主公开接口返回 4 个一级、11 个二级分类，ID、名称、层级和本分支 v5 一致。公开列表返回 38 门课，树中列出 33 个不同课程 ID，均能在公开列表中核对到相同的父子分类。Java基础筛选返回 6 门，成员与快照一致。以下 5 门在本次公开列表中出现，未出现在 v5 分类树里。

| 课程 ID | 公开标题 |
| --- | --- |
| `2033792899345473538` | 第十一模块：LangChain与Agent全栈实战 |
| `1568473345446907906` | AI全栈班 |
| `1571788819375067138` | Mybatis-plus技术精讲 |
| `1585545070953107457` | JavaEE项目（孙老师版本） |
| `1507211985778499586` | 每章作业详解 |

数量只是核验当日的观测值。代码根据上游分页和 ID 校验，不硬编码这些数量或补造岗位。实测 `C++` 命中《C++银行排队项目》，`1473766052560158722` 返回《JavaSE 第一部分》，按接口时长折算为 567 分钟。未改动目录外的 `data/course_tree.json`。

## Standards

以下 8 项是优化前的规范偏差。行号对应 `d73e34f`。

| 序号 | 原始位置与依据 | 处理 |
| --- | --- | --- |
| 1 | `application/tools.py:251–295` 降级时跳过全局查询，旧岗位还会进入 `LeadTouch`。违反直接查课要求和售前 README 的按名或 ID 查询约定 | 已修。详情和课时直查，换课清除旧归属 |
| 2 | `infrastructure/sync_catalog.py:22–27,118` 固定岗位，`catalog.py:102–123` 先查中文名称。违反直接查课要求及契约第 102 行的降级规则 | 已修。移除固定岗位，分类降级仅使用相同父子 ID |
| 3 | `domain/rules.py:37` 和 `tools.py:361–367` 取首个号码，可能误登记示例或第三方信息。策略文件要求“不要登记示例、引用或第三方联系方式” | 已加业务校验。自然语言中的归属仍需要模型判断 |
| 4 | `frontend/src/api.ts:65–80,106–109` 匹配错误文案。错误码表第 8 行要求“按 code 分支” | 已按业务码处理 |
| 5 | `frontend/src/api.ts:94–118,134–142` 读流和解析失败丢失追踪 ID。联调说明第 13 行要求保留可用追踪信息 | 已保留响应头、meta 或错误信封的 ID |
| 6 | `tests/test_routes.py:33–74` 重建隔离环境。贡献指南第 37 行要求复用根测试夹具 | 已复用。并发测试保留独立临时文件库，以便验证多连接行为 |
| 7 | `README.md:47,51–53,92` 的岗位示例、协议状态、测试收集和分层说明过时。详见领域检查单第 6、7 节 | 已更新 |
| 8 | 三条历史提交缺少动机和影响正文，`84a75df` 标题不符合贡献指南的提交约定 | 保留原历史，本轮未创建提交 |

其余 5 项为设计判断，独立于规范偏差计数。

| 可能的问题 | 原始代码与处理 |
| --- | --- |
| 重复代码 | `tools.py` 多处 `self.focus.model_copy(update=...)` 已收拢到 `_select_category()`、`_present()` |
| 过度访问其他对象 | `service.py` 直接修改 `tools.focus` 的代码移入 `decline_contact()`、`finish()` 和 `remember_question()` |
| 参数成组 | `domain/ports.py` 的 `lead_id, actor_id, admin` 保持原销售授权接口 |
| 仅转发的中间层 | `repositories.py` 的 `return self.leads.get_lead(...)` 保留现有销售仓储边界 |
| 预留抽象 | `hybrid.py` 的 RRF 和本地精排属于营销指南 D7 明确保留的能力，继续仅在独立测试中使用 |

## Spec

以下 10 项按需求审查原顺序列出。

| 序号 | 分类 | 需求与原始偏差 | 处理 |
| --- | --- | --- | --- |
| 1 | 部分实现 | 优化指南 §3.4 要求“多个结果返回带真实 courseId 的候选表”。旧搜索仅精确匹配，重名只给标题 | 完整标题优先，再按字面关键词查询，重名可按序号和按钮选取 |
| 2 | 部分实现 | FR-002 要求“课程名、时长、封面、简介”。旧演示缺单课详情、封面和时长 | 单课与表格复用同一课程组件 |
| 3 | 部分实现 | 营销指南 S11 要求“课程查询已成功时仍能展示已核实的课程表格”“留资可独立完成”。旧模型中断会丢失已执行的动作 | 调用中断后使用已核验结果，登记确认仍由事务产生。模型格式无效仍阻止写入 |
| 4 | 部分实现 | FR-006 要求“人工交接附已选方向及未解决问题”。旧实现可能把上轮无关对话带给人工 | 保存未命中或检索失败的脱敏原问题，区分故障和无证据 |
| 5 | 超出要求 | 用户要求“直接查课程”。同步脚本擅自按一级分类写固定岗位 | 不再生成岗位，不覆盖其他业务已有的方向和岗位列 |
| 6 | 实现有误 | 优化指南 §3.4 要求“上一轮岗位、旧树和分类服务的可用性均不得拦截明确的课程查询” | 课程选择、详情和时长直接调用 `lookup()` |
| 7 | 实现有误 | FR-002 要求“实时调用已有课程系统接口”，契约要求故障提示“课程信息稍后同步”。旧实现禁用了真实域名 | 已接入匿名公开接口，区分成功、空结果、已核实缓存与暂不可用 |
| 8 | 实现有误 | 优化指南要求“已知下架项不得借旧快照恢复”。旧查询混入历史批次和演示课 | 排除无同步时间的记录及旧批次。详情确认移除后，在缓存有效期内屏蔽该 ID。持久化限制见下文 |
| 9 | 实现有误 | 优化指南要求“切换课程后不要遗留旧岗位”。旧实现仅改课程 ID 和标题 | 新课、无匹配和多候选都会清理旧归属，保留拒绝留资状态 |
| 10 | 实现有误 | 优化指南要求“隔离夹具复现 §3.3”。多个测试引用 v5 已不存在的 `be_python`、`be_java` | 真实树测试改用 v5 字符串 ID，合成五行课程只存在于测试替身中 |

## 逐文件变更

所有相对路径均位于 `contexts/sales_assistant`。

| 文件 | 具体改动及目的 |
| --- | --- |
| [application/agent.py](../application/agent.py) | 增加 `list_courses`、`ModelSource` 和 `ModelCallFailed`。复用 `_PLAN_SCHEMA`，区分模型调用中断与输出校验失败 |
| [application/service.py](../application/service.py) | `chat()` 在校验和重放后才取模型，`_act()` 直接处理点击、纯序号和独立长数字 ID，`_reply_text()` 为过期、空结果与故障提供不同答复 |
| [application/tools.py](../application/tools.py) | 删除先查岗位的 `_find_courses()`。`course_detail()`、`duration()`、`choose()` 统一直查。`_present()` 保存真实候选，`search_faq()` 记录未解决问题 |
| [assistant-policy.json](../assistant-policy.json) | 明确分类、全量列表、点名、关键词、课时追问各自的工具和参数 |
| [domain/ports.py](../domain/ports.py) | `Catalog.lookup(query, *, by_id=False) -> CatalogCourses`，用 `items` 和 `degraded` 区分成功空结果和不可用 |
| [domain/rules.py](../domain/rules.py) | 新增 `registration_contact()`，检查归属、拒绝语句以及去重后的手机号和微信数量。脱敏仍处理所有候选 |
| [infrastructure/catalog.py](../infrastructure/catalog.py) | `load_tree()` 解析真实分类，`_remote_list()`、`_detail()` 接入公开接口，`_local()` 只读取最新批次，`_available()` 屏蔽已移除项 |
| [infrastructure/sync_catalog.py](../infrastructure/sync_catalog.py) | 删除 `SUBJECT_PLACEMENTS`。`fetch_courses()` 可按真实父子分类分页，校验分类、页码与总数。`MbzCourse.info()` 统一转换秒数、简介和封面 |
| [infrastructure/repositories.py](../infrastructure/repositories.py) | `table()` 再核对快照中的 `tableId`。`_receipt()` 复用已在事务内完成的归属检查，保留写入前的并发重放校验 |
| [interface/dependencies.py](../interface/dependencies.py) | `service_dep()` 接收 `LazyLLMDep` 并传入 `llm.get`，模型初始化失败不再挡住已完成消息的回执 |
| [frontend/src/App.vue](../frontend/src/App.vue) | 按 `courseId` 关联表格行与课程详情，单课独立展示。选择按钮的无障碍名称带行号 |
| [frontend/src/CourseSummary.vue](../frontend/src/CourseSummary.vue) | 新增课程展示组件。时长缺失时显示待确认，封面加载失败时保留文字 |
| [frontend/src/api.ts](../frontend/src/api.ts) | 增加课程字段。按 `code` 分支，JSON 解析和 SSE 断流时保留可用追踪 ID |
| [frontend/src/api.test.mjs](../frontend/src/api.test.mjs) | 增加错误文案变化、响应头回退、SSE 读流和解析失败测试 |
| [tests/conftest.py](../tests/conftest.py) | 新增售前夹具，显式引入根项目的隔离、数据库、模型及路由夹具，固定离线环境 |
| [tests/model_stub.py](../tests/model_stub.py) | 增加列表、关键词和长数字 ID 决策，改用真实二级分类示例 |
| [tests/test_adapters.py](../tests/test_adapters.py) | 使用 v5 的真实分类和课程 ID 验证超时重试、分类快照回退及正常空响应 |
| [tests/test_consultation.py](../tests/test_consultation.py) | 增加跨分类换课、同名重排、下架、留资归属、FAQ 原问题、歧义联系方式和模型中断测试 |
| [tests/test_routes.py](../tests/test_routes.py) | 验证真实分类 ID、JSON/SSE 降级差异、模型未启动时重放、长 ID 和故障提示 |
| [tests/test_sync_catalog.py](../tests/test_sync_catalog.py) | 覆盖真实路径与筛选体、分页、匿名调用、标题优先级、缓存与下架、详情串号、旧岗位字段保留 |
| [README.md](../README.md) | 更新分层、查询策略、开关、降级、重放与测试说明 |
| [response-copy.md](../response-copy.md) | 改用已核验的 JavaSE 课时示例，增加候选和故障话术 |
| [本报告](consultant-agent-review.md) | 记录两路审查、代码位置、数据核验和验证边界 |

## 验证与限制

| 验证范围 | 结果 |
| --- | --- |
| 售前 Python | 初测 67 项通过、7 项失败。修复后原有 74 项通过，新增 25 项后共 99 项通过 |
| 售前、API、共享、契约和组合层合并运行 | 199 项通过，另有 1 项需显式开启的真实外部联调测试跳过，数字包含售前测试 |
| 完整仓库 Python 套件 | 455 项通过，1 项跳过，包含上述测试。`tests/composition/test_live_mbz_smoke.py` 的练习与考试真实联调未开启。另有 1 条 OpenTelemetry 弃用警告 |
| 售前前端 | Node 测试 11 项通过。`vue-tsc --noEmit` 与 Vite 生产构建通过 |
| 静态检查 | Ruff 检查、格式检查、`git diff --check` 和 7 条依赖分层规则通过 |

本机 `assistant` 环境中 SciPy 1.15.3 的 macOS 14 构建无法加载 `_spropack`。两个依赖向量检索的测试因此失败。改用同版本的 macOS 12 兼容构建，在售前目录内的临时测试环境验证通过，未修改系统或 Conda 环境。前端依赖从 npm 镜像安装到临时副本后执行构建，未保留安装目录和构建产物。

没有改动共享模型、数据库结构、外部分类树、主站前端或现有业务数据库。未运行正式同步或真实留资。模型测试使用替身。生产 MySQL、真实 DeepSeek、VIP 报到和人工渠道均未联调。

共享 `course` 表缺少发布批次、上下架状态和原始分类 ID。本地按最近非空同步批次的 `synced_at` 识别可用数据。实时空结果不会回退，离线时无法确认同步之后的新变动。详情移除标记保存在进程内，缓存过期或重启后，仍需在线查询或重新同步核实。

本次提交记录没有工单引用，审查依据为项目文档与用户确认的需求。如需让后续审查自动关联工单，可运行 `/setup-matt-pocock-skills` 配置工单系统。

**审查汇总**　Standards 共 13 项，其中 8 项规范偏差、5 项设计判断，最严重的是旧岗位降级导致跳过全局查课并污染留资归属。Spec 共 10 项，最严重的是点名、选课和时长查询受旧岗位与分类服务限制。
