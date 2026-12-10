# 面向对象编程

## 1. 类与对象

类是对象的模板，对象是类的实例。使用 `class` 定义类，`__init__` 负责初始化实例属性。
实例方法的第一个参数约定为 `self`，指向当前对象。

```python
class Student:
    def __init__(self, name, score=0):
        self.name = name
        self.score = score

    def is_pass(self):
        return self.score >= 60

alice = Student("Alice", 88)
print(alice.name, alice.is_pass())
```

属性建议在 `__init__` 中初始化，避免不同实例拥有不一致的属性集合。

## 2. 封装

以单下划线开头的属性（如 `_score`）表示约定上的内部属性；双下划线开头的属性会触发名称改写，
用于避免子类意外覆盖。需要受控访问时使用 `@property` 与 setter。

```python
class Account:
    def __init__(self, balance=0):
        self._balance = balance

    @property
    def balance(self):
        return self._balance

    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("金额必须为正数")
        self._balance += amount
```

封装的目的不是隐藏数据本身，而是把「校验规则」集中在类内部，调用方无法绕过。

## 3. 继承

子类继承父类的属性与方法，可以重写父类方法，也可以通过 `super()` 复用父类实现。
继承表达的是「is-a」关系：猫是一种动物，所以猫可以继承动物。

```python
class Animal:
    def __init__(self, name):
        self.name = name

    def speak(self):
        return "..."

class Dog(Animal):
    def speak(self):
        return f"{self.name} 说：汪"

class Cat(Animal):
    def speak(self):
        return f"{self.name} 说：喵"
```

不要为了复用几行代码而滥用继承；「has-a」关系应该使用组合。

## 4. 多态

多态指同一接口在不同类型上有不同实现。调用方只依赖父类接口，不需要知道具体子类。
下面的函数对任何 Animal 子类都成立：

```python
def describe(animal: Animal):
    print(animal.speak())

for item in [Dog("旺财"), Cat("咪咪")]:
    describe(item)
```

多态让新增类型时不需要修改调用方代码，这正是「对扩展开放、对修改关闭」的体现。

## 5. 常用魔术方法

`__str__` 控制 print 的输出，`__repr__` 用于调试，`__eq__` 定义相等判断，
`__len__` 支持 len()。实现这些方法可以让自定义对象像内置类型一样自然使用。

```python
class Vector:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, other):
        return Vector(self.x + other.x, self.y + other.y)

    def __repr__(self):
        return f"Vector({self.x}, {self.y})"

print(Vector(1, 2) + Vector(3, 4))
```
