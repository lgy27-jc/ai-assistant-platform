# 码帮智 · 课程学习平台（A 方案）

这是从 `day64_work` 中采用的 **A 方案**，去掉了 B 方案入口和 B 方案文件。

## 本地运行

在仓库根目录：

```bash
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

打开 <http://127.0.0.1:5173>。请通过 HTTP 打开，直接双击 HTML 无法保存登录 Cookie。

## 页面

- 全部课程：分页、关键词搜索、方向/细分分类筛选；
- 我的课程：登录后查看已购课程；
- 个人中心：账号资料、学习时长、排名、公告；
- 登录：码帮主学院账号登录，令牌保存在 `gj_token` Cookie。

## 数据与图片

- 课程、分类、登录、已购课程都来自 `https://www.mbz-edu.cn`；
- 课程封面由接口返回的 `cover` 字段提供，统一按 `https://www.mbz-edu.cn` 解析；
- 不再使用本地伪课程图作为课程封面；无封面时显示页面底色；
- 首页的 `assets/library.jpg` 只作为装饰背景，不是课程图。

## 配置

前端本身不需要环境变量。课程接口跨域/登录 Cookie 由码帮主站点策略决定；联调时请确认浏览器允许
`www.mbz-edu.cn` 的登录 Cookie。

## 文件

```text
frontend/
├── index.html
├── README.md
└── assets/
    ├── api.js
    ├── academy.js
    ├── app.js
    ├── profile.js
    ├── style.css
    ├── subjects.js
    └── library.jpg   # 仅装饰背景
```
