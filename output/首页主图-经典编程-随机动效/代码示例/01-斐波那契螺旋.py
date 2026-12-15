from turtle import *
bgcolor("#061845")
color("gold")
left(90)

a, b = 1, 1
for i in range(8):
    circle(8*a, 90)
    a, b = b, a+b

done()
