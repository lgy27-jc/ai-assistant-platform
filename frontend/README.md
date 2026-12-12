# 码帮智 · 课程学习平台前端

当前采用 day64_work 的 A 方案，已移除 B 方案。页面完全本地运行，课程封面已抓到本地。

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

## 本地启动

~~~powershell
# 后端（仓库根目录）
conda activate assistant
uvicorn api.main:app --reload

# 前端
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
~~~

打开 http://127.0.0.1:5173 。先进入 login.html 用码帮主学院账号登录。

前端默认请求 http://127.0.0.1:8000/api/v1 。如果后端端口不同，在浏览器控制台设置：

~~~js
localStorage.setItem('project_api_base', 'http://127.0.0.1:8000/api/v1');
~~~

## 课程本地快照

重新抓取公开课程和封面：

~~~powershell
python -m scripts.sync_mbz_catalog
~~~

产物：

- frontend/data/courses.json
- frontend/media/courses/*.jpg|png

课程页只读取本地 JSON 和本地图片，不在运行时解析码帮主域名。

“我的课程”和“学习分钟数”需要登录码帮主学院，走浏览器登录态；个人中心读取
getUcenterInfo 后保存到 localStorage。

## 学习数据

- 昵称/电话/注册日期：登录时来自码帮主学院 getMemberInfo；
- 学习分钟数：登录/刷新时来自 getUcenterInfo，保存到 localStorage；
- 练习次数/正确率：本地项目 /practice/history 与 /analytics；
- 没有登录时页面跳转 login.html，不填充模拟学员。

## 鉴权边界

当前本地项目后端仍接收 body/query 的 studentId，前端传的是码帮主学院手机号；
这是本地联调级鉴权，不是企业级服务端会话。生产前必须补：

- 服务端 MBZ token/session 校验；
- 资源归属校验；
- HttpOnly/Secure Cookie 或 OIDC；
- 生产数据库和迁移。

## 课程与图片

- 课程页与封面来自本地快照，不依赖运行时外域图片；
- 登录、已购课程、学习分钟数仍调用码帮主学院；
- 本地 library.jpg 只作首页装饰。