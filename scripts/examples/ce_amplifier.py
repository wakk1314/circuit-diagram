"""示例 3：分压偏置共射放大电路（电源轨、T 接点、多分支，校验难度最高）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from circuit import Circuit


def build():
    c = Circuit(title="分压偏置共射放大电路")

    # 器件
    c.add("vcc", 360, 40, ref="VCC")
    r1 = c.add("resistor", 300, 110, rot=90, ref="R1", value="100kΩ")
    r2 = c.add("resistor", 300, 190, rot=90, ref="R2", value="20kΩ")
    rc = c.add("resistor", 420, 70, rot=90, ref="Rc", value="3kΩ")
    re = c.add("resistor", 420, 270, rot=90, ref="Re", value="500Ω")
    q1 = c.add("npn", 400, 150, ref="Q1", value="2N3904")
    c1 = c.add("capacitor", 180, 150, ref="C1", value="10μF")
    c2 = c.add("capacitor", 550, 110, ref="C2", value="10μF")
    vi = c.add("testpoint", 100, 150, ref="vi")
    vo = c.add("testpoint", 660, 110, ref="vo")
    c.add("ground", 360, 320)

    # 电源轨与偏置分压
    c.wire((300, 40), (300, 80))
    c.wire((300, 40), (420, 40))
    c.dot(360, 40)
    c.wire(r1.pin("2"), r2.pin("1"))
    c.wire((300, 150), q1.pin("B"))
    c.dot(300, 150)

    # 集电极、发射极
    c.wire(q1.pin("C"), rc.pin("2"))
    c.wire(q1.pin("C"), c2.pin("1"))
    c.wire(q1.pin("E"), re.pin("1"))

    # 接地母线
    c.wire(r2.pin("2"), (300, 320))
    c.wire(re.pin("2"), (420, 320))
    c.wire((300, 320), (420, 320))
    c.dot(360, 320)

    # 输入、输出耦合
    c.wire(vi.pin("1"), c1.pin("1"))
    c.wire(c1.pin("2"), (300, 150))
    c.wire(c2.pin("2"), vo.pin("1"))
    return c


if __name__ == "__main__":
    circ = build()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "ce_amplifier.svg")
    circ.save(out)
    print("\n网络表：")
    for net in circ.nets():
        print("  " + " —— ".join(net))
