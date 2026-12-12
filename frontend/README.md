# 码帮智前端

在仓库根目录启动静态服务。前端使用浏览器原生模块，无需安装 npm 依赖。

```bash
python3 -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

访问 [http://127.0.0.1:5173](http://127.0.0.1:5173)。默认使用演示学员 `stu_1`。在个人中心可离线体验助教答疑、练习、章节考试、批改回顾及学情分析。助教历史和已完成练习保存在当前浏览器中。点击右下角机器人打开课程咨询，可拖动机器人或窗口标题栏。演示对话和评分使用本地示例。

## 联调

1. 按仓库根目录的说明启动已挂载业务路由的 FastAPI 服务。
2. 在「个人中心」打开「接口设置」，选择「联调模式」。
3. 填写后端地址（例如 `http://127.0.0.1:8000`，无需添写 `/api/v1`）及测试学员 ID。课程选择默认使用仓库的演示课程 ID，也可填写接口环境已有的课程 ID，多个 ID 用逗号分隔。

网络层遵循 [API 契约](../docs/api-contract.md) 并识别更新后的批改学员 ID 字段。联调模式直接发请求并显示接口错误与请求编号。若 FastAPI 限制跨域，需要允许前端服务的来源（例如 `http://127.0.0.1:5173`）。学员 ID 是本地联调输入，正式环境需接入平台登录态。

## 首屏插画

内置 ImageGen 生成原创插画，页面使用桌面和移动端两份 WebP。提示词如下。

> Original wide 2.35:1 anime science-fiction key visual for the Chinese programming education website Ma Bang Zhi. Soft cinematic lighting, hand-drawn detailed premium contemporary cel shaded animation. At right of center (x=72%) an original college-age East Asian female programming student with short dark indigo hair and a pale blue sporty jacket, sitting on the edge of a futuristic workstation, head turned toward camera, accompanied by one rounded small ivory study robot with a simple cyan face. Electric blue abstract orbit wrapped around an enormous translucent opening and closing curly-brace sculpture built out of inlaid luminous glass in the far right background. Midnight indigo empty negative space over the leftmost 45% for separate white HTML heading, blend naturally with #10152e. Right background is a richly layered deep blue digital library, thin schematic grid, faint soft cosmic clouds. Sharply composed landscape promotional key art, indigo shadows, ice cyan highlights, pale periwinkle, small amber accents. The hero scene is wide with breathing room at all edges. Keep the faces at y=42%, no cut heads. No text, no words, no readable characters besides the abstract brace shapes, no watermark, no logos, no UI mockup. Distinct original character and world design.


## 咨询机器人

使用内置 ImageGen 生成 [透明 WebP 挂件](assets/course-robot.webp)，CSS 提供待机和点击动效。生成提示词如下。

> Create a FRONT-ON FULL-BODY STANDING robot sprite for a draggable course chat widget. Use the attached reference for character identity and design only, change the original seated stance to standing upright on two legs. Both feet flat and pointing forward, toes visible, legs straight down under the torso, distinct lower legs between hips and feet, arms hanging relaxed at either side. Full head and both feet visible. Direct front view, both eyes aligned horizontally and both ear caps equally visible, no head tilt or 3/4 turn. Preserve the character's ivory round helmet, deep navy glass visor with two ice-cyan pill eyes and a tiny cyan smile, circular cyan ear accents, compact ivory body and blue-lavender cel shading. Keep the compact cute proportions, with a large head and clearly silhouetted legs. Polished anime cel-shaded art, clear at 90 pixels. Centered and upright on a square canvas with a very thin transparent margin around the subject. Truly transparent alpha behind subject, no scenery, chair, pedestal, floor, shadow plane, text, logos, or interface.

## 课程展示

首页「浏览课程」进入四门演示课程的展示区。左侧是课程封面，封面下方的缩略图用于切换课程，右侧显示课程名、描述和入口。缩略图支持方向键，触屏可在封面上左右滑动。「课程大纲」打开本地大纲，「咨询这门课」把当前课程带入咨询输入框。

课程主图使用内置 ImageGen 生成的四联图，按课程打包为 WebP。[课程图片](assets/)

> Create one polished landscape 3:2 CONTACT SHEET consisting of exactly FOUR independent, equally sized landscape 3:2 cover illustrations, arranged in a strict 2x2 grid, each cover reaching the quadrant boundaries, no gutters, no text, no titles, no typography, no watermarks or logos, no figures or real brands. Each of the four independent centered designs will be cut along the exact horizontal and vertical center of the sheet for individual use as a wide programming course cover, leave room on all sides of the subject within its quadrant. Consistent original art direction: stylish premium cel-shaded 3D/anime technical object illustration, sci-fi school lab, layered soft reflections, airy clean backgrounds, controlled glowing light accents, feel purposeful and literate like a programming educational illustration. TOP LEFT (Python fundamentals) a brushed ivory and polar-blue compact coding terminal with an inset dark display showing ABSTRACT mint/cyan small blocks and code strokes (no legible words or numbers), and a clearly ordered path of a few glass blocks passing through a loop, daylight indigo architectural laboratory background. TOP RIGHT (web front end) floating stack of three broad browser windows with distinct recognizable website layouts made of ivory cards, cobalt blue grid columns, pale lilac and blush detail, large violet glow in a periwinkle studio, simple layered geometry. BOTTOM LEFT (Java backend) sculptural modular stacked service nodes and a pair of charcoal server modules with clearly routed orange data pathways, copper warmth, pale peach and smoky blue background, no coffee or logos. BOTTOM RIGHT (databases) luminous teal stacked data cylinder and a couple of tidy relational grids (small matrix cells connected by sparse cables), lush mint-teal lighting in a misty blue lab. Make the four course objects distinct with calm compositions and subject-specific craftsmanship. Mandatory exact equal 2x2 quadrants with hard boundaries, no seams leaking objects, no overlay, no outer margins.
