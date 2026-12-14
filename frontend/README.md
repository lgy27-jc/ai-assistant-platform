# 码聪学前端

前端使用浏览器原生模块，无需安装 npm 依赖。在仓库根目录用已安装项目依赖的 Python 环境启动后端，另开终端启动前端。

## 页面
| 文件 | 说明 |
|---|---|
| index.html | 个人中心：基本信息、学习状态、最新动态、侧栏导航 |
| login.html | 码帮主学院账号登录；写入本地学习数据 |
| courses.html | 本地课程快照：课程图片/封面来自本地 media |
| account.html | 码帮主学院已购课程 / 账号登录（A 方案账户页） |
| practice.html | 自主练习：选视频、生成题目、作答、判分 |
| practice.html?mode=chapter | 章节考试 |
| teaching.html | 智能助教：真实课件检索 + DeepSeek |
| analytics.html | 学情分析 |
| consultant.html | consultant-agent 售前顾问 |

访问 [码聪学](http://127.0.0.1:5173)。首页和课程页可通过右下角的「小聪助手」咨询，个人中心提供我的课程、智能助教、两种练习和学情分析。

## 联调

- [config.js](config.js) 默认使用 `live` 模式。静态服务端口为 `5173` 时请求同一主机的 `8000` 端口，其他端口通过当前站点的 `/api/v1` 路径请求，适配仓库的 Nginx 代理。跨域开发时，后端的 `CORS_ORIGINS` 需允许前端来源。
- 默认联调学员为 `stu_1`。在 `live` 模式下，`5173` 预览只从 `mabangzhi:settings` 读取学员 `studentId`，忽略旧的后端地址。其他端口仍可通过该设置覆盖 `baseUrl`，地址不带 `/api/v1`。清除此项并刷新可恢复默认值。当前后端没有登录和用户资料接口，用户信息根据学员标识和学情接口展示。
- 「我的课程」和两种练习都从 `GET /api/v1/practice/courses` 读取已购列表。后端需要配置 `MBZ_TOKEN` 或 `MBZ_MEMBER_MOBILE` 和 `MBZ_MEMBER_PASSWORD`。课程归属由后端的课程系统账号决定，切换学员 ID 不会切换该账号。凭据仅放在后端。未配置时显示服务端错误和请求编号，可在配置后重试。
- 小聪助手使用 `POST /api/v1/sales/chat` 的 JSON 响应，支持方向、岗位和课程选择，重试同一消息时复用 `clientMessageId`。当前后端仅在 `ENVIRONMENT=dev` 且使用 SQLite 时开放该接口。本地可设 `SALES_FAQ_MODE=markdown`。模型、检索和课程数据准备见[后端说明](../README.md)。
- 需要离线演示时，在 [config.js](config.js) 将 `mode` 显式改为 `"demo"` 并刷新。演示模式使用本地样例和浏览器存储，联调出错时不会自动切换。
- 在仓库根目录运行 `node --test frontend/api.test.mjs` 检查接口参数和异常处理。使用 Node.js 22.13 或更新版本，无需启动后端。

## 首页与课程展示

[首页](http://127.0.0.1:5173/#home) 和 [课程展示](http://127.0.0.1:5173/#courses) 共用一个滚动页面。插画下方第一行展示一级方向，第二行展示该方向的所有课程和当前选中状态。点击方向即可切换，返回时保留该方向上次选中的课程。支持点击课名、左右箭头、方向键、横向滚动课程栏或在封面上滑动切换课程。左右切换时课名平滑滚动，选中下划线随之移动。开启系统「减少动态效果」后直接切换。「课程大纲」展示现有课程信息，暂无章节时会说明。「咨询这门课」将课程名填入小聪的输入框。

### 更新公开课程目录

页面读取 [sales-courses.js](sales-courses.js) 静态快照，用于公开课程展示，也在已购课程缺失标题时按编号补充课名。使用 Node.js 22.13 或更新版本在仓库根目录执行以下命令，仅导出指定 SQLite 数据库中 `course` 表的公开字段。数据库位于其他工作树时，最后一个参数可使用绝对路径。

```sh
node frontend/export-courses.mjs contexts/sales_assistant/sales-demo.db
```

导出脚本只读访问数据库，按 `sort_order` 和 `course_id` 排序。课程按 `direction` 直接分组，名称沿用 `title`。`job` 用于大纲和咨询中的岗位说明。无一级方向的记录保留在快照中，可按完整课名在演示咨询中查询。数据库更新后重新导出并刷新页面即可。只需对外提供前端目录，数据库文件留在原处。

[landing.css](landing.css) 管理两屏排版、遮罩和动效，[styles.css](styles.css) 管理导航、表单和咨询窗口。系统选择减少动态效果时跳过飞行、入场动画和视差。在首页或课程展示页打开或刷新时，小聪助手会欢迎用户，用户开始滚动或操作页面后欢迎语收起，仍可点击小聪对话。

## 个人中心

[个人中心](http://127.0.0.1:5173/#center) 的布局和主题集中在 [center.css](center.css)。桌面端使用左侧导航，手机和平板将导航放在底部。长内容在窗口内滚动，输入框和主要操作按钮留在可见区域。个人中心所有页面均隐藏小聪助手和欢迎提示。返回首页或课程展示页后，可重新打开助手继续对话。

- 「用户信息」显示当前头像、学员身份和学员 ID。打开时读取学情分析中的学习课程数、已学视频数和最近学习时间。桌面端从侧栏下方打开，手机和平板可点击右上角的用户图标。
- [我的课程](http://127.0.0.1:5173/#center/courses) 展示已购课程。演示学员 `stu_1` 有 Python 基础和 Web 前端两门课。联调时请求 `GET /api/v1/practice/courses?studentId=…`，打开目录时通过 `available-videos` 的 `scope=course` 获取课时。需使用已挂载上述路由并配置课程系统账号的后端。当前接口按后端配置的账号查询，`studentId` 用于日志。切换学员 ID 不会切换该账号。
- [智能助教](http://127.0.0.1:5173/#center/teaching) 在宽屏显示会话列表。窄屏可点「会话历史」切换，按 Esc 或点「返回对话」回到输入框。
- [自主练习](http://127.0.0.1:5173/#center/practice) 可选择总时长为 45–120 分钟的已学视频出题。视频超过 8 节时可按标题或摘要搜索，筛选不会清空勾选。过长的标题和摘要可通过行末箭头展开。
- [章节练习](http://127.0.0.1:5173/#center/chapter) 按课程和章节出题，沿用 `chapter-exam` 接口。两种练习分别保留进度，作答历史按 `practice` 和 `chapter_exam` 分开查询。刷新页面会清空未提交的答案，已提交的记录可逐题回顾。
- [学情分析](http://127.0.0.1:5173/#center/analytics) 用「—」标示暂无成绩。完成练习后显示章节正确率和复习建议。

## 视觉资源

演示用图片和字体都在 [assets](assets/) 下。联调时「我的课程」优先使用接口返回的课程封面。

- 标题使用 [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC) 的 900 字重子集 [noto-sc-heavy.woff2](assets/noto-sc-heavy.woff2)，附 [SIL OFL 许可证](assets/NotoSansSC-OFL.txt)。新标题中未收录的字符由系统字体补齐。
- [纸飞机](assets/brand.svg) 与个人中心的 [助教](assets/teaching.svg)、[自主练习](assets/practice.svg)、[章节练习](assets/chapter.svg)、[学情](assets/analytics.svg) 图标均为手写 SVG。
- 插画由内置 ImageGen 生成，打包成 WebP。首页使用 [横版](assets/learning-hero.webp) 和 [竖屏裁切版](assets/learning-hero-mobile.webp)。课程封面保留透明通道，分类头像从对应封面裁切。变更资源时同步更新 [课程目录](course-catalog.js)。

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
<summary>首页与课程插画的生成提示词</summary>

**首页**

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

使用内置 ImageGen 生成 [透明 WebP 挂件](assets/course-robot.webp)，CSS 提供待机和点击动效。生成提示词如下。

> Create a FRONT-ON FULL-BODY STANDING robot sprite for a draggable course chat widget. Use the attached reference for character identity and design only, change the original seated stance to standing upright on two legs. Both feet flat and pointing forward, toes visible, legs straight down under the torso, distinct lower legs between hips and feet, arms hanging relaxed at either side. Full head and both feet visible. Direct front view, both eyes aligned horizontally and both ear caps equally visible, no head tilt or 3/4 turn. Preserve the character's ivory round helmet, deep navy glass visor with two ice-cyan pill eyes and a tiny cyan smile, circular cyan ear accents, compact ivory body and blue-lavender cel shading. Keep the compact cute proportions, with a large head and clearly silhouetted legs. Polished anime cel-shaded art, clear at 90 pixels. Centered and upright on a square canvas with a very thin transparent margin around the subject. Truly transparent alpha behind subject, no scenery, chair, pedestal, floor, shadow plane, text, logos, or interface.
