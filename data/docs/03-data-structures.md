# 常用数据结构

## 1. 列表 list

列表是有序、可变、可重复的序列，支持下标访问与切片。追加用 `append`，插入用 `insert`，
删除用 `remove` 或 `pop`。

```python
scores = [88, 92, 75]
scores.append(60)
scores.insert(0, 100)
print(scores[1:3])   # 切片，左闭右开
print(len(scores))
```

列表的 `in` 判断是线性扫描，数据量大时复杂度为 O(n)；需要频繁判断存在性时应改用集合。

## 2. 元组 tuple

元组是有序、不可变的序列，常用于表示固定结构的数据，例如坐标、数据库一行记录。
不可变意味着可以作为字典的键。

```python
point = (3, 5)
x, y = point          # 解包
print(x, y)

mapping = {(0, 0): "原点"}
print(mapping[(0, 0)])
```

## 3. 字典 dict

字典保存键值对，键必须可哈希。读取用 `get` 可以避免 KeyError；遍历用 `items()`。
Python 3.7 起字典保持插入顺序。

```python
student = {"name": "小明", "score": 92}
print(student.get("age", 0))
student["age"] = 18
for key, value in student.items():
    print(key, value)
```

字典的查找、插入、删除平均复杂度为 O(1)，是统计词频、做缓存的首选结构。

## 4. 集合 set

集合是无序、不重复的元素集合，支持交集、并集、差集运算，适合去重与成员判断。

```python
tags_a = {"python", "后端", "数据库"}
tags_b = {"python", "前端"}
print(tags_a & tags_b)   # 交集
print(tags_a | tags_b)   # 并集
print(tags_a - tags_b)   # 差集
```

注意：集合元素必须可哈希，因此不能把列表放进集合；需要时先转成元组。

## 5. 推导式与生成器

列表推导式用一行完成「过滤 + 转换」，比手写循环更清晰。数据量很大时使用生成器表达式，
避免一次性占用大量内存。

```python
numbers = range(1, 11)
evens = [n for n in numbers if n % 2 == 0]
squares = {n: n * n for n in numbers}
total = sum(n * n for n in numbers)
print(evens, squares[3], total)
```

可读性优先：推导式超过两层嵌套时，改回普通循环。
