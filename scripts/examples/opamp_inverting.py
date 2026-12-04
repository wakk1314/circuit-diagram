"""示例 2：运放反相放大器（多引脚器件 + 反馈回路绕行）。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from circuit import Circuit


def build():
    c = Circuit(title="反相放大器  Av = -Rf / R1")

    op = c.add("opamp5", 420, 320, ref="U1", value="LM741")
    r1 = c.add("resistor", 230, 300, ref="R1", value="10kΩ")
    rf = c.add("resistor", 400, 110, ref="Rf", value="100kΩ")
    cin = c.add("testpoint", 160, 300, ref="IN")
    cout = c.add("testpoint", 600, 320, ref="OUT")
    c.add("vcc", 420, 220, ref="+12V")
    c.add("ground", 340, 420)
    c.add("ground", 420, 440)

    # 输入回路
    c.wire(cin.pin("1"), r1.pin("1"))
    c.wire(r1.pin("2"), (320, 300))
    c.wire((320, 300), op.pin("-"))
    c.dot(320, 300)

    # 反馈回路：从反相端向上绕到输出
    c.wire((320, 300), (320, 110), rf.pin("1"))
    c.wire(rf.pin("2"), (520, 110), (520, 320))
    c.wire(op.pin("OUT"), (520, 320), cout.pin("1"))
    c.dot(520, 320)

    # 同相端接地、电源引脚
    c.wire(op.pin("+"), (340, 340), (340, 420))
    c.wire(op.pin("V+"), (420, 220))
    c.wire(op.pin("V-"), (420, 440))
    c.note(420, 500, "单电源供电示意：V- 端接地")
    return c


if __name__ == "__main__":
    circ = build()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "opamp_inverting.svg")
    circ.save(out)
    print("\n网络表：")
    for net in circ.nets():
        print("  " + " —— ".join(net))
