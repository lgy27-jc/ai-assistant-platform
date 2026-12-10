# Python 基础

## 1. 变量与数据类型

Python 是动态类型语言：变量不需要声明类型，赋值时由对象决定类型。
常见内置类型包括整数 `int`、浮点数 `float`、字符串 `str`、布尔 `bool` 与空值 `None`。

```python
age = 18            # int
price = 9.9         # float
name = "码帮智"      # str
is_vip = False      # bool
nothing = None      # NoneType

print(type(age), type(price), type(name))
```

变量名区分大小写，建议使用小写下划线风格（snake_case）。类型可以随时改变，
但同一个变量频繁改变类型会降低可读性。

## 2. 运算符与表达式

算术运算符：`+ - * / // % **`。其中 `/` 永远返回浮点数，`//` 是向下取整的整除。
比较运算符返回布尔值，逻辑运算符使用 `and`、`or`、`not`。

```python
print(7 / 2)    # 3.5
print(7 // 2)   # 3
print(7 % 2)    # 1
print(2 ** 10)  # 1024
print(1 < 2 and "a" in "abc")
```

字符串支持拼接与格式化。推荐使用 f-string，把变量直接嵌入字符串，避免手动拼接出错。

```python
name = "小明"
score = 92.5
print(f"{name} 的成绩是 {score:.1f} 分")
```

## 3. 流程控制

`if / elif / else` 根据条件选择分支；`for` 用于遍历可迭代对象；`while` 在条件成立时循环。
`break` 立即结束循环，`continue` 跳过本次进入下一次。

```python
for index in range(1, 6):
    if index == 4:
        continue
    if index == 5:
        break
    print(index)
```

注意缩进：Python 用缩进表示代码块，通常是 4 个空格。缩进错误会直接导致语法错误。

## 4. 函数

使用 `def` 定义函数，参数可以有默认值，返回值用 `return`。
函数内部定义的变量是局部变量，函数外无法访问。

```python
def calculate_average(scores, *, drop_lowest=False):
    """计算平均分；drop_lowest 为 True 时去掉一个最低分。"""
    if not scores:
        return 0.0
    data = list(scores)
    if drop_lowest and len(data) > 1:
        data.remove(min(data))
    return sum(data) / len(data)
```

上面的函数演示了三个常见写法：类型无关的序列处理、关键字参数、空输入保护。
调用时优先使用关键字参数，意图更清晰。

## 5. 异常处理

程序可能遇到除零、类型错误、文件不存在等异常。使用 `try / except / finally` 捕获并处理，
不要让异常直接冒泡到用户界面。

```python
def safe_divide(a, b):
    try:
        return a / b
    except ZeroDivisionError:
        return None
    finally:
        print("计算结束")

print(safe_divide(10, 2))
print(safe_divide(10, 0))
```

捕获异常时应尽量指明具体类型，避免使用裸 `except:` 掩盖真正的错误。
