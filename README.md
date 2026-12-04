# circuit-diagram

用纯 Python 标准库画电路原理图，输出矢量 SVG。内置校验器，**画错就拒绝出图**——导线不会断在离引脚 2px 的地方，元件也不会叠在一起。

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)

## 它解决什么问题

用代码画电路图的库不少，痛点几乎都出在同一处：**符号摆好了，连线差一点点**。差 1 像素肉眼看不出来，但导出、缩放、印刷时就露馅；元件一多，包围盒还会互相压住。

这个项目的做法是把这些错误变成**编译期错误**：

| 能力 | 做法 |
|---|---|
| 连线不断 | 端点自动吸附到 6px 内最近的引脚；悬空端点直接报错 |
| 元件不重叠 | 所有符号按包围盒两两检测，重叠即报错并给出位移建议 |
| 不画斜线 | 只给两端点，自动插入 90° 拐点；手动给点也必须横平竖直 |
| 节点规范 | 三条线交汇或 T 接漏画节点，报 `TEE_NO_DOT` |
| 拓扑可查 | `nets()` 输出每个网络的引脚清单，反向核对电路接法 |

## 效果

| 一阶 RC 低通 | 运放反相放大 |
|---|---|
| ![RC](assets/sample_rc_lowpass.png) | ![OpAmp](assets/sample_opamp.png) |

分压偏置共射放大：

![CE Amplifier](assets/sample_ce_amp.png)

三张图均由仓库内示例脚本生成，校验结果均为 `0 个错误 0 个警告`。

## 安装

这个仓库本身就是一个 Skill 目录，直接克隆到技能根目录即可：

```bash
git clone https://github.com/wakk1314/circuit-diagram.git \
  ~/.doubao/agent_mode/workspace/.user_skills/circuit-diagram
```

Windows PowerShell：

```powershell
git clone https://github.com/wakk1314/circuit-diagram.git `
  "$env:USERPROFILE\AppData\Local\Doubao\User Data\Default\.doubao\agent_mode\workspace\.user_skills\circuit-diagram"
```

也可以直接下载 ZIP 解压到同一位置。没有第三方依赖，Python 3.8+ 即可运行。

```bash
curl -L -o circuit-diagram.zip https://github.com/wakk1314/circuit-diagram/archive/refs/heads/main.zip
```

Windows 上更省事：下载 ZIP 解压后，在解压出的目录里双击 `install.bat`（或 `powershell -ExecutionPolicy Bypass -File install.ps1`），脚本会自动复制到技能根目录。目标目录已存在时先删掉旧的，否则 git clone 会因目录非空而失败。

## 快速开始

```python
import sys
sys.path.insert(0, "circuit-diagram/scripts")
from circuit import Circuit

c = Circuit(title="一阶 RC 低通滤波器")

v   = c.add("vsource",   200, 400, rot=90, ref="V1", value="5V / 1kHz")
r   = c.add("resistor",  320, 200, ref="R1", value="1kΩ")
cap = c.add("capacitor", 450, 300, rot=90, ref="C1", value="100nF")
tp  = c.add("testpoint", 600, 200, ref="OUT")
c.add("ground", 320, 430)

c.wire(v.pin("1"), r.pin("1"))      # 自动在 (200,200) 拐弯
c.wire(r.pin("2"), (450, 200))
c.wire((450, 200), cap.pin("1"))
c.wire(cap.pin("2"), (450, 430))
c.wire((450, 430), v.pin("2"))
c.wire((450, 200), tp.pin("1"))
c.dot(450, 200)                     # 三线交汇
c.dot(320, 430)                     # T 接

c.save("rc_lowpass.svg")
```

运行后会先打印体检报告：

```
电路校验：0 个错误，0 个警告
已生成: rc_lowpass.svg

网络表：
  R1.1 —— V1.1
  C1.2 —— V1.2 —— ground.1
  C1.1 —— OUT.1 —— R1.2
```

有错误时不写文件，直接抛 `CircuitError`，并告诉你改到哪：

```
[错误] OVERLAP: R1(300,200) 与 C1(300,210) 包围盒重叠 64×26
        建议: 把 C1 的 x 向右移到 380（或 y 向下移到 250）
```

## 元件库

27 种符号，覆盖模电、数电与传感器接口的常见器件：

- **无源**：电阻（IEC / ANSI）、无极性电容、电解电容、电感、电位器、热敏电阻
- **半导体**：二极管、稳压管、LED、NPN / PNP、NMOS / PMOS
- **集成**：三端运放、五端运放（带电源脚）
- **电源与地**：直流源、交流源、电流源、电池、地、VCC
- **其它**：开关、保险丝、指示灯、晶振、变压器、表头、测试点

符号用局部坐标定义，加新器件只需在 `scripts/symbols.py` 里追加十几行，格式见 `references/symbol-catalog.md`。

## 校验错误码

| 码 | 含义 |
|---|---|
| `FLOATING_END` | 导线端点悬空，没接到任何引脚或导线 |
| `OVERLAP` | 两个元件包围盒重叠 |
| `THROUGH_PART` | 导线穿过元件本体 |
| `TEE_NO_DOT` | 端点搭在别的线中段，却没画连接点 |
| `DIAGONAL` | 出现斜线段 |
| `ZERO_SEG` | 零长度线段（多半是两个引脚直接重合） |
| `GRID` | 坐标不在 10px 栅格上 |
| `PIN_OPEN` | 引脚未接线（警告，不阻断） |
| `OUT_OF_CANVAS` | 内容超出指定画布 |

## 导出位图

SVG 是矢量主交付。需要 PNG 时用浏览器无头渲染：

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new `
  --disable-gpu --hide-scrollbars --user-data-dir="$env:TEMP\shot1" `
  --window-size=1400,900 --screenshot="out.png" "file:///C:/abs/path/out.svg"
```

批量截图时每条命令换一个 `--user-data-dir`，否则浏览器复用进程会漏拍。

## 目录结构

```
circuit-diagram/
├── SKILL.md                     # Skill 入口：工作流、规则、错误码速查
├── scripts/
│   ├── circuit.py               # 渲染引擎 + 校验器 + 网络表
│   ├── symbols.py               # 27 种元件符号定义
│   └── examples/                # 三个可运行示例（RC / 运放 / 共射）
├── references/
│   ├── symbol-catalog.md        # 元件清单、引脚名、尺寸、新增符号写法
│   ├── layout-guide.md          # 栅格、分区、走线避让、常见电路版式
│   └── api-reference.md         # 完整 API 与校验规则
└── assets/                      # 成品样张
```

## 运行示例

```bash
python scripts/examples/rc_lowpass.py
python scripts/examples/opamp_inverting.py
python scripts/examples/ce_amplifier.py
```

三个示例同时充当回归测试：任何一个出现非零错误数，说明引擎被改坏了。

## 设计取舍

- **只做横竖走线**：斜线在原理图里既难对齐也难维护，直接禁掉，用自动拐点补足表达力。
- **不做自动布线**：全自动布线在密集图纸上几乎必然出现穿件和交叉，人工给关键拐点更可控；引擎负责校验而不是替用户决定拓扑。
- **坐标锁 10px 栅格**：所有引脚间距取 10 的倍数，旋转 90° 后依然对齐，避免浮点误差累积。
- **零依赖**：只用标准库，装到任何有 Python 的机器上都能跑，不需要 Cairo、Graphviz 或 LaTeX。

## License

[MIT](LICENSE)
