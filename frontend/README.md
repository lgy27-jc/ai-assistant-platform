# 码聪学前端

前端使用浏览器原生模块，无需安装 npm 依赖。在仓库根目录用已安装项目依赖的 Python 环境同时启动前端和后端。

```bash
python -m scripts.preview_frontend
```

打开 [码聪学](http://127.0.0.1:5173)。按 Ctrl+C 同时结束两个服务。本地预览默认使用当前工作树根目录的 `ai_assistant.db`，切换工作树后请核对数据源。

登录和头像由学院接口提供。个人中心的课程、练习和学情依赖本地后端。若登录成功后这些页面同时提示无法连接，可访问 [后端健康检查](http://127.0.0.1:8000/health)。若只有前端在运行，在同一工作树单独启动下面的后端即可，随后在页面点击「重试」。

### 分开启动

需要分开调试时，在两个终端分别运行以下命令，无需同时运行上面的联合启动命令。

```bash
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

```bash
python3 -m scripts.preview_frontend --frontend-only
```

访问 [码聪学](http://127.0.0.1:5173)。首页和课程页可通过右下角的「小聪」咨询，个人中心提供我的课程、小聪助教、两种练习和学情分析。

本地预览禁止缓存页面、脚本和样式，图片和字体仍可缓存。以前用 `http.server` 打开的标签页，切换预览服务后请重新载入一次。入口页的导入映射让浏览器在升级时跳过旧版模块缓存，包含间接依赖。

## 联调

- [config.js](config.js) 仅使用 `live` 模式。静态服务端口为 `5173` 时请求同一主机的 `8000` 端口，其他端口通过当前站点的 `/api/v1` 路径请求，适配仓库的 Nginx 代理。跨域开发时，后端的 `CORS_ORIGINS` 需允许前端来源。
- 首页和课程展示允许直接访问。个人中心通过后端 `POST /api/v1/auth/login` 登录，刷新后用 `GET /api/v1/auth/me` 校验会话。个人中心请求携带 Bearer 令牌，并使用后端返回的学员 ID。头像和学习时长由学院接口提供。本地预览忽略缓存的旧接口地址，其他端口可通过 `mabangzhi:settings` 的 `baseUrl` 配置后端地址。
- 「记住我」默认不勾选，登录状态保存在当前标签页的 `sessionStorage` 中。勾选后改用有效期为 7 天的 Cookie，刷新不会延长有效期。登录页不保存密码，退出登录或服务端确认会话失效时清除登录状态。
- 「我的课程」和两种练习通过 `GET /api/v1/practice/courses` 读取登录学员的已购列表。后端登录后同步购买记录，读取时使用本地 `student_course`。未交卷查询和续答也按令牌验证身份。
- 小聪助教通过 `POST /api/v1/teaching/ask` 提问，咨询助手通过 `POST /api/v1/sales/chat` 咨询。页面默认请求 SSE，收到 `delta` 后在同一气泡里追加文字，收到 `done.data` 后再展示课件出处、课程选项或登记结果。向上滚动阅读时暂停自动跟随。两种请求都能读取普通 JSON 响应。
- 售前联调时可在网址中加 `?salesTransport=json`，例如 [JSON 咨询页](http://127.0.0.1:5173/?salesTransport=json#home)。该参数只影响咨询助手。模型、检索和课程数据准备见[售前说明](../contexts/sales_assistant/README.md)。
- 在仓库根目录运行 `node --test frontend/*.test.mjs` 检查接口参数、登录、错误处理、连续选课、时长边界和批改结果。使用 Node.js 22.13 或更新版本，无需启动后端。

## 首页与课程展示

[首页](http://127.0.0.1:5173/#home) 和 [全部课程](http://127.0.0.1:5173/#courses) 共用一个滚动页面。[切屏逻辑](landing-paging.js) 以导航栏下方可见高度的一半为分界。滚轮和触控板按同一次手势的净位移计算，超过半屏就顺势滑向目标页，惯性滚动不会重启动画。手势结束前回拉到半屏以内，或滑动未超过半屏时停下，都会回到原页。触摸屏按松手位置判断。点击导航可直接切换。内容超过一屏时仍可在页内滚动。系统开启「减少动态效果」时保留距离判断，跳过过渡动画。

桌面端在右侧选择课程方向，了解学习内容和应用场景。左侧在「课程列表」标题下方按二级分类筛选，筛选栏下方每页展示六门课程。手机上先选方向和分类，窄屏每页显示四门。切换方向时分别保留分类和页码。点击封面或课名打开详情，查看课程介绍、已公布的课时数和时长。支持通过 `#courses/<课程 ID>` 直接打开，点击关闭按钮、弹窗外部或按 Esc 返回列表。

[入场与分类过渡](landing-motion.js) 根据两屏的可见范围触发，当前屏完全离开后才允许重新入场。切换课程方向、二级分类或页码时立即更新可操作的内容，旧内容只保留短暂的淡出效果。同排相邻的课程滑到新位置，跨行的课程淡出后再入场。开启「减少动态效果」时直接显示结果。

### 更新公开课程目录

页面读取 [sales-courses.js](sales-courses.js) 静态快照，用于公开课程展示，也在已购课程缺失标题时按编号补充课名。使用 Node.js 22.13 或更新版本在仓库根目录执行：

```sh
node frontend/export-courses.mjs
```

默认从 `https://www.mbz-edu.cn` 的 `getAllSubject` + `getFrontCourseList` 抓取真实分类和课程，生成前端快照。课程 ID 保持字符串，分类名来自学院真实接口（例如「大模型算法开发岗」「Java基础」）。需要离线从本地缓存导出时，可传入 SQLite 路径：

```sh
node frontend/export-courses.mjs contexts/sales_assistant/sales-demo.db
```

导出脚本不向浏览器暴露数据库文件。二级分类缺失时，课程仍出现在所属方向的「全部」中。无法匹配一级方向的课程归入「其他课程」。未提供时长的课程显示「时长暂未公布」。

[landing.css](landing.css) 管理两屏排版、遮罩和动效，[styles.css](styles.css) 管理导航、表单和咨询窗口。系统选择减少动态效果时跳过飞行、入场动画和视差。在首页或课程展示页打开或刷新时，小聪会欢迎用户，用户开始滚动或操作页面后欢迎语收起，仍可点击小聪对话。

## 个人中心

[个人中心](http://127.0.0.1:5173/#center) 默认打开[学情分析](http://127.0.0.1:5173/#center/analytics)。布局和主题集中在 [center.css](center.css)。桌面端使用左侧导航，手机和平板将导航放在底部。长内容在窗口内滚动，输入框和主要操作按钮留在可见区域。个人中心所有页面均隐藏小聪和欢迎提示。返回首页或课程展示页后，可重新打开助手继续对话。

- [用户信息](http://127.0.0.1:5173/#center/profile) 使用学院 `getMemberInfo` 返回的头像、昵称、脱敏手机号、学员 ID 和注册日期。缺少头像时使用默认图标。弹窗打开时分别查询 `getUcenterInfo` 的今日、本周、本月学习时长和学情分析的课程数、总课时、正确率及最近练习时间。两部分可以单独重试。总课时来自课程目录，不代表看完的视频数。退出登录后回到首页。
- 小聪的开场白使用带头像的对话气泡。小聪和小聪助教都支持 Enter 发送、Shift + Enter 换行。中文输入法选词时按 Enter 不会发送。小聪停靠后，光束从小聪所在的一侧扫出欢迎框。点击「开始咨询」，欢迎框收回，咨询窗口以同样的投影效果展开。光束和网格随即淡出。收起时沿原路返回，连续点击可从当前进度反向播放。系统开启「减少动态效果」时直接开关。点击小聪、最小化按钮或按 Esc 收起，再打开可继续之前的对话和草稿。点击窗口外侧或关闭按钮会结束当前会话并清空草稿。再打开时使用新的会话 ID，之前的回复不会进入新会话。点击课程详情或留资表单的遮罩只关闭该弹窗。右上角的展开按钮可放大窗口，再点一次还原。超长回复从开头显示。
- 小聪回复「我想学编程」和「零基础应该学什么？」时，入门建议下方会列出当前可选的课程方向，支持点击、回复序号或名称。所有售前消息都隐藏参考资料、FAQ 标题及版本号。助教答疑仍展示课件出处。
- 问小聪「有什么课程」时，会沿用本次会话中已选的方向和分类。尚未选择时依次引导选择方向和分类，选好后只列该分类下的课程。方向和分类以带序号的列表展示，支持整行点击或回复序号、唯一名称。长课名自动换行，简介预览最多显示 36 字、两行。点课程缩略图或文字只打开完整介绍。点击列表或详情窗口内的「选择这门课」可发送选课意向。窄屏下，列表中的选课按钮移到课程简介下方。也可以回复序号或唯一课名选课。超过 5 项时可展开剩余选项。课程封面、简介和时长按课程 ID 对应。遇到空分类或查看单门课后，如果原列表仍有其他可选项，可点「返回选项」换选。联系顾问或登记联系方式成功的回复中不显示这个按钮，仍可按原序号换选。
- 「返回选项」和「联系顾问」使用白底按钮，「填写联系方式」使用蓝底按钮。点击「联系顾问」发送「我要联系顾问」，小聪直接显示顾问电话，无需访客先填写个人信息。已登记或已拒绝的访客不会被重复邀请。「填写联系方式」打开空白表单。姓名必填，联系电话和微信号至少填写一项，备注选填。收到成功回执后，原气泡更新为「我刚刚提交了联系方式！」。表单提交保留聊天草稿，姓名、电话、微信和备注均不显示在聊天记录中。
- 两位助手发送失败时（包括模型鉴权失败、限流、断网、超时和无效回复），保留原问题。售前小聪提示“抱歉，小聪正在维修中。您的问题还在，稍后点「重新发送」就好。”助教仍提示“小聪正在维修中，请稍后重试”。点击「重新发送」会重试原问题，保留输入框中未发送的新内容。其他页面按操作显示提示，保留登录过期和每日练习限额等信息。售前请求断流或网络失败时，重发沿用原 `clientMessageId`，已登记的线索不会重复提交。服务端标记为 `retryable` 的已完成查询使用新消息 ID 重新查询。请求编号仅供排查，页面不展示接口错误原文。
- 小聪助教在后台检查课件预热状态。刷新后可以直接输入问题、选择示例或查看历史。首次提交时如果课件仍在准备，会显示「正在努力加载中······」，就绪后自动发送一次并切换到「小聪正在思考······」。等待期间离开助教，尚未发送的问题会回到当前页面会话的输入框。
- [我的课程](http://127.0.0.1:5173/#center/courses) 展示已购课程，右上角的「购买课程」通往全部课程页。课程与身份来自真实登录：联调时请求 `GET /api/v1/practice/courses?studentId=…`（studentId 取 `/auth/me` 返回的码帮主身份），打开目录时通过 `available-videos` 的 `scope=course` 获取课时。
- [小聪助教](http://127.0.0.1:5173/#center/teaching) 在宽屏显示会话列表。窄屏可点「会话历史」切换，按 Esc 或点「返回对话」回到输入框。点任一会话右侧的删除按钮，核对标题后可确认删除。删除当前会话会回到新会话，删除其他会话会保留当前对话和草稿。
- [自主练习](http://127.0.0.1:5173/#center/practice) 先在已购课程列表中搜索或选择课程，进入视频列表后按原顺序连续选取总时长为 45–120 分钟的视频。可从两端扩展或取消选择，也可直接清空。选课不足 45 分钟时显示还差的时长。视频超过 8 节时可按标题或摘要搜索，筛选不会清空勾选。过长的标题和摘要可通过行末箭头展开。
- [章节练习](http://127.0.0.1:5173/#center/chapter) 在列表中选章节后查看视频介绍，通过 `chapter-exam` 提交整章摘要。单章模块显示课程名称，含多章的课程点开后在列表中展开各章。两种练习返回列表时保留搜索词和滚动位置，作答历史按 `practice` 和 `chapter_exam` 分开查询。
- 两种练习生成题目时，按钮旁会显示小聪头像和已等待的秒数。生成结束或请求失败时计时消失，重试从零开始。若服务端确认今日次数已用完，弹窗会显示该类练习的用量和恢复时间（次日北京时间零点）。接口未提供用量时省略数字。关闭弹窗保留当前选择，也可点「查看作答历史」回顾同类练习。两种练习的次数分别计算。
- 两种练习至少答一道题后，点击「提交作答」会弹窗显示答题进度，点「确认提交」才会交卷。点「继续作答」、关闭弹窗、点击外侧或按 Esc 都会保留答案和当前题号。
- 两种练习都固定保留「开始练习」和「作答历史」两个入口。交卷后单独显示本次批改结果。「返回」回到开始本次作答的页面，从作答历史续答时回到历史列表。「再做一套」回到原来的选择页，确认后才会再次出题。「查看作答历史」打开记录列表，点「回顾」可查看对应试卷的答案和解析。
- 交卷结果和历史回顾先展示「参考答案」，再展示「我的答案」。选择题按原题列出选项，只勾选正确项。已批改的作答旁显示绿色对勾或红色叉号，待批改题目不显示对错。
- 两种练习在生成后即由服务端保存原题。进入「开始练习」或「作答历史」可点「继续作答」取回未交卷的试题，不重复出题或扣次数。作答和切题时按学员、练习类型与试卷编号自动在当前浏览器保存答案和题号。仅自主练习显示「保存并退出」和本机保存状态。刷新、重新登录及提交失败均保留已保存的进度，交卷成功后只清除该卷草稿。换浏览器或清除站点数据后只能恢复原题。
- [学情分析](http://127.0.0.1:5173/#center/analytics) 使用学情接口的总体正确率和主观题得分率。章节正确率按有作答的日期绘制，每组最多 8 个作答日，默认选中有趋势数据的优先复习章节。复习建议使用接口返回的累计正确率，未列出薄弱章节时可比较各章最近一个作答日的表现。
- 「题型得分率」在页签下方选择练习，按需读取作答历史和所选练习的批改详情。各题型按实得分之和除以对应满分之和，从低到高排列，保留失分题号、反馈和解析。待评题不计分。报告底部只展示统计说明。暂无作答或尚无有效评分时提供两种练习入口，学习时长可在「用户信息」中查看。

## 视觉资源

页面图片和字体都在 [assets](assets/) 下。「全部课程」的四个方向使用 [B 版矢量图标](assets/directions/)。「全部课程」列表与详情、「我的课程」、「自主练习」和「章节练习」按课程 ID 共用[课程主题封面](course-cover.js)，左侧标题、渐变底色和点阵由页面排版，右侧直接叠放带投影的 [A 版透明物件](assets/course-objects/)。素材以课程 ID 命名，更新课程顺序不会改变配图。新增课程可在封面映射中登记短标题和配色，添加对应的透明 WebP。尚未配图的课程可使用学院的 HTTPS 封面或本地备用插画。公开目录以外的已购课程可使用接口封面，展开的章节沿用所属课程的封面。

- 标题使用 [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC) 的 900 字重子集 [noto-sc-heavy.woff2](assets/noto-sc-heavy.woff2)，附 [SIL OFL 许可证](assets/NotoSansSC-OFL.txt)。新标题中未收录的字符由系统字体补齐。
- 导航栏、页脚和助教跳转页共用[「聪」字横版标志](assets/brand.svg)，字标已转为矢量路径。浏览器标签页使用[简化图标](assets/favicon.svg)和[多尺寸 ICO](favicon.ico)，添加到主屏幕时使用[方形图标](assets/apple-touch-icon.png)。
- 个人中心的[我的课程](assets/my-courses.svg)、[小聪助教](assets/teaching.svg)、[自主练习](assets/practice.svg)、[章节练习](assets/chapter.svg)、[学情分析](assets/analytics.svg)、[用户信息](assets/profile.svg) 图标均为手写 SVG。
- 首页「从草图到代码」使用[书桌底图](assets/desk.webp)和[同步绘图](hero-art.js)。[首页交互](home-hero.js)在首次进入和刷新时从斐波那契螺旋、科赫雪花、递归树、汉诺塔、旋转花纹中随机选一版。同一标签页每轮五版各展示一次，换轮时避开上一版。浏览器禁用标签页存储时，每次独立随机。点击电脑屏幕可暂停、继续或重播 12 秒动画，离开首页会暂停。重播、调整窗口和站内往返保留当前版本。开启「减少动态效果」时直接显示完成图。更换底图时需要重新标定电脑屏幕的四角。
- [海边校园插画](assets/learning-hero.webp)仍用于个人中心横幅。课程封面保留透明通道，分类头像从对应封面裁切。变更资源时同步更新 [课程目录](course-catalog.js)。

| 课程 | 封面 | 头像 |
| --- | --- | --- |
| Python 基础 | [查看](assets/course-python.webp) | [查看](assets/python-portrait.webp) |
| Web 前端 | [查看](assets/course-web.webp) | [查看](assets/web-portrait.webp) |
| Java 后端 | [查看](assets/course-java.webp) | [查看](assets/java-portrait.webp) |
| 数据库基础 | [查看](assets/course-database.webp) | [查看](assets/database-portrait.webp) |

个人中心的场景图用 ImageGen 一次生成，分成 [图书馆窗台](assets/teaching-scene.webp)、[编程桌](assets/practice-scene.webp) 和 [海边灯塔](assets/analytics-scene.webp) 三幅横图，均为 1536 × 335 像素。标题和按钮由页面独立渲染。

<details>
<summary>个人中心横图的生成提示词</summary>

> A landscape 3:2 triptych consisting of THREE separate panoramic Japanese hand-painted 2D anime background paintings stacked vertically as three horizontal strips, each occupying exactly one third of the height edge-to-edge and spanning the entire canvas width (each strip is a very wide 4.5:1 banner). NO border, dividers, text, lettering, labels, people or UI. They will be used as headers in a summer coding academy website. Each is an art-directed animation film still of a different corner of the SAME sunny coastal campus. Use confident brushwork in fluffy hand painted white cumulus, atmospheric perspective, fine dark-blue ink details on the foreground, hard edged cel shadows, graphic shapes, natural imperfections and the joy of a breezy summer afternoon. NOT photoreal or digital airbrush or shiny CGI. CRITICAL composition each strip: keep the ENTIRE LEFT HALF very light, pale sky or soft wall, EMPTY with plenty of quiet negative space. All interesting objects and details are clustered near x=76% and on the right. Horizontal horizon. Keep focal point in the center height of each strip, away from seams.
> TOP THIRD: sky-blue morning on a breezy seaside library windowsill with a short stack of old blue and apricot hardcover textbooks, open book, rounded cobalt blue headphones leaning on the books, sheer white curtain and green leafy branches on the far right. Bright blue sea, distant blue hills and summer sky through open classroom window.
> MIDDLE THIRD: late golden afternoon, very pale warm peach and butter yellow palette, art studio programming desk, open dark slate laptop with one tiny white </> symbol on the back lid, sketchbook with yellow pencil, a pencil cup and one orange on far right, overlooking a sunset orange campus, diagonal sunbeams, windblown sheets of paper.
> BOTTOM THIRD: luminous turquoise sea green summer day, tranquil wide vista of the bay seen from the school, white and navy lighthouse with a tiny red cap on a rocky green headland on the right, white seabirds, tiny white sailboat, reflections on sparkling turquoise sea. A very distant city across the bay. All three strips have the same exact height, no internal white margins.

</details>

<details>
<summary>海边校园与课程插画的生成提示词</summary>

**海边校园**

> Create a single very wide panoramic 2.15:1 original hand-drawn Japanese anime summer campaign key visual, edge to edge illustration, no lettering. Scenic and exhilarating, like an exquisitely art-directed coming-of-age animated cinema poster. A breeze above a bright coastal campus in a seaside hill city, seen from a high rooftop. COMPOSITION IS CRITICAL: the LEFT 45% must be uninterrupted vivid medium-deep ultramarine blue open sky with almost no detail, for a white website heading to be overlaid later. Rich blue sky all the way down at left to 68% height, then sliver of sparkling cerulean sea, cobalt headlands and distant white rooftops along the very bottom. On the RIGHT half only, one very prominent, expressive young adult female programmer seen waist-up in a low angle close shot. Her face centered at x=70%, y=37%, looking back toward the viewer over her shoulder with an eager open smile, short midnight navy bob swept dramatically to the right by wind, two small yellow hair pins, golden brown eyes. A nice silhouette against a huge pearly-white sunlit summer cumulus cloud bank on the right. She wears a loose white hooded windbreaker with bold royal blue panels, gold zip pulls and orange lining, navy headphones around her neck, blue straps. Under one arm she hugs a closed dark navy slim laptop to her chest, with a tiny white </> decal and a single orange shooting star sticker. Crop at waist, believable relaxed anatomy, no gesture. On the far right wind whips a long yellow ribbon flying off frame, thin metal rooftop railing in foreground and the coastal town far below; two small hand-drawn white gulls and one diagonal contrail high up. No robot. Highly distinctive traditional 2D cel illustration, strong silhouette, crisp tapered dark indigo ink drawing, big decisive graphic shadow shapes, restrained palette, a few broken dry brush textures in the painted background, believable atmospheric perspective, warm natural sunlight, evocative artbook print. Keep natural asymmetry and character. Avoid 3D, CG, plastic airbrush, shiny skin, lens flare, particles, clutter, overly intricate costume, text, typography, lettering, watermark, logos, frame, UI or montage. A single stunning unified painting in wide landscape format.

**Python、Java 和数据库封面的共用前缀**

> A new wide 3:2 standalone character cutout illustration, on a fully TRANSPARENT alpha background, for a programming course. Appealing Japanese summer animation drawing style. No sky scene, no environment. Original 2D character key art from a bright coastal coding club, with graphic tapered navy ink contours, expressive eyes, flat cel painted shadows, creamy sunlit highlights and a few brushstrokes, hand drawn animation artbook quality, irregular and lively. The character plus objects must make a single large readable dynamic diagonal silhouette, like a carefully cut paper illustration. Think of a low-angle splash composition with strong foreshortening, visual storytelling, and bold clean negative shapes on the outer edges. Place face near x=53%, y=30%, hair fully in frame. Subject fills wide image most of the way to all edges, with a little breathing room on top and sides, no border. Do NOT include a backdrop, rectangles behind subject, background scenery, glow, ground shadow, labels, readable words, frame, watermark, text or UI overlay. No 3D render, glossy CGI, lighting effects, generic stickers, sparkles or complex greebles. Correct human anatomy, strong intentional graphic design, simple props.

**Python 基础**

> The Python workshop. Waist-up, a delighted young adult East Asian woman programmer, warm short chestnut hair in a messy high ponytail, small blue hairpins, round amber spectacles, vivid marigold oversized athletic hoodie and white shirt. Leaning forward at a dark blue laptop on a desk, looking toward a friendly sky-blue cartoon python with a butter yellow belly and a forked tongue. The big cute python is coiled in a sweeping curve around the laptop and up at the left like a huge blue letter S. The woman rests her cheek in one hand, elbow on desk, other hand hidden by open laptop. The rear of the open laptop lid is facing us in the foreground, decorated with a single yellow paper plane decal. A few books to right, yellow pencil, a coffee mug. A lively warm moment. No other people or animals.

**Java 后端**

> Server engineering workshop. Waist-up, one handsome, slightly tousled black-haired young adult man programmer in a cropped red-orange tech jacket, white tee and large grey headphones around his neck. Sits on the edge of an orange server rack, leaning forward to show us one bright orange ethernet cable with a clear RJ45 plug in his gloved hand in the foreground; cable forms a large swooping arc around his shoulder, ends in a short stack of three boldly foreshortened dark navy rack servers with simple orange LED lights at left. Subtle confident smirk. One white cup of coffee on the rack at left. Strong graphic silhouette. Vermilion, orange, dark charcoal and cream palette. No other characters.

**数据库基础**

> Database workshop. Waist up, a calm, clever young adult male archivist with tousled silvery light teal hair, dark round glasses, rolled-up cream overshirt over a sea-green hoodie, navy messenger bag. He holds a stack of yellow and green index folders under one arm and examines a single paper punch card with the other hand. A dynamic wave of a few flying cream punched computer cards sweeping around him. Large open aqua retro library filing cabinet with drawers and a stack of three iconic dark teal database cylinder disks on it in foreground left, slight perspective tilt. Forest green, turquoise, mint, butter yellow, navy and cream palette. No coffee, no other characters.

**Web 前端（独立提示词）**

> One landscape 3:2 transparent cutout illustration. Original Japanese anime summer key art, waist-up of an energetic young adult web designer with windswept coral-pink bob hair, chunky white headphones, purple vest and white blouse. She's holding a pen stylus and drawing on a big tilted tablet at her desk, smiling. Two playful, boldly foreshortened browser windows behind her with stylized pastel landscape designs and one white cursor arrow. The artwork forms a dynamic wide silhouette, face near top center, hair fully in frame. Fresh flat hand-painted cel shadows, confident indigo ink outlines, cream and peach highlights, expressive detailed artbook style. No backdrop, no other characters, no type, no text, no glow, no outlines around the cutout, no logos. Transparent alpha background.

</details>

## 咨询机器人

「小聪」是 [index.html](index.html) 中的分层 SVG。纸飞机、围巾、表情、手臂和推进器分别由 [styles.css](styles.css) 控制。首次进入页面时，[consultation-flight.js](consultation-flight.js) 负责整段飞行。停靠后小聪会悬浮、眨眼，鼠标悬停或键盘聚焦时会挥手，打开对话时会点头。系统开启「减少动态效果」后保留静态表情切换。

[ui.js](ui.js) 里的 `loadingIndicator()` 和两个助手的消息署名共用 `#xc-helmet`。学情、已购课程、练习列表等页面在内容区居中显示微笑头像。「inline」模式在历史记录、课时弹窗等空间较小的区域原位显示。「thinking」模式用于两个助手等待回复时的三点表情。两种文案的汉字和六个圆点从左到右依次弹起，开启「减少动态效果」后保持静止。

在首页咨询窗口等待回复时，`aria-busy` 让挂件和标题头像显示三个提示点，历史消息的头像保持静止。[consultation.js](consultation.js) 按挂件位置和可用空间放置窗口，打开后仍可点击小聪收起窗口。小屏课程页只显示文字按钮，动效从按钮中心开始。
