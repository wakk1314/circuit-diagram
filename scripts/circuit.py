"""circuit.py —— 电路原理图绘制引擎（纯标准库，输出 SVG）

设计目标
--------
1. 连线不会断：导线端点自动吸附到元件引脚，端点悬空、T 接缺节点都会被校验器拦下。
2. 元器件不会重叠：所有元件按包围盒做重叠检测，越界、穿件都会报错。
3. 所见即所得：坐标锁在 10px 网格上，导线只能是水平/垂直段，输出矢量 SVG。

典型用法
--------
    from circuit import Circuit

    c = Circuit(title="RC 低通滤波器")
    v = c.add("vsource", 200, 400, rot=90, ref="V1", value="5V")
    r = c.add("resistor", 200, 200, rot=90, ref="R1", value="1k")
    c.wire(v.pin("1"), r.pin("1"))
    c.save("rc_lowpass.svg")
"""

import math
import os
import sys

from symbols import SYMBOLS

GRID = 10
EPS = 0.01
SNAP_TOL = 6.0

INK = "#1b1b1b"
MUTED = "#3d3d3d"
BG = "#ffffff"


# ====================================================================== 工具

def _r(v, n=3):
    return round(v + 0.0, n)


def _on_grid(v):
    return abs(v / GRID - round(v / GRID)) < 1e-6


def _snap_grid(v):
    return round(v / GRID) * GRID


def _rect(x0, y0, x1, y1):
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def _rect_union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _rect_overlap(a, b, tol=0.0):
    """返回重叠区域 (x0,y0,x1,y1)，无重叠返回 None。"""
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x1 - x0 > tol and y1 - y0 > tol:
        return (x0, y0, x1, y1)
    return None


def _point_on_seg(p, a, b, tol=0.5):
    ax, ay = a
    bx, by = b
    px, py = p
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    if abs(cross) > tol * max(1.0, math.hypot(bx - ax, by - ay)):
        return False
    return (min(ax, bx) - tol <= px <= max(ax, bx) + tol and
            min(ay, by) - tol <= py <= max(ay, by) + tol)


def _seg_inside_rect_len(p1, p2, rect):
    """线段落在矩形内部的长度（Liang-Barsky 裁剪）。"""
    x0, y0, x1, y1 = rect
    ax, ay = p1
    bx, by = p2
    dx = bx - ax
    dy = by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if abs(p) < 1e-12:
            if q < 0:
                return 0.0
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return 0.0
    return max(0.0, t1 - t0) * math.hypot(dx, dy)


class CircuitError(Exception):
    pass


class Issue:
    def __init__(self, level, code, msg, hint=""):
        self.level = level      # error / warn / info
        self.code = code
        self.msg = msg
        self.hint = hint

    def __str__(self):
        tag = {"error": "错误", "warn": "警告", "info": "提示"}[self.level]
        s = f"[{tag}] {self.code}: {self.msg}"
        if self.hint:
            s += f"\n        建议: {self.hint}"
        return s


# ====================================================================== 元件

class Part:
    """一个已放置的元件实例。"""

    def __init__(self, kind, x, y, rot=0, ref="", value="", mirror=False, label="auto"):
        if kind not in SYMBOLS:
            raise KeyError(f"未知元件类型 {kind!r}，可用类型见 symbol-catalog.md")
        self.kind = kind
        self.x = float(x)
        self.y = float(y)
        self.rot = int(rot) % 360
        if self.rot not in (0, 90, 180, 270):
            raise ValueError("rot 只能是 0 / 90 / 180 / 270")
        self.mirror = bool(mirror)
        self.ref = ref
        self.value = value
        self.label = label
        self.index = 0
        spec = SYMBOLS[kind]
        self.pins = {name: self._tf(p) for name, p in spec["pins"].items()}
        self.prims = [self._tf_prim(pr) for pr in spec["draw"]]
        self.bbox = self._calc_bbox()

    # -- 坐标变换 ------------------------------------------------------
    def _tf(self, local):
        lx, ly = local
        if self.mirror:
            lx = -lx
        a = math.radians(self.rot)
        c = int(round(math.cos(a)))
        s = int(round(math.sin(a)))
        return (_r(self.x + lx * c - ly * s), _r(self.y + lx * s + ly * c))

    def _tf_prim(self, pr):
        kind = pr[0]
        if kind == "line":
            return ("line", [self._tf(p) for p in pr[1]])
        if kind == "poly":
            return ("poly", [self._tf(p) for p in pr[1]], pr[2], pr[3])
        if kind == "rect":
            x, y, w, h = pr[1]
            corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            return ("poly", [self._tf(p) for p in corners], True, False)
        if kind == "circle":
            cx, cy, r = pr[1]
            return ("circle", (self._tf((cx, cy)) + (r,)), pr[2])
        if kind == "text":
            x, y, s, size, anchor = pr[1]
            return ("text", (self._tf((x, y)) + (s, size, anchor)))
        raise ValueError(f"未知图元 {kind}")

    def _calc_bbox(self):
        xs, ys = [], []
        for pr in self.prims:
            if pr[0] in ("line", "poly"):
                for p in pr[1]:
                    xs.append(p[0])
                    ys.append(p[1])
            elif pr[0] == "circle":
                cx, cy, r = pr[1]
                xs += [cx - r, cx + r]
                ys += [cy - r, cy + r]
            elif pr[0] == "text":
                x, y, s, size, anchor = pr[1]
                w = max(size * 0.62 * len(s), size)
                if anchor == "middle":
                    xs += [x - w / 2, x + w / 2]
                elif anchor == "end":
                    xs += [x - w, x]
                else:
                    xs += [x, x + w]
                ys += [y - size, y + size * 0.3]
        m = 2.0
        return (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)

    # -- 便捷接口 ------------------------------------------------------
    @property
    def name(self):
        return self.ref or f"{self.kind}#{self.index}"

    def pin(self, name):
        """返回引脚全局坐标。"""
        if name not in self.pins:
            raise KeyError(f"{self.name} 没有引脚 {name!r}，"
                           f"可用: {', '.join(self.pins)}")
        return self.pins[name]

    def __repr__(self):
        return f"<Part {self.name} @({self.x:g},{self.y:g}) rot={self.rot}>"


# ====================================================================== 画布

class Circuit:
    def __init__(self, title="", width=None, height=None, padding=28, strict=True):
        self.title = title
        self.width = width
        self.height = height
        self.padding = padding
        self.strict = strict
        self.parts = []
        self.wires = []
        self.dots = []
        self.notes = []
        self._log = []

    # -- 添加图元 ------------------------------------------------------
    def add(self, kind, x, y, rot=0, ref="", value="", mirror=False, label="auto"):
        """放置元件。x,y 为符号中心，锚点会自动对齐到 GRID 网格。"""
        gx, gy = _snap_grid(x), _snap_grid(y)
        if abs(gx - x) > EPS or abs(gy - y) > EPS:
            self._log.append(Issue("info", "SNAP",
                                   f"{ref or kind} 锚点 ({x:g},{y:g}) 已对齐到网格 ({gx:g},{gy:g})"))
        p = Part(kind, gx, gy, rot=rot, ref=ref, value=value,
                 mirror=mirror, label=label)
        p.index = sum(1 for q in self.parts if q.kind == kind) + 1
        self.parts.append(p)
        return p

    def wire(self, *pts, mode="auto", net=""):
        """画正交导线。端点自动吸附到 6px 内最近的引脚。

        只给两个不共线的点时，自动插入 90 度拐点（mode="auto"/"hv"/"vh"）。
        """
        pts = [self._as_pt(p) for p in pts]
        if len(pts) < 2:
            raise ValueError("wire 至少需要两个点")
        pts[0] = self._snap_pin(pts[0])
        pts[-1] = self._snap_pin(pts[-1])
        path = [pts[0]]
        for i in range(1, len(pts)):
            a = path[-1]
            b = pts[i]
            if len(pts) == 2 and abs(a[0] - b[0]) > EPS and abs(a[1] - b[1]) > EPS:
                if mode == "vh" or (mode == "auto" and
                                    abs(b[1] - a[1]) > abs(b[0] - a[0])):
                    path.append((a[0], b[1]))
                else:
                    path.append((b[0], a[1]))
            path.append(b)
        clean = [path[0]]
        for p in path[1:]:
            if abs(p[0] - clean[-1][0]) > EPS or abs(p[1] - clean[-1][1]) > EPS:
                clean.append(p)
        self.wires.append({"pts": clean, "net": net})
        return self.wires[-1]

    def dot(self, x, y):
        """画电气连接点（实心圆），T 接处必须画。"""
        p = self._snap_pin((float(x), float(y)))
        self.dots.append((_snap_grid(p[0]), _snap_grid(p[1])))
        return self.dots[-1]

    def note(self, x, y, text, size=13, anchor="middle"):
        self.notes.append((float(x), float(y), text, size, anchor))

    # -- 内部 ----------------------------------------------------------
    def _as_pt(self, p):
        if isinstance(p, Part):
            raise TypeError("请用 part.pin('1') 取得引脚坐标")
        x, y = p
        return (_r(float(x)), _r(float(y)))

    def _snap_pin(self, p):
        best = None
        bestd = SNAP_TOL
        for part in self.parts:
            for q in part.pins.values():
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < bestd:
                    bestd = d
                    best = q
        return best if best is not None else p

    def _key_points(self):
        ks = []
        for part in self.parts:
            ks.extend(part.pins.values())
        for w in self.wires:
            ks.extend([w["pts"][0], w["pts"][-1]])
        ks.extend(self.dots)
        return ks

    def content_bbox(self):
        bb = None
        for part in self.parts:
            bb = _rect_union(bb, part.bbox)
            for x, y, anchor, txt in self._label_layout(part):
                w = _text_width(txt, 15)
                left = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
                bb = _rect_union(bb, (left, y - 14, left + w, y + 5))
        for w in self.wires:
            for p in w["pts"]:
                bb = _rect_union(bb, (p[0], p[1], p[0], p[1]))
        for d in self.dots:
            bb = _rect_union(bb, (d[0] - 5, d[1] - 5, d[0] + 5, d[1] + 5))
        for n in self.notes:
            x, y, s, size, anchor = n
            w = _text_width(s, size)
            left = x - w / 2 if anchor == "middle" else (x - w if anchor == "end" else x)
            bb = _rect_union(bb, (left, y - size, left + w, y + size * 0.4))
        return bb

    # -- 校验 ----------------------------------------------------------
    def validate(self):
        issues = list(self._log)
        issues += self._check_grid()
        issues += self._check_wires()
        issues += self._check_overlap()
        issues += self._check_wire_through_parts()
        issues += self._check_endpoints()
        issues += self._check_dangling_pins()
        issues += self._check_bounds()
        return issues

    def _check_grid(self):
        out = []
        for part in self.parts:
            name = part.name
            if not _on_grid(part.x) or not _on_grid(part.y):
                out.append(Issue("error", "GRID",
                                 f"{name} 锚点 ({part.x:g},{part.y:g}) 不在 {GRID}px 网格上",
                                 f"改为 ({_snap_grid(part.x):g},{_snap_grid(part.y):g})"))
            for pn, q in part.pins.items():
                if not _on_grid(q[0]) or not _on_grid(q[1]):
                    out.append(Issue("error", "GRID",
                                     f"{name}.{pn} 引脚 ({q[0]:g},{q[1]:g}) 不在网格上",
                                     "移动元件使其对齐网格"))
        for i, w in enumerate(self.wires):
            for p in w["pts"]:
                if not _on_grid(p[0]) or not _on_grid(p[1]):
                    out.append(Issue("error", "GRID",
                                     f"第 {i + 1} 条导线端点/拐点 ({p[0]:g},{p[1]:g}) 不在网格上",
                                     f"改为 ({_snap_grid(p[0]):g},{_snap_grid(p[1]):g})"))
        return out

    def _check_wires(self):
        out = []
        for i, w in enumerate(self.wires):
            for k in range(len(w["pts"]) - 1):
                a, b = w["pts"][k], w["pts"][k + 1]
                dx = abs(b[0] - a[0])
                dy = abs(b[1] - a[1])
                if dx < EPS and dy < EPS:
                    out.append(Issue("error", "ZERO_SEG",
                                     f"第 {i + 1} 条导线存在零长度线段于 ({a[0]:g},{a[1]:g})",
                                     "删除重复点"))
                elif dx > EPS and dy > EPS:
                    out.append(Issue("error", "DIAGONAL",
                                     f"第 {i + 1} 条导线 ({a[0]:g},{a[1]:g})→({b[0]:g},{b[1]:g}) 是斜线",
                                     "改用水平/垂直段，或只给两个端点让 wire 自动加拐点"))
        return out

    def _check_overlap(self):
        out = []
        parts = self.parts
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                a, b = parts[i], parts[j]
                ov = _rect_overlap(a.bbox, b.bbox, tol=0.5)
                if not ov:
                    continue
                w = ov[2] - ov[0]
                h = ov[3] - ov[1]
                na = a.name
                nb = b.name
                move = int(math.ceil((w + GRID) / GRID) * GRID)
                out.append(Issue("error", "OVERLAP",
                                 f"{na}({a.x:g},{a.y:g}) 与 {nb}({b.x:g},{b.y:g}) 包围盒重叠 "
                                 f"{w:.0f}×{h:.0f}",
                                 f"把 {nb} 的 x 向右移到 {_snap_grid(b.x) + move:g}"
                                 f"（或 y 向下移到 {_snap_grid(b.y) + int(math.ceil((h + GRID) / GRID) * GRID):g}）"))
        return out

    def _check_wire_through_parts(self):
        out = []
        for i, w in enumerate(self.wires):
            for k in range(len(w["pts"]) - 1):
                a, b = w["pts"][k], w["pts"][k + 1]
                for part in self.parts:
                    x0, y0, x1, y1 = part.bbox
                    inner = (x0 + 4, y0 + 4, x1 - 4, y1 - 4)
                    if inner[2] <= inner[0] or inner[3] <= inner[1]:
                        continue
                    touching = any(
                        math.hypot(q[0] - a[0], q[1] - a[1]) < 0.5 or
                        math.hypot(q[0] - b[0], q[1] - b[1]) < 0.5
                        for q in part.pins.values())
                    limit = 10.0 if touching else 2.0
                    ln = _seg_inside_rect_len(a, b, inner)
                    if ln > limit:
                        out.append(Issue("error", "THROUGH_PART",
                                         f"第 {i + 1} 条导线 {a}→{b} 穿过元件 {part.name}"
                                         f"（进入 {ln:.0f}px）",
                                         "把导线绕到元件外侧，或挪开该元件"))
        return out

    def _check_endpoints(self):
        out = []
        segs = []
        for wi, w in enumerate(self.wires):
            for k in range(len(w["pts"]) - 1):
                segs.append((wi, w["pts"][k], w["pts"][k + 1]))
        pins = [(part, pn, q) for part in self.parts for pn, q in part.pins.items()]
        for wi, w in enumerate(self.wires):
            for end in (w["pts"][0], w["pts"][-1]):
                hit_pin = any(math.hypot(q[0] - end[0], q[1] - end[1]) < 0.5
                              for _, _, q in pins)
                if hit_pin:
                    continue
                touch_other = False
                for wj, a, b in segs:
                    if wj == wi:
                        continue
                    if (math.hypot(a[0] - end[0], a[1] - end[1]) < 0.5 or
                            math.hypot(b[0] - end[0], b[1] - end[1]) < 0.5):
                        touch_other = True
                        break
                    if _point_on_seg(end, a, b, tol=0.6):
                        has_dot = any(math.hypot(d[0] - end[0], d[1] - end[1]) < 0.5
                                      for d in self.dots)
                        if has_dot:
                            touch_other = True
                        else:
                            out.append(Issue("error", "TEE_NO_DOT",
                                             f"第 {wi + 1} 条导线端点 ({end[0]:g},{end[1]:g}) "
                                             f"搭在第 {wj + 1} 条导线中间，但没有连接点",
                                             f"在 ({end[0]:g},{end[1]:g}) 处加 c.dot({end[0]:g}, {end[1]:g})"))
                            touch_other = True
                        break
                if not touch_other:
                    out.append(Issue("error", "FLOATING_END",
                                     f"第 {wi + 1} 条导线端点 ({end[0]:g},{end[1]:g}) 悬空，"
                                     f"没有落在任何引脚或导线上",
                                     "改用 part.pin('1') 取引脚坐标，或把端点移到最近的引脚"))
        return out

    def _check_dangling_pins(self):
        out = []
        ends = []
        segs = []
        for w in self.wires:
            ends += [w["pts"][0], w["pts"][-1]]
            for k in range(len(w["pts"]) - 1):
                segs.append((w["pts"][k], w["pts"][k + 1]))
        for part in self.parts:
            for pn, q in part.pins.items():
                if any(math.hypot(e[0] - q[0], e[1] - q[1]) < 0.5 for e in ends):
                    continue
                if any(_point_on_seg(q, a, b, tol=0.5) for a, b in segs):
                    continue
                out.append(Issue("warn", "PIN_OPEN",
                                 f"{part.name}.{pn} 引脚 ({q[0]:g},{q[1]:g}) 没有导线连接",
                                 "确认该引脚本就悬空；若应连接，从该引脚引出导线"))
        return out

    def _check_bounds(self):
        out = []
        if self.width is None or self.height is None:
            return out
        bb = self.content_bbox()
        if bb is None:
            return out
        if bb[0] < 0 or bb[1] < 0 or bb[2] > self.width or bb[3] > self.height:
            out.append(Issue("error", "OUT_OF_CANVAS",
                             f"图形范围 ({bb[0]:.0f},{bb[1]:.0f})-({bb[2]:.0f},{bb[3]:.0f}) "
                             f"超出画布 {self.width}×{self.height}",
                             "增大 width/height，或整体平移元件"))
        return out

    # -- 网络表 --------------------------------------------------------
    def nets(self):
        """按导线连通性推导网络表，返回 [[引脚名, ...], ...]。"""
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        def key(p):
            return (round(p[0], 3), round(p[1], 3))

        kp = [key(p) for p in self._key_points()]
        for part in self.parts:
            for q in part.pins.values():
                find(key(q))
        for d in self.dots:
            find(key(d))

        for w in self.wires:
            for k in range(len(w["pts"]) - 1):
                a, b = w["pts"][k], w["pts"][k + 1]
                on = [key(a), key(b)]
                for p in kp:
                    if p in on:
                        continue
                    if _point_on_seg(p, a, b, tol=0.6):
                        on.append(p)
                on.sort(key=lambda p: math.hypot(p[0] - a[0], p[1] - a[1]))
                for i in range(len(on) - 1):
                    union(on[i], on[i + 1])

        groups = {}
        for part in self.parts:
            for pn, q in part.pins.items():
                groups.setdefault(find(key(q)), []).append(f"{part.name}.{pn}")
        return [sorted(v) for v in groups.values() if len(v) > 1]

    # -- 渲染 ----------------------------------------------------------
    def render(self):
        bb = self.content_bbox()
        if bb is None:
            raise CircuitError("画布是空的，先 add 元件或 wire")
        pad = self.padding
        vx = bb[0] - pad
        vy = bb[1] - pad - (34 if self.title else 0)
        vw = bb[2] - bb[0] + 2 * pad
        vh = bb[3] - bb[1] + 2 * pad + (34 if self.title else 0)
        if self.width and self.height:
            vw, vh = float(self.width), float(self.height)
            vx = (bb[0] + bb[2]) / 2 - vw / 2
            vy = (bb[1] + bb[3]) / 2 - vh / 2 - (17 if self.title else 0)

        out = []
        out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{vw:.0f}" '
                   f'height="{vh:.0f}" viewBox="{vx:.1f} {vy:.1f} {vw:.1f} {vh:.1f}">')
        out.append("<style>")
        out.append(".w{fill:none;stroke:%s;stroke-width:2.1;stroke-linecap:round;"
                   "stroke-linejoin:round}" % INK)
        out.append(".f{fill:%s;stroke:none}" % INK)
        out.append(".t{fill:none;stroke:%s;stroke-width:1.4;stroke-linecap:round;"
                   "stroke-linejoin:round}" % MUTED)
        out.append("text{font-family:'Microsoft YaHei','PingFang SC','Noto Sans SC',"
                   "'Source Han Sans SC',sans-serif;fill:%s}" % INK)
        out.append(".ref{font-size:15px;font-weight:600}")
        out.append(".val{font-size:14px;fill:#333333}")
        out.append(".note{font-size:13px;fill:#555555}")
        out.append(".title{font-size:20px;font-weight:600}")
        out.append("</style>")
        out.append(f'<rect x="{vx:.1f}" y="{vy:.1f}" width="{vw:.1f}" height="{vh:.1f}" '
                   f'fill="{BG}"/>')

        # 元件
        out.append('<g id="symbols">')
        for part in self.parts:
            out.extend(self._render_prims(part.prims))
        out.append("</g>")

        # 导线
        out.append('<g id="wires">')
        for w in self.wires:
            pts = " ".join(f"{p[0]:g},{p[1]:g}" for p in w["pts"])
            out.append(f'<polyline class="w" points="{pts}"/>')
        out.append("</g>")

        # 连接点
        if self.dots:
            out.append('<g id="junctions">')
            for d in self.dots:
                out.append(f'<circle class="f" cx="{d[0]:g}" cy="{d[1]:g}" r="4.4"/>')
            out.append("</g>")

        # 文字
        out.append('<g id="labels">')
        for part in self.parts:
            out.extend(self._render_labels(part))
        for x, y, s, size, anchor in self.notes:
            out.append(f'<text class="note" x="{x:g}" y="{y:g}" font-size="{size}" '
                       f'text-anchor="{anchor}">{_esc(s)}</text>')
        if self.title:
            cx = (bb[0] + bb[2]) / 2
            out.append(f'<text class="title" x="{cx:g}" y="{bb[1] - pad - 4:g}" '
                       f'text-anchor="middle">{_esc(self.title)}</text>')
        out.append("</g>")
        out.append("</svg>")
        return "\n".join(out)

    def _render_prims(self, prims):
        out = []
        for pr in prims:
            kind = pr[0]
            if kind == "line":
                pts = " ".join(f"{p[0]:g},{p[1]:g}" for p in pr[1])
                out.append(f'<polyline class="w" points="{pts}"/>')
            elif kind == "poly":
                pts = " ".join(f"{p[0]:g},{p[1]:g}" for p in pr[1])
                tag = "polygon" if pr[2] else "polyline"
                cls = "f" if pr[3] else "w"
                out.append(f'<{tag} class="{cls}" points="{pts}"/>')
            elif kind == "circle":
                cx, cy, r = pr[1]
                cls = "f" if pr[2] else "w"
                out.append(f'<circle class="{cls}" cx="{cx:g}" cy="{cy:g}" r="{r:g}"/>')
            elif kind == "text":
                x, y, s, size, anchor = pr[1]
                out.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}" '
                           f'text-anchor="{anchor}">{_esc(s)}</text>')
        return out

    def _label_layout(self, part):
        """返回 [(x, y, anchor, text)]，按“参考号 / 参数值”的顺序。"""
        if part.label == "none" or not (part.ref or part.value):
            return []
        spec = SYMBOLS[part.kind]
        box = spec.get("box")
        if box:
            ax, ay = part._tf((box[0], box[1]))
            bx, by = part._tf((box[2], box[3]))
            bb = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        else:
            bb = part.bbox
        cx = (bb[0] + bb[2]) / 2
        cy = (bb[1] + bb[3]) / 2
        side = part.label
        if side == "auto":
            side = spec.get("label_style", "auto")
        if side == "auto":
            side = "hv" if part.rot in (0, 180) else "sb"
        if side == "topright":
            out = []
            if part.ref:
                out.append((bb[2] + 6, bb[1] + 13, "start", part.ref))
            if part.value:
                out.append((bb[2] + 6, bb[1] + 31, "start", part.value))
            return out
        if side in ("hv", "top"):
            slots = [("top", part.ref), ("bottom", part.value)]
        elif side in ("sb", "right"):
            slots = [("right", part.ref), ("left", part.value)]
        elif side == "left":
            slots = [("left", part.ref), ("right", part.value)]
        elif side == "bottom":
            slots = [("bottom", part.ref), ("top", part.value)]
        else:
            slots = [("top", part.ref), ("bottom", part.value)]
        out = []
        for where, txt in slots:
            if not txt:
                continue
            if where == "top":
                x, y, anchor = cx, bb[1] - 8, "middle"
            elif where == "bottom":
                x, y, anchor = cx, bb[3] + 20, "middle"
            elif where == "right":
                x, y, anchor = bb[2] + 9, cy + 5, "start"
            else:
                x, y, anchor = bb[0] - 9, cy + 5, "end"
            out.append((x, y, anchor, txt))
        return out

    def _render_labels(self, part):
        out = []
        for i, (x, y, anchor, txt) in enumerate(self._label_layout(part)):
            cls = "ref" if i == 0 else "val"
            out.append(f'<text class="{cls}" x="{x:g}" y="{y:g}" '
                       f'text-anchor="{anchor}">{_esc(txt)}</text>')
        return out

    # -- 输出 ----------------------------------------------------------
    def report(self):
        issues = self.validate()
        errs = [i for i in issues if i.level == "error"]
        warns = [i for i in issues if i.level == "warn"]
        lines = [f"电路校验：{len(errs)} 个错误，{len(warns)} 个警告"]
        for i in errs:
            lines.append(str(i))
        shown = warns[:6]
        for i in shown:
            lines.append(str(i))
        if len(warns) > len(shown):
            lines.append(f"... 另有 {len(warns) - len(shown)} 条未连接引脚警告（PIN_OPEN）")
        return "\n".join(lines), len(errs)

    def save(self, path, force=False, check=True):
        text, nerr = (self.report() if check else ("", 0))
        if check:
            print(text)
        if nerr and not force:
            raise CircuitError(f"校验未通过（{nerr} 个错误），未写出文件。"
                               f"修好后再保存，或 save(..., force=True) 强制输出。")
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.render())
        print(f"已生成: {path}")
        return path


def _esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _text_width(s, size):
    """粗略估计文字宽度：全角按 1 个字号，半角按 0.55 个字号。"""
    w = 0.0
    for ch in s:
        w += size * (1.0 if ord(ch) > 0x2E80 else 0.55)
    return w


def _boot():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


_boot()

