# 码帮智前端

在仓库根目录启动静态服务。前端使用浏览器原生模块，无需安装 npm 依赖。

```bash
python3 -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

访问 [http://127.0.0.1:5173](http://127.0.0.1:5173)。默认的演示模式可离线体验课程咨询、助教答疑、练习、章节考试和作答回顾。助教历史和已完成练习保存在当前浏览器中。演示内容与评分来自本地示例。

## 联调

1. 按仓库根目录的说明启动已挂载业务路由的 FastAPI 服务。
2. 点击页头的「演示模式」，选择「联调模式」。
3. 填写后端地址（例如 `http://127.0.0.1:8000`，无需添写 `/api/v1`）及测试学员 ID。课程选择默认使用仓库的演示课程 ID，也可填写接口环境已有的课程 ID，多个 ID 用逗号分隔。

网络层遵循 [API 契约](../docs/api-contract.md) 并识别更新后的批改学员 ID 字段。联调模式直接发请求并显示接口错误与请求编号。若 FastAPI 限制跨域，需要允许前端服务的来源（例如 `http://127.0.0.1:5173`）。学员 ID 是本地联调输入，正式环境需接入平台登录态。

## 首屏插画

内置 ImageGen 生成原创插画，页面使用桌面和移动端两份 WebP。提示词如下。

> Original wide 2.35:1 anime science-fiction key visual for the Chinese programming education website Ma Bang Zhi. Soft cinematic lighting, hand-drawn detailed premium contemporary cel shaded animation. At right of center (x=72%) an original college-age East Asian female programming student with short dark indigo hair and a pale blue sporty jacket, sitting on the edge of a futuristic workstation, head turned toward camera, accompanied by one rounded small ivory study robot with a simple cyan face. Electric blue abstract orbit wrapped around an enormous translucent opening and closing curly-brace sculpture built out of inlaid luminous glass in the far right background. Midnight indigo empty negative space over the leftmost 45% for separate white HTML heading, blend naturally with #10152e. Right background is a richly layered deep blue digital library, thin schematic grid, faint soft cosmic clouds. Sharply composed landscape promotional key art, indigo shadows, ice cyan highlights, pale periwinkle, small amber accents. The hero scene is wide with breathing room at all edges. Keep the faces at y=42%, no cut heads. No text, no words, no readable characters besides the abstract brace shapes, no watermark, no logos, no UI mockup. Distinct original character and world design.
