# SqlLite 与 NLtoSql

## 1 回顾知识点

- 大模型的通识

- 基本的历史

- 大模型参数很大 训练数据集很大

- Transformer 架构 （谷歌提出） 是后续的各种大模型的基础

- MVC 架构 ：具备代码分类分层意识

- 高内聚 ：完成相似功能的代码放到一起 （真对多个文件来看） 一个类型主要完成一件事一个函数完成一个功能

- 低耦合： 降低代码之间的耦合度（依赖程度），A 调用了B 如果B 改变了导致A 随之大量则说明他们之间的耦合度高

- 可扩展：后续要增加新的模块功能的时候方便微服务概念：各模块运行在不同的进程中单体架构： 所有模块的代码都是在一起的，而且是运行在一个进程中 2. SQLite 是什么？

Mysql 如果和 SqlLite 对比 是一个重量型的数据库。

SqlLite 是一种轻量级的数据库，不需要安装任何软件可以使用，sql 语句和 mysql 的是95% 相似。

2.1 什么是 SQLite？

SQLite 是一个轻量级、嵌入式关系型数据库。

与 MySQL 最大的区别之一：MySQL 通常需要启动一个数据库服务器，而 SQLite 不需要。SQLite 的数据库本质上就是一个文件。

例如：student.db 这个文件里面就保存了：

数据库 ├── student 表 ├── class 表 ├── score 表程序直接操作这个文件即可。

## 2.2 SQLite 的特点

可以总结成 5 个关键词：

特点 说明轻量 数据库非常小嵌入式 不需要独立数据库服务器零配置 安装后基本可以直接使用单文件 数据库可以保存成一个 .db 文件 SQL 支持标准 SQL 的大量核心功能，支持 mysql 的语言一个非常直观的对比：

MySQL Java 程序 / python MySQL 驱动 MySQL 服务器 ip 地址:端口 root 密码数据库 SQLite Java 程序 SQLite 驱动 就是一个程序代码 student.db

## 2.3 SQLite 的使用场景

SQLite 适合什么？

## 2.3.1 场景一：桌面软件

例如：

学生管理软件进销存软件记账软件本地办公软件程序直接把数据保存到：data.db

## 2.3.2 场景二：移动端

SQLite 在移动端非常常见。

例如：

手机 App SQLite 本地数据例如：聊天记录、缓存数据、用户设置、离线数据

## 2.3.3 场景三：嵌入式设备

例如：智能设备、车载系统、IoT 设备、树莓派（是一台信用卡大小的单板计算机（SBC）） 、智能终端 IOT 是物联网 比如用在智慧农业里面的孪生系统这些设备往往：

 内存有限  CPU 性能有限  不需要复杂的数据库服务器 SQLite 就非常合适。

## 2.3.4 场景四：开发测试

快速的把一个项目以最简单的形式做出来 （基础版本） 比如你要开发一个最小 MVP 作为想法的验证，就可以使用 SqlLite 例如我们开发一个 python 项目。

生产环境：MySQL 但是开发阶段：SQLite 这样可以降低环境配置成本。

## 2.3.5 场景五：单机小型系统

例如：个人记账系统、课程管理系统、单机考试系统、本地库存系统这种系统用户数量比较少，SQLite 完全可以胜任。

2.4 SQLite 不适合什么？

SQLite 并不是“比 MySQL 更好的数据库”。它们解决的问题不同。

例如：

1000 个人同时访问大型 Web 系统 MySQL / PostgreSQL SQLite 更适合：

一个程序本地数据 SQLite 可以总结成：SQLite 擅长“本地、轻量、嵌入式”；MySQL 擅长“服务器、多用户、高并发”。

## 2.5 安装准备流程

## 2.5.1 安装 SQLite

直接使用官方 SQLite 命令行工具。

准备：sqlite3 （python 自带了） 可以在终端执行：sqlite3 如果看到：

SQLite version ... Enter ".help" for usage hints. sqlite>

## 2.5.2 ✅ 不需要安装 SQLite 数据库服务

SQLite 是无服务器的（Serverless），和 MySQL、PostgreSQL 完全不同：

特性 SQLite MySQL/PostgreSQL 独立服务进程 ❌ 不需要 ✅ 需要（mysqld/postgres） 安装数据库服务 ❌ 不需要 ✅ 需要安装配置启动后台服务 ❌ 不需要 ✅ systemctl start mysql 配置用户/密码 ❌ 不需要 ✅ 需要设置监听端口 ❌ 不需要（无网络） ✅ 3306/5432 端口连接方式 直接读写文件 通过网络连接

## 2.5.3 创建数据库

SQLite 数据访问层功能说明：

1. 使用 Python 标准库 sqlite3 操作 SQLite 数据库。

2. 提供数据库连接方法。

3. 提供数据库表结构初始化方法。

4. 提供种子数据初始化方法。

5. 提供数据库统一就绪入口 ensure_ready()。

数据库表结构：

- 具体 DDL（CREATE TABLE）统一维护在 schema.sql 文件中。

- 本文件不直接编写 CREATE TABLE SQL，避免数据库结构分散在多个文件中。

数据库文件位置：

- 当前 Python 文件所在目录下的 yuejiao.db

- schema.sql 与本文件位于同一目录。

注意：

- SQLite 数据库文件会在第一次连接时自动创建。

- 如果 yuejiao.db 不存在，sqlite3.connect() 会创建一个新的空数据库。

- 因此，运行本项目时应确保使用的是正确的工作目录和数据库文件。

from __future__ import annotations import os import sqlite3 from datetime import datetime, timezone # 一、基础路径配置 # 当前 Python 文件所在目录。

 # 例如：

 # D:\项目阶段.py # 那么：BASE_DIR = # D:\项目阶段 # 使用 __file__ 获取路径，而不是依赖程序当前工作目录， # 可以避免因为从不同目录启动程序而导致数据库路径发生变化。

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) # SQLite 数据库文件的绝对路径。

 # 数据库文件与当前 Python 文件放在同一个目录：

 # backend/ # ├── db.py # ├── schema.sql # └── yuejiao.db DB_PATH = os.path.join(BASE_DIR, "yuejiao.db") # 数据库路径 # 数据库表结构文件路径。

 # schema.sql 中保存所有 CREATE TABLE 等数据库初始化 SQL。

 # 数据库脚本的路径 里面写了数据的 crud 等 ，数据表的创建删除等等 后续直接执行该脚本 SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql") # 二、数据库路径与连接 def get_db_path() -> str:

获取当前项目实际使用的 SQLite 数据库路径。

返回：

str: yuejiao.db 的绝对路径。

说明：

其他模块如果需要知道数据库文件位置， 应调用本方法，而不是自己重新拼接数据库路径。

return DB_PATH def get_connection() -> sqlite3.Connection:

创建并返回一个 SQLite 数据库连接。

返回： sqlite3.Connection: SQLite 数据库连接对象。

配置：

1. row_factory 设置为 sqlite3.Row。

这样查询结果既可以通过下标访问： row[0] 也可以通过字段名访问： row["username"] 2. 开启 SQLite 外键约束。

SQLite 默认情况下不一定启用 FOREIGN KEY， 因此每次建立连接后都显式执行： PRAGMA foreign_keys = ON 注意：

调用方负责在使用完成后关闭连接。

推荐使用： with get_connection() as conn:

或者使用 try/finally 确保连接关闭。

 # 连接 SQLite 数据库。

 # 如果 DB_PATH 对应的数据库文件不存在， # sqlite3.connect() 会自动创建一个新的数据库文件。

conn = sqlite3.connect(DB_PATH) # 将查询结果设置为 sqlite3.Row。

 # 这样可以通过字段名称读取数据：

 # row["id"] # row["username"] # row["real_name"] conn.row_factory = sqlite3.Row # 开启 SQLite 外键约束。

 # 例如 event_registration 表中的：

 # FOREIGN KEY (event_id) # REFERENCES event_lecture(id) # 开启后，SQLite 会对外键关系进行约束检查。

conn.execute("PRAGMA foreign_keys = ON") return conn # 三、数据库表结构初始化 def init_db() -> None:

初始化数据库表结构。

工作流程：

1. 读取 schema.sql。

2. 创建数据库连接。

3. 执行 schema.sql 中的全部 SQL。

4. 提交事务。

5. 关闭数据库连接。

说明： 数据库表结构统一维护在 schema.sql 中，因此修改表结构时主要修改 schema.sql。

注意： schema.sql 中通常应该使用： CREATE TABLE IF NOT EXISTS ... 这样程序重复启动时不会因为表已经存在而报错。

 # 读取数据库结构定义文件。

 # 使用 UTF-8 编码，确保中文字段注释和 SQL 内容正常读取。

with open(SCHEMA_PATH, "r", encoding="utf-8") as f:

schema = f.read() # 获取数据库连接。

conn = get_connection() try:

 # 执行 schema.sql 中的全部 SQL。

 # executescript() 可以一次执行多条 SQL， # 非常适合执行包含多个 CREATE TABLE 的 schema 文件。

conn.executescript(schema) # 提交数据库结构变更。

conn.commit() finally:

 # 无论初始化成功还是失败，都关闭数据库连接。

conn.close() # 四、数据库查询结果转换 def row_to_dict(row: sqlite3.Row | None) -> dict | None:

将 SQLite 查询结果 sqlite3.Row 转换成普通 Python 字典。

参数：row:

sqlite3.Row 对象。

如果没有查询到数据，可以传入 None。

返回： dict:

查询结果对应的字典。

None:

当传入 row 为 None 时返回 None。

示例：

row = conn.execute( "SELECT * FROM sys_user WHERE id = ?", (1,) ).fetchone() user = row_to_dict(row) 最终结果类似：

"id": 1, "username": "student_zhang", "real_name": "张三", 这个方法主要用于：

SQLite Row -> Python dict -> JSON/API 响应 # 没有查询到记录时，直接返回 None。

if row is None:

return None # row.keys() 获取所有字段名称， # 然后构造普通 Python 字典。

return k: row[k] for k in row.keys() # 五、统一时间格式 def now_str() -> str:

获取当前 UTC 时间，并转换为字符串。

返回格式： YYYY-MM-DD HH:MM:SS 示例： 2026-08-31 01:30:00 说明：

使用 timezone.utc 统一使用 UTC 时间， 可以避免服务器部署在不同时区时产生时间混乱。

注意：

数据库中的 CURRENT_TIMESTAMP 同样通常使用 UTC 时间。

return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") # 六、种子数据初始化 def seed_if_empty() -> None:

初始化数据库演示/基础种子数据。

逻辑：

1. 查询 sys_user 表当前是否已经存在数据。

2. 如果已经存在数据，则认为数据库已经初始化过， 直接返回，不重复插入。

3. 如果没有数据，则依次插入：

- 系统用户

- 课程与项目

- 活动与讲座

- 意向客户

- 学生成绩

- 请假申请

- 心理画像说明：该方法主要用于开发环境、演示环境快速生成基础数据。

注意,当前判断条件是： sys_user 中存在至少一条数据只要 sys_user 不为空，就不会再次执行整个种子数据初始化。

 # 获取数据库连接。

conn = get_connection() try:

 # 6.1 检查数据库是否已经存在用户数据 cur = conn.execute("SELECT COUNT(*) AS c FROM sys_user") # fetchone() 获取第一条查询结果。

 # 因为 SELECT COUNT(*) 一定会返回一行， # 所以这里可以直接读取 ["c"]。

if cur.fetchone()["c"] > 0:

 # 数据库已经存在用户数据， # 认为种子数据已经初始化过。

return # 6.2 系统用户 # 用户数据说明：

 # STUDENT：

 # 学生用户 # EMPLOYEE：

 # 员工用户 # employee_role：

 # 员工角色，例如：

 # - 普通员工 # - 领导 # password_hash：

 # 当前使用 "hash" 作为演示占位值。

 # 正式生产环境应使用真正的密码哈希算法， # 例如 bcrypt / Argon2 等，而不能保存明文密码。

users = [ "student_zhang", "hash", "张三", "STUDENT", None, "新加坡本科班", "1348907728", "student_li", "hash", "李四", "STUDENT", None, "新加坡本科班", "13800000001", "student_wang", "hash", "王五", "STUDENT", None, "德国双元制班", "13800000002", "emp_consultant", "hash", "陈顾问", "EMPLOYEE", "普通员工", "双元制事业部", "13900000001",

"emp_leader", "hash", "刘主任", "EMPLOYEE", "领导", "国际教育中心", "13900000002", "emp_teacher", "hash", "赵班主任", "EMPLOYEE", "普通员工", "学生事务部", "13900000003", # 批量插入系统用户。

 # 使用 executemany() 可以一次插入多条数据， # 比逐条 execute() 更适合初始化种子数据。

conn.executemany( INSERT INTO sys_user ( username, password_hash, real_name, user_type, employee_role, department, contact_info VALUES (?, ?, ?, ?, ?, ?, ?) users, # 6.3 课程与项目 # 每条课程数据包含：

 # 1. project_name： 项目/课程名称 # 2. category：项目所属类别 # 3. description： 项目详细介绍 # 4. target_audience：

 # 目标人群/学历要求 courses = [ "2+2 新加坡定向培养本科班", "新加坡本科", "国内两年+新加坡两年，第四年获世界排名 200-500 大学本科文凭", "应往届初中毕业生", "2+2+1 本硕连读", "新加坡本硕", "2+2 本科后最快 1 年硕士，可申请 TOP200 名校", "应往届初中毕业生", "0.5/1+2 新加坡定向培养本科班", "新加坡本科", "国内 0.5/1 年预科+新加坡 2 年，第三年获本科文凭", "高二在读、应往届高中/中职中技毕业", "0.5/1+2+1 本硕连读", "新加坡本硕", "0.5/1+2 本科后最快 1 年硕士",

"高二在读、应往届高中/中职中技毕业", "6+6 酒店运营大专就业班", "新加坡就业", "6 个月理论+6 个月带薪实习，实习结束 100%推荐就业", "职高/中专/中职/技校满 17 岁", "9+6 航空运营大专就业班", "新加坡就业", "9 个月理论+6 个月带薪实习，实习结束 100%推荐就业", "职高/中专/中职/技校满 17 岁", "一年制专升本", "学历提升", "国外名校专升本 1-1.5 年，回国受教育部认证", "专科毕业生", "一年制本升硕", "学历提升", "国外名校本升硕仅需一年，回国受教育部认证", "本科毕业生", "德国双元制职业教育", "德国双元制",

"企业+学校双元培训，免学费享补贴，可申永居", "18-35 岁高中及以上，动手能力强", # 批量写入课程/项目数据。

conn.executemany( INSERT INTO course_project ( project_name, category, description, target_audience VALUES (?, ?, ?, ?) courses, # 6.4 活动与讲座 # 活动字段说明：

 # event_name： 活动名称 # event_type： 活动类型，例如线上/线下 # start_time：活动开始时间 # location： 线上会议地址或线下活动地点 # max_participants： 最大报名人数 events = [ "新加坡定向培养留学分享会（线上）", "线上", "2026-09-10 19:00", "腾讯会议", 100, "招生官见面会（广州线下）", "线下", "2026-09-20 14:00", "广州市天河区", 50, "德国双元制宣讲会", "线上", "2026-09-15 20:00", "腾讯会议", 80, # 批量插入活动数据。

conn.executemany( INSERT INTO event_lecture ( event_name, event_type, start_time, location, max_participants VALUES (?, ?, ?, ?, ?) events, # 6.5 CRM 意向客户 # 意向客户数据主要用于 CRM 演示。

 # owner_employee_id：表示负责跟进该客户的员工 ID。

 # 当前种子数据中设置为 4， # 对应前面插入的 emp_consultant。

leads = [ "许同学", "13800001111", "19 岁，高中刚毕业，家里经济中等，想快速升学", '["time":"2026-08-20","note":"初次咨询"]', "跟进中", 4, "曹同学", "13800002222", "本科毕业，想一年制本升硕", '["time":"2026-08-22","note":"询问学费"]', "新增意向", 4, "黄同学", "13800003333", "职高中专，17 岁，就业导向", "新增意向", 4, # 批量插入 CRM 意向客户。

conn.executemany( INSERT INTO crm_lead ( customer_name, contact_info, background_info, follow_up_history, status, owner_employee_id VALUES (?, ?, ?, ?, ?, ?) leads, # 6.6 学生成绩 # student_id：

 # 学生用户在 sys_user 表中的 ID。

 # # course_name：

 # 课程名称。

 # score：

 # 学生成绩，允许使用小数。

 # # semester：

 # 所属学期。

scores = [ (1, "英语", 88.5, "2026 春季"), (1, "数学", 76.0, "2026 春季"), (2, "英语", 92.0, "2026 春季"), # 批量插入学生成绩。

conn.executemany( INSERT INTO student_score ( student_id, course_name, score, semester VALUES (?, ?, ?, ?) scores, # 6.7 学生请假申请 # 创建一条学生请假申请。

 # # student_id = 1：

 # 对应 student_zhang。

 # # approver_id = 6：

 # 对应 emp_teacher。

 # # status：

 # 当前状态为“待审批”。

conn.execute(""" INSERT INTO student_admin_service ( student_id, service_type, start_time, end_time, reason, status, approver_id VALUES ( 1, '请假', '2026-09-01', '2026-09-02', '身体不适', '待审批', # 6.8 学生心理画像 # 创建学生初始心理画像。

 # # latest_emotion_tag：

 # 当前最新情绪标签。

 # # emotion_score：

 # 情绪评分。

 # # emotion_history：

 # 历史情绪记录。

 # # 当前使用空 JSON 数组作为初始历史：

conn.execute(""" INSERT INTO student_psych_profile ( student_id, latest_emotion_tag, emotion_score, emotion_history VALUES ( 1, '平稳', 20, # 6.9 提交所有种子数据 # 前面所有 INSERT 都属于当前事务。

 # 在这里统一提交，确保数据正式写入数据库。

conn.commit() finally:

 # 无论执行过程中是否出现异常，都关闭数据库连接。

conn.close() # 七、数据库统一初始化入口 def ensure_ready() -> None:

确保数据库已经完成初始化并具备基础数据。

执行顺序：

第一步：

init_db() 初始化数据库表结构。

第二步：

seed_if_empty() 如果数据库没有用户数据，则写入种子数据。

项目启动时只需要调用： ensure_ready() 即可完成数据库初始化。

 # 第一步：创建数据库表结构。只是创建了数据表，但是数据表中还不存在数据 init_db() # 第二步：检查并写入种子数据。

seed_if_empty() ensure_ready() 如果文件不存在，SQLite 会自动创建。

然后：.databases 可以查看当前数据库。

## 3 千问大模型调用

NL TO SQL 查询所有用户信息 ---->系统---->SELECT * FROM user;

百炼大模型平台：

https://bailian.console.aliyun.com/cn-beijing?spm=5176.12818093_47.resourceCenter.2.256e2cc91u0bMu&tab=model#/model

- market 上面的api_key 要调用 ，考虑到安全问题，如何处理存储？

最优的方案是直接配置到系统的环境变量中

## 3.1 配置到环境变量中

## 4 NL2SQL

NL2SQL 解决的是“程序员事先不知道客户到底想查什么”的问题。这是它真正有价值的地方。

4.1 传统业务系统为什么不需要 NL2SQL？

比如做一个商城。程序员提前知道页面上有哪些功能：我的订单、待付款、待发货、已发货、退款订单那么程序员直接写：SELECT* FROM order WHEREuser_id=?;

或者： SELECT*FROMordersWHEREuser_id=?ANDstatus='待发货';

这时候使用 NL2SQL：

用户：帮我查一下我的待发货订单 LLM SQL 反而是脱裤子放屁。

因为：固定业务 → 程序员写 SQL → 最稳定 → 最安全 → 性能最好这种场景没必要使用 NL2SQL。

4.2 那 NL2SQL 到底解决什么问题？

关键在于：用户的问题是“千变万化”的。

例如老板突然问：今年哪个城市的客户购买力最高？程序员可能没有提前写这个功能。

过了一会老板又问：过去三个月，购买过 iPhone 的女性用户有多少？

再问：深圳地区 30 岁以上客户，今年消费金额同比增长多少？

再问：哪些客户连续三个月都购买过我们的产品？

你会发现一个问题：程序员不可能提前把所有 SQL 都写好。

## 4.3 这时候 NL2SQL 才有价值

传统方式：

老板提出问题找产品经理产品经理分析找程序员程序员写SQL 测试上线老板看到结果可能几个小时甚至几天。

NL2SQL：

老板：

今年哪个城市销售额最高？

AI 生成SQL 数据库结果几秒钟。

4.4 所以真正的用户是谁？

NL2SQL 的“用户”通常不是普通 C 端消费者。

更常见的是：

## 4.4.1 老板

今年销售额怎么样？

## 4.4.2 运营人员

昨天新增用户是多少？

## 4.4.3 数据分析师

过去90 天不同渠道的转化率是多少？

## 4.4.4 客服

这个客户过去一年买过什么？

## 4.4.5 销售

华东地区哪些客户最近3 个月没有下单？

## 4.4.6 产品经理

新用户次日留存率是多少？

这些人通常不会写 SQL。

## 4.5 所以 NL2SQL 和传统业务 SQL 的区别

这个表你可以直接放 PPT：

场景 SQL 谁写 SQL 是否固定 是否适合 NL2SQL 用户登录 程序员 固定 ❌ 查询订单 程序员 固定 ❌ 商品详情 程序员 固定 ❌ 提交订单 程序员 固定 ❌ 老板临时查数据 AI 不固定 ✅ 数据分析 AI 不固定 ✅ BI 智能问答 AI 不固定 ✅ 运营数据探索 AI 不固定 ✅ 企业数据问答 AI 不固定 ✅ 这个结论非常重要：NL2SQL 不是把所有 SQL 都交给 AI。而是：把“无法提前枚举的查询需求”交给 AI。

## 5 NL2SQL 案例项目

做一个：「终端版 NL2SQL 智能查询器」，技术栈：

Python ├── 大模型 API 千问 ├── SQLite └── NL2SQL 为什么我推荐 SQLite？

因为：

 不需要安装 MySQL  不需要启动数据库服务  不需要配置账号密码  一个 .db 文件就是数据库  直接运行 Python 即可整个项目：

nl2sql-demo/ ├── nl2sql.py ├── database.py ├── schema.py ├── prompt.py ├── security.py └── demo.db

## 5.1 第一步：准备测试数据库

创建：

 # database.py # 导入 Python 内置的 sqlite3 模块，用于操作 SQLite 数据库 import sqlite3 # 创建数据库 def create_database():

 # 连接 SQLite 数据库 # 如果 demo.db 文件不存在，SQLite 会自动创建该数据库文件 conn = sqlite3.connect("demo.db") # 后续通过 cursor 执行 SQL 语句 # cursor = conn.cursor() # 创建 users 用户表 # IF NOT EXISTS 表示：如果 users 表已经存在，就不会重复创建 conn.execute(""" CREATE TABLE IF NOT EXISTS users ( id INTEGER PRIMARY KEY, username TEXT, age INTEGER, gender TEXT,

city TEXT # 创建 orders 订单表 # IF NOT EXISTS 表示：如果 orders 表已经存在，就不会重复创建 conn.execute(""" CREATE TABLE IF NOT EXISTS orders ( id INTEGER PRIMARY KEY, user_id INTEGER, product_name TEXT, amount REAL, order_date TEXT # 批量向 users 用户表中插入数据 # executemany() 可以一次执行多条 INSERT SQL 语句 conn.executemany( INSERT INTO users

(username, age, gender, city) VALUES (?, ?, ?, ?) # 用户 1 ("张三", 20, "男", "北京"), # 用户 2 ("李四", 25, "女", "上海"), # 用户 3 ("王五", 30, "男", "北京"), # 用户 4 ("赵六", 28, "女", "广州"), # 用户 5 ("孙七", 35, "男", "上海"), # 批量向 orders 订单表中插入数据 # executemany() 可以一次执行多条 INSERT SQL 语句 conn.executemany( INSERT INTO orders (user_id, product_name, amount, order_date)

VALUES (?, ?, ?, ?) # user_id 表示订单属于哪个用户 # 这里的 user_id 对应 users 表中的 id # 张三购买 iPhone (1, "iPhone", 6999, "2026-01-10"), # 李四购买 MacBook (2, "MacBook", 12999, "2026-02-11"), # 王五购买 iPhone (3, "iPhone", 7999, "2026-03-12"), # 赵六购买 Huawei (4, "Huawei", 5999, "2026-04-13"), # 孙七购买 MacBook (5, "MacBook", 13999, "2026-05-14"),

 # 提交事务 # 将前面 INSERT 的数据真正保存到数据库文件中 conn.commit() # 关闭数据库连接 # 数据库操作完成后，需要释放数据库连接资源 conn.close() # 判断当前文件是否是直接运行的主程序 # 如果 database.py 被其他 Python 文件 import， # 那么下面的代码不会自动执行 if __name__ == "__main__":

 # 调用 create_database() 函数 # 创建数据库、创建数据表，并插入测试数据 create_database() 执行：python database.py 得到：demo.db

## 5.2 第二步：最简单的 NL2SQL

第一版甚至不要考虑安全、RAG、自动修复。先理解最核心的：

自然语言 LLM SQL 代码：

 # 1. 导入 OpenAI SDK from openai import OpenAI # 用于读取操作系统中的环境变量 import os # 2. 获取 Qwen API Key # 从系统环境变量中读取 QWEN_API_KEY # 例如你可以提前设置：

 # Windows：

 # set QWEN_API_KEY=你的 API_KEY # Linux / macOS：

 # export QWEN_API_KEY=你的 API_KEY # 这样就不用把 API Key 直接写在代码中， # 可以避免 API Key 泄露。

api_key = os.getenv("QWEN_API_KEY") # 3. 配置 Qwen API 地址 # 阿里云百炼提供了兼容 OpenAI API 格式的接口。

 # 因此我们虽然使用 OpenAI SDK， # 实际调用的却是 Qwen（通义千问）模型。

api_base = "https://dashscope.aliyuncs.com/compatible-mode/v1" # 4. 创建 OpenAI 客户端 # 创建 OpenAI 客户端对象。

 # api_key：

 # Qwen 的 API Key # base_url：

 # 指定 API 请求发送到阿里云百炼， # 而不是 OpenAI 官方服务器。

 # timeout：

 # 请求超时时间设置为 60 秒。

client = OpenAI( api_key=api_key, base_url=api_base, timeout=60.0, # 5. NL2SQL：自然语言生成 SQL def generate_sql(question):

根据用户输入的自然语言问题， 调用大模型生成对应的 SQLite SQL。

参数：

question：用户输入的问题，例如：

"查询年龄大于 20 岁的用户" 返回：

大模型生成的 SQL 字符串 # 构造 Prompt # 告诉大模型：

 # 你现在的角色是 SQL 专家。

 # 同时把数据库中的表结构告诉模型， # 这样模型才能知道有哪些表、哪些字段可以使用。

prompt = f""" 你是一个专业的 SQL 专家。

数据库有两张表。

users：

- id

- username

- age

- gender

- city orders：

- id

- user_id

- product_name

- amount

- order_date 请把用户的问题转换成 SQLite SQL。

用户问题：

question 要求：

## 1 只返回 SQL

## 2 不要解释

## 3 只允许 SELECT

 # 调用大模型 # 使用 OpenAI 兼容接口调用 Qwen 模型。

 # model：使用 qwen-plus 模型 # messages：给模型发送消息。

 # 这里使用 user 角色，把刚才构造好的 Prompt # 发送给大模型。

response = client.chat.completions.create( model="qwen-plus", messages=["role": "user", "content": prompt] # 获取模型返回的 SQL # response.choices[0] # 表示获取模型返回结果中的第一个结果。

 # message.content # 表示获取模型真正生成的文本内容。

 # 例如：SELECT * FROM users WHERE age > 20;

return response.choices[0].message.content # 6. 导入 SQLite import sqlite3 # 7. 执行 SQL def execute_sql(sql):

执行大模型生成的 SQL。

参数：

sql：需要执行的 SQL 字符串返回：

columns：查询结果的字段名称 rows：查询结果的数据 # 连接 SQLite 数据库 # 连接当前目录下的 demo.db 数据库。

 # 如果 demo.db 不存在， # SQLite 会自动创建一个新的数据库文件。

conn = sqlite3.connect("demo.db") # 创建游标 # cursor 可以理解成数据库操作的执行器。

 # 我们通过 cursor.execute() # 来执行 SQL。

cursor = conn.cursor() # 执行 SQL # 执行大模型生成的 SQL。

 # 例如：

 # SELECT * FROM users WHERE age > 20;

cursor.execute(sql) # 获取查询结果 # fetchall() 获取 SQL 查询返回的所有数据。

 # 返回结果类似：

 # (1, "张三", 25, "男", "北京"), # (2, "李四", 30, "女", "上海") rows = cursor.fetchall() # 获取字段名称 # cursor.description 保存查询结果的字段信息。

 # description 中每一项类似：

 # ('id', ...) # ('username', ...) # 通过 [0] 获取字段名称。

 # 最终得到：

 # ['id', 'username', 'age', 'gender', 'city'] columns = [description[0] for description in cursor.description] # 关闭数据库连接 # 查询完成后关闭数据库连接。

conn.close() # 返回字段名称和查询结果。

return columns, rows # 8. 主程序：持续接收用户问题 # while True 表示进入无限循环。

 ## 程序启动以后，会一直等待用户输入问题， # 直到用户输入 exit。

while True:

 # 获取用户输入 # input() 会暂停程序， # 等待用户从控制台输入自然语言问题。

 # 例如：请输入你的问题：查询所有年龄大于 20 岁的用户 question = input(" 请输入你的问题：") # 判断是否退出程序 # 如果用户输入 exit， # 就退出 while 循环，结束程序。

if question == "exit":

break # 第一步：自然语言 -> SQL # 把用户的问题发送给大模型， # 让大模型生成 SQL。

sql = generate_sql(question) # 打印生成的 SQL print(" 生成 SQL：") print(sql) # 第二步：执行 SQL # 把大模型生成的 SQL 交给 SQLite 执行。

columns, rows = execute_sql(sql) # 打印查询结果 print(" 查询结果：") # 打印查询结果的字段名称。

 # 例如：

 # ['id', 'username', 'age'] print(columns) # 遍历所有查询结果并逐行打印。

 # 例如：

 # (1, '张三', 25) # (2, '李四', 30) for row in rows:

print(row) (myenv) PS D:\项目阶段&NL2SQL2SQL> python .2sql.py 请输入你的问题：查询所有用户生成 SQL：

SELECT * FROM users;

请输入你的问题：查询 所有用户的姓名生成 SQL：

SELECT username FROM users;

请输入你的问题：查询学生的 年龄生成 SQL：

SELECT age FROM users;

运行：pythonnl2sql.py 学生输入：请输入你的问题：查询北京年龄大于25 岁的用户 AI：SELECT*FROMusersWHEREcity='北京'ANDage>25;

这样整个 NL2SQL 就跑起来了：

用户问题 LLM SQL SQLite 查询结果如果有100 张数据表 此时怎么解决？

查询所有表的信息 之后作为变量拼接到 prompt

## 5.3 Schema

如果数据库有：

users orders products order_items customers employees 几十张表怎么办？不能把所有东西都硬编码在 Prompt。所以我们开始学习：Schema,让 Python 自动读取数据库。

def get_schema():

conn = sqlite3.connect("demo.db") cursor = conn.cursor() cursor.execute(""" SELECT name FROM sqlite_master WHERE type='table' tables = cursor.fetchall() schema = "" for table in tables:

table_name = table[0] cursor.execute(f"PRAGMA table_info(table_name)") columns = cursor.fetchall() schema += f" 表：table_name" for column in columns:

column_name = column[1] column_type = column[2] schema += f" column_name " f"column_type" conn.close() return schema print(get_schema()) 得到：表：users idINTEGER usernameTEXT ageINTEGER genderTEXT cityTEXT 表：orders idINTEGER user_idINTEGER product_nameTEXT amountREAL order_dateTEXT

## 5.4 动态 Prompt

以前：

prompt=""" users(...) orders(...) 现在：

schema = get_schema() prompt = f""" 你是一个 SQL 专家。

数据库结构：

schema 用户问题：

question 请生成 SQLite SQL。

只允许 SELECT。

这一步非常重要。

理解：

数据库读取 Schema Prompt LLM SQL

## 6 JOIN 关系

仅仅知道：

users.id orders.user_id 模型未必一定理解关系。

所以增加：

表关系：

users.id=orders.user_id 表之间的关系：

users.id=orders.user_id 测试：查询张三买过什么商品？

期望：SELECTo.product_nameFROMusersuJOINorderso ONu.id=o.user_idWHEREu.username='张三';

## 6.1 SQL 安全

一个问题：删除所有用户 AI 可能生成：DELETE FROM users; 如果直接执行：数据库没了。

此时可以 对生成的sql 语句进行校验所以增加：

 # 验证 SQL 的安全 def validate_sql(sql):

sql = sql.strip().lower() if not sql.startswith("select"):

raise ValueError("只允许执行 SELECT SQL") dangerous = ["delete", "update", "insert", "drop", "alter", "truncate"] for keyword in dangerous:

if keyword in sql:

raise ValueError(f"SQL 包含危险操作：keyword") 大模型生成的sql 是否会出错？

- 肯定有风险 出错了怎么解决？

- 程序运行报错，会有 Error 信息

- try 执行的代码 Exception e error=e 把用户的问题 + 原始的prompt+error ----->再次调用大模型让大模型重新生成新的sql ---->再执行---->再调用如果超过3 次都没有得到正确的sql 此时记录到日志文件交给人工处理代码实现你们来 晚上的作业。

## 6.2 自动修复

故意让模型产生错误：SELECT*FROMuserWHEREcity='北京';

数据库报错：nosuchtable:user 捕获：

try:

columns,rows=execute_sql(sql) exceptExceptionase:

print("SQL 执行失败：") print(e) 然后把：

用户问题错误 SQL 数据库错误 Schema 重新发送给 AI。

deffix_sql( question, sql, error, schema prompt=f""" 你是SQL 调试专家。

用户问题：

question 原始SQL：

sql 数据库错误：

error 数据库Schema：

schema 请修复SQL。

要求：

## 1 只返回SELECT

## 2 不要解释

## 3 必须使用Schema 中存在的表和字段

returncall_llm(prompt) 形成：

生成 SQL 执行报错 LLM 分析错误修复 SQL 再次执行

## 6.3 让 AI 解释查询结果

到这里我们已经：

自然语言 SQL 数据库结果再增加：

结果 LLM 自然语言例如查询：查询每个城市的销售额数据库：

北京 14998 上海 26998 广州 5999 交给 LLM，用户问题：查询每个城市的销售额 SQL 结果：

北京：14998 上海：26998 广州：5999 请用自然语言总结结果。

AI：

上海销售额最高，为26998 元；

北京销售额为14998 元；

广州销售额为5999 元。
