# API 参考

## 引入

```python
import sys
sys.path.insert(0, r"<技能目录>\scripts")
from circuit import Circuit, Part, CircuitError, Issue
```

## Circuit

```python
Circuit(title="", width=None, height=None, padding=28, strict=True)
```

| 参数 | 说明 |
|---|---|
| `title` | 图纸标题，居中排在图形上方；空串则不画 |
| `width` / `height` | 指定画布尺寸（像素）。为 `None` 时按内容自动裁切 |
| `padding` | 内容四周留白，默认 28 |
| `strict` | 保留字段，默认校验始终开启 |

### add()

```python
part = c.add(kind, x, y, rot=0, ref="", value="", mirror=False, label="auto")
```

- `kind`：符号名，见 `symbol-catalog.md`
- `x, y`：符号中心坐标，非 10 的倍数会被自动吸附并记录一条 `SNAP` 提示
- `rot`：`0 / 90 / 180 / 270`，顺时针
- `mirror`：左右翻转
- `label`：`"auto"`（默认）或 `"top" / "bottom" / "left" / "right" / "none"`
- 返回 `Part`

### wire()

```python
c.wire(p1, p2, mode="auto")            # 两点，自动加拐点
c.wire(p1, p2, p3, p4)                 # 多点折线，每段必须横或直
c.wire(a, b, mode="vh")                # 强制先竖后横
```

- 实参可以是 `(x, y)` 元组，也可以是 `part.pin("1")`
- 首末端点会自动吸附到 6px 内最近的引脚
- `mode="auto"`：垂直位移更大时先竖后横，否则先横后竖

### dot()

```python
c.dot(x, y)
```

电气连接点（实心圆，半径 4.4px）。三条以上导线交汇、T 接必须调用。

### note()

```python
c.note(x, y, "截止频率 f_c ≈ 1.59 kHz", size=13, anchor="middle")
```

注意事项/公式注释，不参与电气校验，但计入版面边界。

### nets()

```python
for net in c.nets():
    print(" —— ".join(net))
```

按导线连通性做并查集，返回 `[["R1.1", "V1.1"], ...]`。T 接点（落在其他线段内部）也会参与连通。**这是核对拓扑最可靠的手段。**

### validate() / report()

```python
issues = c.validate()          # -> list[Issue]
text, n_error = c.report()     # -> 中文报告文本, 错误数
```

### save()

```python
c.save("out.svg")              # 校验不通过会抛 CircuitError，不写文件
c.save("out.svg", force=True)  # 强制写出（仅调试用，交付禁用）
c.save("out.svg", check=False) # 不校验
```

### render()

```python
svg_text = c.render()          # 返回 SVG 字符串，不落盘
```

## Part

| 成员 | 说明 |
|---|---|
| `part.pins` | `{"1": (x, y), ...}` 全局引脚坐标 |
| `part.pin("1")` | 取单个引脚坐标，引脚名不存在时报错并列出可用引脚 |
| `part.name` | `ref` 或自动编号（如 `ground#2`） |
| `part.bbox` | 轴对齐包围盒 `(x0, y0, x1, y1)` |
| `part.x` / `part.y` / `part.rot` | 锚点与朝向 |

## 校验规则

| 码 | 级别 | 判定 |
|---|---|---|
| `GRID` | error | 元件锚点、引脚、导线点不在 10px 网格 |
| `ZERO_SEG` | error | 导线存在零长度线段 |
| `DIAGONAL` | error | 导线段同时有 dx、dy |
| `OVERLAP` | error | 两元件包围盒重叠 > 0.5px |
| `THROUGH_PART` | error | 导线进入元件包围盒内部（收缩 4px 后）超过阈值：端点在该元件引脚上放宽到 10px，否则 2px |
| `FLOATING_END` | error | 导线端点既不在引脚上，也不在其他导线端点/线段上 |
| `TEE_NO_DOT` | error | 端点落在别的线段内部但没有 `dot` |
| `PIN_OPEN` | warn | 引脚没有任何导线连接 |
| `OUT_OF_CANVAS` | error | 指定了 `width/height` 时内容越界 |
| `SNAP` | info | 锚点被自动对齐到网格 |

## 常见坑

1. **两引脚重合当连接**：`R1.pin("2")` 与 `R2.pin("1")` 坐标相同会报 `ZERO_SEG`，中间留 20px 用导线连。
2. **导线从一个引脚穿到另一侧**：会被判 `THROUGH_PART`，改成绕行。
3. **导线端点差 5px 没接上**：`wire` 自动吸附能救回来，但超过 6px 就报 `FLOATING_END`。
4. **运放电源脚**：`opamp5` 的 `V+` / `V-` 在三角形上下各 60px 处，接线时直接 `wire(op.pin("V+"), (x, y))`。
5. **标签压字**：默认位置不满意时先改朝向，再改 `label=`，最后才手动 `note()`。
6. **中文与欧姆符号**：SVG 已指定 `Microsoft YaHei / PingFang SC / Noto Sans SC` 字体栈；`Ω`、`μ` 在 Windows 与 macOS 上均正常显示。
