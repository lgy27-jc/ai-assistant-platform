# Redis（第1部分）

## 1 Redis 的概念

思考一个问题：我们访问 mysql 的数据库的时候是通过什么方式去访问的呢？

回答：通过建立连接使用 io（input 和 output）的形式去访问磁盘，访问磁盘的速度是不快的，这种情况下就不满足高并发的需求，这种背景下一种叫做 nosql 的数据库就产生了，这种数据库的数据保存在内存中，但是保存到内存中的数据一旦系统重启就会丢失，所以很多 nosql 的数据就提供了数据持久化的支持（将内存中的数据同步到到磁盘中），系统重启之后可以将磁盘中的数据又同步到内存中，这样从内存中读取数据速度就非常快。

补充：结构化数据就需要使用 sql 语句进行操作。

Redis 是一个 NoSql 数据库，不使用 sql 语句实现数据的 CRUD，而且数据是保存到内存中的，那么在内存中的数据操作是非常迅速的，而我们之前的 mysql 等关系型数据库的数据是保存到磁盘中的，访问的速度是相对较慢的，不适合于高并发的访问。

（redis 是缓存中间件，还有一个叫做消息中间件的概念，比如说 rabbitMq）。

而 Redis 适合于高并发的访问，可以实现每秒 10W 次的访问量（需要你的电脑的硬件好， 如果你的电脑性能一般的话可以实现 2w 左右），在 Redis 之前出现过一个 memcached 数据库， 也是一款 NoSql 数据库，两者之间有什么区别呢？

面试题：Redis 和 memcached 的区别是什么？

★ Redis 的数据不但可以保存到内存中还可以持久化到磁盘中，而 memcahed 只能保存到内存中，不能持久化到磁盘。

★ Redis 可以保存 key---value 结构的数据,其中 value 的类型可以是 list、set、hash 等结构的数据，而 memcached 保存 key---value 结构的数据，但是 value 只有一种类型，就是字符串。

★ Redis 是单线程模型（这里指的是核心操作步骤是一个线程独立完成的，除了操作核心模块的线程之外还有一些辅助性的线程存在，而且在 redis6 版本的时候就部分核心操作也交由了多个线程去完成），而 memcached 是多线程模型。

Redis 是现在企业要求必须会使用的，也是面试必须要掌握的技术，当然也是工作中你必须要掌握的技能。

## 2 Redis 的编译与安装

在官网上下载 Redis（https://redis.io） redis 是用 c 语言开发的，但是下载的是源码，要使用则还需要编译和安装，编译和安装都是命令实现的。下载的安装包就 2mb 多一点，就可以实现强大的功能，。

## 2.1 相应的支持库

如果要在 Linux 上进行 C 源代码的编译操作，那么首先一定要有相应的支持库，本次已经执行过了如下语：

安装支持库 yum install cpp yum install binutils yum install glibc yum install glibc-kernheaders yum install glibc-common yum install glibc-devel yum install gcc yum install make yum -y install centos-release-scl yum -y install devtoolset-9-gcc devtoolset-9-gcc-c++ devtoolset-9-binutils scl enable devtoolset-9 bash

echo "source /opt/rh/devtoolset-9/enable" >>/etc/profile

## 2.2 下载 redis 的源码到指定目录

进入到指定目录 cd /usr/local/java

## 2.3 将源代码的压缩包解压到 “/usr/local/src”目录下

tar xzvf /usr/local/java/redis-6.2.6.tar.gz -C /usr/local/src/

## 2.4 进入 redis 的源代码文件夹下进行编译和安装

- cd /usr/local/src/redis-6.0.16/src

- make 【编译】

- make install 【安装】 Redis-server：启动 redis 服务的 Redis-benchmack:做性能测试的 Redis-cli: 连接 redis 的客户端（之前连接 redis 可以使用 navicat，可以使用程序连接）

## 2.5 创建 redis 的工作目录

mkdir -p /usr/local/redis/bin,conf,db,run,logs

- bin :保存可执行文件

- conf:保存的是 redis 的核心配置文件（redis.conf）

- db:存放数据的目录（持久化到磁盘中的数据就保存到此）

- run:保存 pid 的信息（进程编号）

- logs:保存所有日志信息的目录

## 2.6 在源代码目录中将可执行文件拷贝到我们自己定义的 bin 中

- 进入到如下的目录 cd /usr/local/src/redis/src#

- 查找出所有以 redis 开头的文件 find redis-*

## 2.7 拷贝文件（这些文件是可执行文件），将这些文件拷贝到 bin 目录中

cp redis-server redis-cli redis-benchmark /usr/local/redis/bin/

- redis-server ：redis 的服务启动可执行文件

- redis-cli：redis 客户端连接可执行文件

- redis-benchmark：redis 性能测试的可执行文件

## 3 Redis 的配置与启动

redis 是一个内存数据库，所以我们最好将所有的内存都分配给 redis 的服务进程，一般情况在实际的开发中大部分情况，一台服务器就跑一个 redis 服务（没有做其他事情），这种情况下就可以将所有的内存都分配给 redis 服务进程。

## 3.1 内存配置

vim /etc/sysctl.conf

## 3.2 我们只需要将如下的内容写入到该文件中即可

echo "vm.overcommit_memory=1" >>/etc/sysctl.conf 让内存全部分配给 redis 进程

## 3.3 让配置立即生效

/sbin/sysctl -p

## 3.4 将 redis 的核心配置文件拷贝到工作目录中

一般情况需要启动服务都要有自己的配置文件，redis 的配置文件可以到 src 中拷贝

- cp /usr/local/src/redis-6.2.6/redis.conf /usr/local/redis/conf/

## 3.5 修改上面拷贝的配置文件，让其启动的时候后台启动

vim redis.conf

- port 6379：表示端口号

- daemonize yes：设置为 yes 之后启动 redis 就是后台启动，其实就是将其设置为一个守护进程

- pidfile /usr/local/redis/run/redis_6379.pid：配置进程编号的文件

- loglevel notice：设置日志级别，notice 适用于生产环境、debug 适用于开发或者测试环境

- logfile /usr/local/redis/logs/redis.log：redis 的日志信息保存文件

- dir /usr/local/redis/db/：存放数据的目录 ：/port 可以在文件中定位 port 关键字 高亮显示

## 3.6 之后使用后台的方式启动 redis 数据库

/usr/local/redis/bin/redis-server /usr/local/redis/conf/redis.conf

## 3.7 查看进程

ps -ef | grep redis

## 3.8 使用 redis 官方提供的工具连接 redis 服务

redis-cli -p 6379

## 4 第三方客户端连接工具使用

就像 mysql 一样，可以使用 navicat 连接，redis 也有一个可视化连接工具，使用简单，只需要安装即可使用。

注意需要到 redis 的配置文件中将 bind 的配置改为 bind: 0.0.0.0 Redis 服务提供了 16 个数据库，编号从 0 开始。

之前我们安装 mysql 数据库，但是其实安装的是 mysql 服务（运行的平台），我们的数据库是在这个服务平台的去创建的。

## 5 使用 docker 安装

安装使用下面的命令：

docker run -d --name redis -p 6379:6379 redis 连接 redis 步骤：

Powershell ---->wsl----> docker exec -it redis redis-cli

## 6 Redis 自带的客户端连接工具

要使用 redis 数据库，那么首先得使用客户端工具连接上 redis 服务，但是 redis 默认提供了一个自己的连接工具，（后面可以安装自己的），我们上节课在安装 redis 服务的时候客户端连接工具就已经具备了，就是我们之前拷贝的 redis-cli。

## 6.1 进入 bin 目录下查看连接帮助文档

- cd /usr/local/redis/bin 【不进入也可以】

- redis-cli --help

- h <hostname> Server hostname (default: 127.0.0.1).【表示 redis 服务所在主机的名称】

- p <port> Server port (default: 6379). 【redis 服务的端口】

- a <password> Password to use when connecting to the server.【redis 的连接密码】

## 6.2 直接在本机上连接 redis 数据库

redis-cli -p 6379 现在是在本机进行连接，所以不需要写上 redis 所在的主机的 ip 地址

## 6.3 测试

- 保存和取得数据：

- 清空数据

- 选择数据库 redis 服务默认有 16 数据库（0-15 号），默认使用的是 0 号

## 7 暂时常用基本命令

flushdb：清空当前库 select index 选择数据库 flushall；删除全部库中的数据（删除所有数据库中的数据，就是 16 个数据库中的数据） dbsize 查看当前数据库的 key 的数量

## 8 Redis 的性能测试

我们使用“redis-benchmark*”就可以模拟很多客户端 共同访问数据库的操作的时候， 目的是检测 redis 的吞吐量（与硬件有关） 解决 docker 中的 redis 不能直接使用性能测试工具的问题：

https://chat.deepseek.com/share/i3wxiiyscjeqkzlixd redis-benchmark --help

- h 主机地址

- p 端口

- a 密码

- c <clients> Number of parallel connections (default 50)【模拟连接的客户端的数据量】

- d <size> Data size of SET/GET value in bytes (default 3)【模拟每次发送请求的数据量大小】

- n <requests> Total number of requests (default 100000)【请求的总次数】

- threads <num> Enable multi-thread mode. 【线程数】 8.1 模拟 500 个用户同时发送请求，每次请求的数据量是 3 字节，总共发送 100000 次，并且模拟的是 保存 数据的操作。

- t set: 模拟存储数据

- t get：模拟取数据注意：如果是 wsl 中安装的 redis 使用 性能测试的时候

- sudo apt install redis-tools

- 不用连接进入 redis 直接在外面测试 redis-benchmark -c 500 -d 3 -n 100000 -t set redis-benchmark -c 500 -d 3 -n 100000 -t get 测试出的结果是 平均都在万次以上每秒（也就是一秒钟可以处理数万次以上的请求），以上的测试是在单线程模式下的测试。

在 2020 年 5 月 2 号时候 redis 推出的 6 版本中引入了多线程但是默认情况下还是单线程，如果要开启多线程模式需要到配置文件中进行配置。

## 8.2 单线程和多线程模式性能测试比较

redis-benchmark -c 500 -d 3 -n 100000 -t set --threads 1 redis-benchmark -c 500 -d 500 -n 100000 -t set --threads 4 redis-benchmark -c 500 -d 500 -n 100000 -t get --threads 1 redis-benchmark -c 500 -d 500 -n 100000 -t get --threads 4 上面发现单线程和多线程的测试效果区别不是很明显，原因是我们本质没有开启多线程模式（默认就是单线程）

## 8.3 多线程 redis 的配置（redis.conf）

1、Redis 6.0 的多线程默认是禁用的，只使用主线程。如需开启需要修改 redis.conf 配置文件：io-threads-do-reads yes。

关于线程数的设置，官方有一个建议：4 核的机器建议设置为 2 或 3 个线程，8 核的建议设置为 6 个线程，线程数一定要小于机器核数。

2、重启 redis 服务之后再测试 redis-benchmark -c 500 -d 500 -n 100000 -t get --threads 4 redis-benchmark -c 500 -d 500 -n 100000 -t set --threads 4 发现了开启多线程模式之后反而存取数据变慢了，请思考是什么原因导致的？

原因是我们的虚拟机配置的核心数是 1，所以我们要去调整虚拟机的核心数。

## 8.4 调整虚拟机的核心数

之后重启虚拟机和 redis 服务再测试存数据取数据总结：

多线程模式下有可能反而会造成性能的损耗，因为多线程在运行中会出现线程的上下文切换从而导致性能的损耗（线程的时间片段的概念），所以一般情况单线程就满足需求了，没有特殊的需求你就不要去配置成多线程了。

## 9 Redis 能保存的数据类型

Redis 可以操作的数据类型是非常多的，本质上也是 key 和 value 的形式，只不过 value 的类型就可以很多了，比如可以是字符串、list、set、map、geo 等数据类型。

## 9.1 操作字符串数据（作业）

▶ set key value 【保存一个键值对】 ▶如果使用 set，如果之前有相同的 key 值，则会覆盖之前的数据。

提示：没有中括号的就表示必填，有中括号的表示可选 ▶ set info 【保存 json 格式的数据，value 值是 json 格式】 set info name:sun,age:18 ▶ get key 【根据 key 取得 value 值】 get sun ▶ set key value 如果添加的 key值不存在则保存，否则就覆盖的值。

▶ setnx key value 【保存之前判断 key是否存在，存在则不保存和 set 不同的地方：set 会覆盖之前的值。】 ▶ setex key time value 【保存数据的时候设置超时时间】 可以使用以上的特性实现验证码的保存，此时就可以轻松的设置验证码的超时时间了。

▶ mset key1 value1 key2 value2 【一次保存多对数据】 以上的设置的数据也是可以修改，可以覆盖的，如果要求不能覆盖则需要使用 msetnx ▶ msetnx ..... 一次保存多个键值对的时候如果使用 msetnx 命令,只要保存的数据中有一个存在了，则所有的数据都不会保存成功（和之前 mysql 的事务的原子性很像）。

▶ append key value 【在原有 value 值上继续追加内容】

## 21 是追加后的字符串长度

▶ strlen key 【取得字符串的长度】 ▶ del key key ... 【根据 key值删除键值对】 可以根据 key 删除指定的数据，还可以一次删除多个，返回的是删除的数据的个数 ▶自增处理：

- set num 0

- incr num 3 是增长的值。

▶ incrby num 10 【默认是每次增长 1。】 ▶ decr num 默认每次减一按照指定的步长递减

## 9.2 Redis 的 Hash 数据操作(作业)

这里的 hash 数据其实就类似于我们 Python 中的字典 集合数据。

▶ hset key filed value 【创建了一个保存 hash 数据的集合】 此时表示创建了一个名叫 map 的集合，并且在该集合中保存了两对数据，分别是 sex=man、name=smith ▶ hget key filed 【取得集合中指定的 key 的对应的 value 值】 ▶ hset key filed value 【修改集合中指定属性的值】 此时发现了覆盖了之前的 age 属性的值，如果要不覆盖则需要使用 hsetnx... ▶ hsetnx key filed value 【先判断属性是否存在，存在则不添加，不存在则相当于为集合添加了一个键值对】 ▶ hmset key filed1 value1 filed2 value2

【一次性添加多个属性以及值】 ▶ hexists key filed 【判断集合中是否存在指定属性】 如果存在则返回 1，不存在返回 0。

▶ hlen key 【取得集合中属性的个数，也就是集合的长度】 查询集合的长度。

▶ hdel key filed 【删除集合中指定的属性】 可以同时删除多个键值对。

▶ hkeys key 【取得所有的属性值】 取得的是一个集合中的所有数据的 key 值，类似与 Java 中的 Map 的 entrySet()方法。

▶ hvals key

## 9.3 操作 List 类型数据（作业）

Redis 中的 List 类型数据的操作和 Java 中的 List 集合的操作是很类似的，所以是非常好理解的。

▶ lpush key value 【在 list 集合中添加数据】 相当于创建一个 List 类型的集合，并且保存了一个值，返回的是添加数据之后集合中的数据量，每次添加的元素都是作为集合的第一个元素。

▶ lrange key start stop 取得部分：

下标是从 0 开始，到 4 结束，下标的区间是闭区间（包括开始和结束下标的元素）。

▶ lrange key start -1 取得从 start 开始之后的所有数据：

如果 stopIndex 为-1，则表示取得从 start 之后的所有数据。

▶ rpush key value 从尾部插入数据把新元素作为集合的最后元素添加 ▶ lset key index value 修改指定索引的数据 ▶ lrem key count value 删除指定内容并且指定个的数据：

其中的 count 表示的是删除指定内容的数据的个数，如果 count 大于了要删除的数据的总个数，表示删除全部指定的内容，从集合的前面开始查找指定内容进行删除 ▶ ltrim key start stop 删除指定的索引范围以外的数据范围之外的内容就删除，没有包括开始和结束下标，是开区间。

▶ lpop key 从集合的头部删除数据删除集合中的第一个元素，并且将删除的元素返回。

▶ lindex key index 取得指定索引的数据 ▶ llen key 统计集合的元素个数

## 9.4 操作 set 集合数据（作业）

list 可以有重复数据，元素有序的，这一点和 Java 中的 List。

Set 是无序集合，而且不能有重复数据，和之前 List 不同的地方还有：可以求集合之间的交集、差集、并集。

▶ sadd key member 创建 Set 集合添加元素发现了 set 集合中的元素不能重复。

▶ smembers key 查询 set 集合发现了添加的元素在集合中是无序的。

▶ srem key value 删除集合中指定的元素可以一次性删除多个数据 ▶ spop key count 从集合中随机弹出指定个的元素，而且会被删除 ▶ sdiff key1 key2 求出两个集合的差集（两个集合中互相不公有的元素就是差集部分） 查询的结果是 key1 集合有 但是 key2 集合没有的部分的元素。

▶ sdiffstore newkey key1 key2 将差集保存到一个新的集合中 ▶ sinter key1 key2 求出交集，两个集合共同有的部分 ▶ sinterstore newKey key1 key2 将交集保存到新的集合 ▶ sunion key1 key2 求两个集合的并集 ▶ sunionstore newKey key1 key2 将两个集合的并集保存到新的集合中 ▶ scard key 取得某集合中元素的数量 ▶ sismember key value 判断集合中是否包含指定的元素 ▶ srandmember key 随机返回集合的元素但是不删除 ▶总结：

## 1 list 是有序的，而且数据能重复

2、set 集合是无序的，而且数据不能重复、但是可以求集合之间的差集、交集、并集。

3、所谓的有序就是元素在集合中的存储顺序和我们添加数据的顺序是一致的。

## 9.5 操作 Zset 集合数据（作业）

Zset 也是一种 set 集合，但是 Zset 集合与之前的 set 集合最大的区别在于：可以对元素进行排序（数据是有序的），Zset 可以为每个元素给定分值（它能排序就是根据这个分值来的），例如很多搜索引擎上都有一些热点搜索的关键词，就可以直接通过 Zset 数据类型实现。

▶ zadd key score member [score member ...]：

增加数据 ▶ zrange key start stop [withscoers] 取出集合内容发现了是按照分值进行排序的，而不是按照添加的顺序排序，默认是升序排序（按照分值从小到大排序）。

▶同时查询分值 ▶ zrevrange key start stop [WITHSCORES] ：

按照分值降序排列 ▶ zincrby key increment member 当关键词被搜索的时候可能要对关键字的分值进行增长 ▶ zrem key value 删除指定的内容，如果删除成功返回 1 返回值就是删除的元素个数 ▶ zrank key member 取得指定的元素的序号，因为添加时候就是按照分值已经排序了，所以每个数据都有自己的序号（不是分值） ▶ zrangebyscore key min max 取得指定分值范围的元素 闭区间，[10,15] ▶ zcount key min max 取得指定分值范围的数据的数量 ▶ zremrangebyrank key start stop

根据数据的下标（不是分值）范围删除数据返回值是删除的元素的个数，索引是闭区间（包括了开始和结束的索引的元素）。

删除的是下标为 0 、1、2 的元素，一共三个。

## 9.6 GEO 数据处理

Redis 从 3.2 版本之后开始追加了地理数据的检索操作，就像经常打开一些外卖平台的配送的店铺等信息，可以看到距离你有多少千米的信息，其实就可以存放到 Redis 数据库里面，所有的地理数据的信息都是以经纬度坐标的形式保存的，保存之后，所有地理信息就都可以进行检索操作了，如果要想知道某一个位置的经纬度可以直接通过 “http://api.map.baidu.com/lbsapi/getpoint/index.html"查看。

如果你要进行开发需要程序读取就可能要调用第三方接口计算 从当前位置到北京故宫的距离知道两个点的经纬度即可。

北京首都国进机场： 116.61 40.09 深圳富通海智科技园-3 栋 114.14 22.64 任意选取 10 个坐标

## 1 贵阳东站 106.752374 26.671344 贵阳东站

## 2 贵阳北站 106.67936 26.626396 贵阳北站

## 3 物资大厦 106.721636 26.590491 物资大厦

## 4 贵州省电信大楼 106.724419 26.590283 贵州省电信大楼

## 5 智诚大厦 106.719999 26.59101 智诚大厦

## 6 贵阳站 106.709042 26.562634 贵阳站

## 7 银海大厦 106.718919 26.592423 银海大厦

## 8 霸王茶姬 106.721332 26.590681 霸王茶姬

## 9 裙楼商场 106.721807 26.590759 裙楼商场

## 10 贵阳市第八幼儿园 106.7231 26.59067 幼儿园

上面的十个点是任意找的，但是坐标是准确的，接下来要将上面的 10 个点的坐标存入 redis ▶ geoadd key longitude latitude member [longitude latitude member ...] 将坐标存入到 redis 我们添加了 10 个坐标，这 10 个坐标作为一组，组的名字是 points。

▶ geopos key member [member ...]：查询坐标值 ▶ geodist key member1 member2 [m|km|ft|mi] ：计算两个坐标的直线距离：

▶ georadius key longitude latitude radius m|km|ft|mi： 查询指定半径内的标志性建筑物：

总共查找到了四个坐标。

▶根据距离降序排序（由远到近排序） ▶选择出在指定半径范围类距离最远的两个建筑实际测量： 测量北京首都国际机场到深圳北站的直线距离准备出这个两个点的经纬度：北京国际机场（116.609226,40.082852），深圳北站（114.035067,22.613654） 通过百度的测距功能测出直线距离（https://map.baidu.com/）
