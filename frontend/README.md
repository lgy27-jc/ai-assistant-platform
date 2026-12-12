# 码帮智 · 课程学习平台前端

当前采用 day64_work 的 **A 方案**，已移除 B 方案。

## 页面

| 文件 | 说明 |
|---|---|
| index.html | 个人中心：基本信息、学习状态、最新动态、侧栏导航 |
| courses.html | A 方案全部课程 / 我的课程 / 登录 |
| practice.html | 自主练习：选视频、生成题目、作答、判分 |
| practice.html?mode=chapter | 章节考试：按课程章节生成 20/5/1/1 |
| teaching.html | 智能助教：对话、来源展示、会话历史 |
| analytics.html | 学情分析：正确率、章节趋势、薄弱点 |

## 本地调试

~~~powershell
# 根目录启动后端
uvicorn api.main:app --reload

# 另一个终端启动前端
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
~~~

打开 <http://127.0.0.1:5173>。

前端默认请求 http://127.0.0.1:8000/api/v1 。如果后端端口不同，在浏览器控制台设置：

~~~js
localStorage.setItem('project_api_base', 'http://127.0.0.1:8000/api/v1');
localStorage.setItem('project_student_id', 'stu_1');
~~~

## 课程与图片

- 课程页来自 A 方案本地静态页；
- 课程/分类/登录接口直连 https://www.mbz-edu.cn ；
- 课程封面取接口返回的 cover 字段，统一按 https://www.mbz-edu.cn 解析；
- 本地 library.jpg 只作首页装饰，不作为课程封面；
- 已移除本地 classroom.jpg 课程封面兜底。

## 个人中心数据

- 昵称/电话只保存在浏览器 localStorage，不写后端账号；
- 学习次数来自 /practice/history；
- 正确率/最近活跃来自 /analytics/student/{studentId}；
- 视频学习分钟数当前不采集，因此显示“练习次数”而不是虚构分钟数。

## 鉴权边界

当前本地项目仍使用 body/query 的 studentId，前端默认 stu_1；  
真实登录/授权接入前，只适合模拟数据联调。
