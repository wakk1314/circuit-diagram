"""示例 1：一阶 RC 低通滤波器（最简结构，验证端点吸附与网络表）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from circuit import Circuit


def build():
    c = Circuit(title="一阶 RC 低通滤波器")

    v = c.add("vsource", 200, 400, rot=90, ref="V1", value="5V / 1kHz")
    r = c.add("resistor", 320, 200, ref="R1", value="1kΩ")
    cap = c.add("capacitor", 450, 300, rot=90, ref="C1", value="100nF")
    tp = c.add("testpoint", 600, 200, ref="OUT")
    c.add("ground", 320, 430)

    c.wire(v.pin("1"), r.pin("1"))          # 自动在 (200,200) 拐弯
    c.wire(r.pin("2"), (450, 200))
    c.wire((450, 200), cap.pin("1"))
    c.wire(cap.pin("2"), (450, 430))
    c.wire((450, 430), v.pin("2"))
    c.dot(450, 200)                          # 三线交汇点
    c.dot(320, 430)                          # 接地分支点
    c.wire((450, 200), tp.pin("1"))

    c.note(320, 480, "截止频率 f_c = 1/(2πRC) ≈ 1.59 kHz")
    return c


if __name__ == "__main__":
    circ = build()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "rc_lowpass.svg")
    circ.save(out)
    print("\n网络表：")
    for net in circ.nets():
        print("  " + " —— ".join(net))
