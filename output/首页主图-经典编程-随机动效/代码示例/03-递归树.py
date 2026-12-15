from turtle import *
def tree(n, L):
    if not n: return
    fd(L)
    lt(26)
    tree(n-1, L*.7)
    rt(52)
    tree(n-1, L*.7)
    lt(26)
    bk(L)

lt(90)
tree(7, 80)
done()
