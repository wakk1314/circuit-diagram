---
name: circuit-diagram
description: 用 Python 标准库绘制电路原理图并输出矢量 SVG，内置校验器强制保证导线不断、元器件不重叠。适用于电子电气类原理图：电阻/电容/电感、二极管/稳压管/LED、三极管/MOS 管、运放、电源与地、开关、晶振、变压器、电位器、热敏电阻，以及放大电路、滤波电路、整流稳压、分压偏置、传感器接口等模电数电图纸。用户说“画电路图/画原理图/画个 schematic”“把这个电路画出来”“连线别断、元件别重叠”“按节点画图”时使用。
---

# 电路原理图绘制

## 核心思路

不要手写 SVG 坐标。用 `scripts/circuit.py` 的 DSL 描述电路，引擎负责渲染和体检：

1. **端点吸附**：`wire()` 会把端点自动吸到 6px 内最近的引脚，杜绝“差几像素断线”。
2. **自动拐弯**：只给两个不共线的点，自动插入 90° 拐点。
3. **硬校验**：悬空端点、T 接缺节点、元件重叠、导线穿件、斜线、脱离网格 → 直接报错并**拒绝写出文件**。
4. **网络表**：输出每个 net 上挂的引脚，用来核对拓扑是否和设计意图一致。

## 快速开始

```python
import sys
sys.path.insert(0, r"<本技能目录>\scripts")
from circuit import Circuit

c = Circuit(title="一阶 RC 低通滤波器")
v = c.add("vsource", 200, 400, rot=90, ref="V1", value="5V")
r = c.add("resistor", 320, 200, ref="R1", value="1kΩ")
cap = c.add("capacitor", 450, 300, rot=90, ref="C1", value="100nF")
c.add("ground", 320, 430)

c.wire(v.pin("1"), r.pin("1"))     # 自动在 (200,200) 拐弯
c.wire(r.pin("2"), (450, 200))
c.wire((450, 200), cap.pin("1"))
c.dot(320, 430)                     # T 接处必须补节点
c.save("rc_lowpass.svg")
```

运行脚本后**先读校验报告**，`0 个错误` 才继续。示例见 `scripts/examples/`。

## 工作流

1. **拆需求**：列出元件清单（类型、位号、参数）和网络表（谁连谁）。
2. **定画布**：`Circuit(title=...)`；坐标从 (100,100) 起，每个元件位按 40px 估算，留白由引擎自动裁剪。
3. **摆元件**：`add(kind, x, y, rot=0|90|180|270, ref=, value=)`。先摆主通路，再摆偏置/旁路。
4. **连线**：只用 `part.pin("1")` 取坐标，或用整数网格点；一条 `wire` 可以串多个点。
5. **补节点**：三条以上导线交汇、或端点搭在另一条线中段（T 接）→ `c.dot(x, y)`。
6. **跑校验**：`python 脚本.py`，按错误码逐条修。
7. **对网络表**：`circ.nets()` 打印的引脚分组必须和设计一致。
8. **交付**：SVG 为主；需要位图再转 PNG（见下）。

## 错误码速查

| 错误码 | 含义 | 修法 |
|---|---|---|
| `OVERLAP` | 两个元件包围盒重叠 | 按提示的位移挪开，间距留 ≥40px |
| `THROUGH_PART` | 导线穿过元件本体 | 绕到元件外侧走线 |
| `FLOATING_END` | 导线端点没落在任何引脚/导线上 | 改用 `part.pin()` 取坐标 |
| `TEE_NO_DOT` | 端点搭在别的线中段却没画节点 | 在该点 `c.dot(x, y)` |
| `DIAGONAL` | 出现斜线段 | 只给两端点让 `wire` 自动加拐点 |
| `ZERO_SEG` | 零长度线段 | 删掉重复点（多半是两引脚重合） |
| `GRID` | 坐标不在 10px 网格 | 改成 10 的整数倍 |
| `PIN_OPEN`（警告） | 引脚没接线 | 确认是否本就悬空 |
| `OUT_OF_CANVAS` | 超出指定画布 | 加大 `width/height` 或整体平移 |

## 硬性规则

- 连线坐标**一律**取自 `part.pin()`，不要手算引脚位置。
- 三个及以上分支的交点、以及 T 接点，**必须**画 `dot`。
- 元件之间留 ≥40px；导线与其他元件边框留 ≥20px。
- 禁止斜线、禁止从元件本体中间引线、禁止两引脚直接重合“硬接”。
- 每个元件都要给 `ref`，关键元件给 `value`；标签默认自动避让，冲突时用 `label="top|bottom|left|right|none"` 手动指定。

## 输出位图（可选）

SVG 是主交付。要 PNG 时用浏览器无头渲染（Windows 自带 Edge）：

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless=new `
  --disable-gpu --hide-scrollbars --user-data-dir="$env:TEMP\shot1" `
  --window-size=1400,900 --screenshot="out.png" "file:///C:/abs/path/out.svg"
```

批量截图时**每条命令换一个 `--user-data-dir`**，否则 Edge 复用进程会漏拍。

## 参考文档

- `references/symbol-catalog.md` —— 全部元件类型、引脚名、外形尺寸、新增符号写法
- `references/layout-guide.md` —— 栅格、分区、走线避让、常见电路版式
- `references/api-reference.md` —— `Circuit` / `Part` 完整 API 与校验细节
- `assets/` —— 三张成品样张，可直接对照风格

## 交付前自检

- [ ] 校验报告 `0 个错误`
- [ ] 网络表与设计意图逐条对上
- [ ] 每个元件有位号，关键器件有参数
- [ ] 标签没有压住符号或导线
- [ ] 图纸四周留白均匀，无元素被裁切
