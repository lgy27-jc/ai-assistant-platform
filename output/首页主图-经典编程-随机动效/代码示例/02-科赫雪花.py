from turtle import *
turns = 60,-120,60,0

def koch(n):
    if not n:
        return fd(5)
    for a in turns:
        koch(n-1)
        lt(a)

for i in range(3):
    koch(3)
    rt(120)
done()
