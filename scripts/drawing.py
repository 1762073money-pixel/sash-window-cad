"""两张 A3 图。主视图按实物尺寸建模，局部放大节点独立设置标注比例。"""

import math
import os
from decimal import ROUND_HALF_UP, Decimal
from math import cos, sin, sqrt
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment as TA
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

PROJECT_FIELDS = (
    (111, 165, "客户名称", "customer"),
    (165, 290, "发货地址", "shipping_address"),
    (290, 326, "日期", "date"),
)


def title_rows(value, label, width, font, size):
    """Fit a title-block cell without dropping any characters or splitting a door number."""
    length = fm.stringWidth(value, font, 1)
    if length * size <= width:
        return [value], size
    if length * 2.8 > 2 * width:
        raise ValueError(f"{label}超过两行容量，请加宽图签后再出图")
    options = []
    numerals = "0123456789一二三四五六七八九十百千万零〇两"
    for i in range(1, len(value)):
        left, right = value[:i], value[i:]
        if right[0].isspace() or right[0] in "，、。；）】,.)":
            continue
        a, b = left[-1], right[0]
        if a.isascii() and b.isascii() and a.isalnum() and b.isalnum():
            continue
        if (a in numerals and b in numerals + "号室栋幢楼层座单") or (a == "单" and b == "元"):
            continue
        boundary = a.isspace() or a in "，、,省市区县镇乡村路街道巷弄号座栋幢园期厅苑组层门里"
        left = left.rstrip()
        used = max(fm.stringWidth(part, font, 1) for part in (left, right))
        if used * 2.8 <= width:
            options.append((used + (0 if boundary else 4), used, left, right))
    if options:
        _, used, left, right = min(options)
        return [left, right], min(size, 3.6, width / used)
    if length * 2.8 <= width:
        return [value], width / length
    raise ValueError(f"{label}无法完整排入两行，请调整图签宽度或换行位置")


def num(x):
    return (
        format(Decimal(str(round(x, 7))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")
        .rstrip("0")
        .rstrip(".")
    )


def generate(spec, work):
    # Drawing coordinates use paper mm. P maps main views to full-size model coordinates.
    w, h = spec["opening"]
    t = spec["wall"]
    ow, oh = spec["outline"]
    B, H = spec["sash"]
    nx, ny = spec["grid"]
    gw, gh = spec["light"]
    g = spec["glass_mm"]
    half = (40 - g) / 2
    inside, outside = spec["inside"], spec["outside"]
    planes = (outside, outside + 43)
    position = "窗扇" + spec["position"]
    glass = f"{num(g)} mm {spec['glass']}"
    wood = spec["wood"]
    rev = spec["revision"]
    scales = (10, 12, 15, 20, 25, 30, 40, 50)
    S = next((r for r in scales if ow / r <= 122.1 and oh / r <= 162.1 and (t + 24) / r <= 18), None)
    if S is None or min(gw, gh) / S < 14 or B / S < 44 or H / S < 36:
        raise ValueError("当前 A3 自动排版空间不足，请调整比例、拆图或手工排版。")
    J = max(2, math.ceil((t + 24) / 40) / 2)
    if J > 4:
        raise ValueError("墙厚超出侧框节点版面，请另行调整节点比例。")
    main_scale = f"1:{S}"
    owp, ohp = ow / S, oh / S
    sw, sh = B / S, H / S
    cw, ch = gw / S, gh / S
    top, bot = 168 + ohp / 2, 168 - ohp / 2
    xloc = [(120 + j * (gw + 20)) / S for j in range(nx)]
    yloc = [(60 + j * (gh + 20)) / S for j in range(ny)]
    fontdir = Path(os.environ.get("SASH_FONT_DIR", Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"))
    for name, file in [
        ("CN", "msyh.ttc"),
        ("CB", "msyhbd.ttc"),
        ("NUM", "arial.ttf"),
        ("NB", "arialbd.ttf"),
    ]:
        fm.registerFont(TTFont(name, str(fontdir / file), subfontIndex=0))
    pdf = Canvas(str(work / "window.pdf"), pagesize=(420 * mm, 297 * mm), pageCompression=1)
    pdf.setTitle(f"格条提拉窗 {rev} · {position}")
    pdf.setAuthor("木作深化设计")
    d = ezdxf.new("R2018", units=4)
    d.header["$MEASUREMENT"] = 1
    d.header["$LUNITS"] = 2
    d.header["$LUPREC"] = 2
    d.header["$INSUNITS"] = 4
    d.header["$PDMODE"] = 0
    d.header["$LWDISPLAY"] = 0
    d.header["$DIMASSOC"] = 2
    d.header["$MIRRTEXT"] = 0
    m = d.modelspace()
    for nm, file, fam, bold in [
        ("CN", "msyh.ttc", "Microsoft YaHei", False),
        ("CB", "msyhbd.ttc", "Microsoft YaHei", True),
        ("NUM", "arial.ttf", "Arial", False),
        ("NB", "arialbd.ttf", "Arial", True),
    ]:
        sty = d.styles.new(nm, dxfattribs={"font": file})
        sty.set_extended_font_data(fam, bold=bold)
    layers = {
        "f": ("W01-套线及外框", 7, "182329", 0.35),
        "s": ("W02-窗扇", 7, "202A31", 0.30),
        "b": ("W03-格条及压条", 7, "2A3940", 0.20),
        "p": ("W04-细部线脚", 252, "576871", 0.13),
        "g": ("W05-玻璃", 134, "176579", 0.22),
        "r": ("W06-水波纹示意", 153, "88A7AE", 0.13),
        "k": ("W07-五金", 7, "202A31", 0.30),
        "w": ("A01-墙体", 7, "192933", 0.35),
        "h": ("A02-剖面填充", 252, "869196", 0.13),
        "a": ("A03-开启与投影", 134, "136773", 0.22),
        "i": ("A04-引线", 7, "405965", 0.18),
        "d": ("A05-尺寸", 7, "263D48", 0.15),
        "t": ("A06-说明", 7, "1A303B", 0.20),
        "n": ("A07-索引及标题", 134, "156370", 0.30),
        "l": ("T01-图框", 7, "1A303B", 0.35),
        "u": ("T02-分隔线", 252, "7B8B90", 0.15),
        "c": ("T03-客户资料", 7, "1A303B", 0.20),
        "v": ("VPORT-不打印", 8, "899DA3", 0.13),
    }
    for k, (n, aci, col, lw) in layers.items():
        d.layers.new(
            n,
            dxfattribs={
                "color": aci,
                "lineweight": round(lw * 100) if lw != 0.22 else 20,
                "plot": 0 if k == "v" else 1,
            },
        )
    for key in ["a", "n", "g"]:
        d.layers.get(layers[key][0]).rgb = (28, 120, 138)
    d.layers.get(layers["r"][0]).rgb = (126, 159, 172)

    def dim_name(scale):
        return "W-" + num(scale).replace(".", "_")

    for scale in sorted({S, 1, 2, float(J)}):
        nm, fac = dim_name(scale), scale / S
        d.dimstyles.new(
            nm,
            dxfattribs={
                "dimtxt": 2.2 * S,
                "dimlfac": fac,
                "dimgap": 0.65 * S,
                "dimtad": 1,
                "dimexe": 1.2 * S,
                "dimexo": 0.7 * S,
                "dimdle": S,
                "dimtix": 1,
                "dimtih": 0,
                "dimtoh": 0,
                "dimzin": 8,
                "dimdec": 2,
                "dimtmove": 2,
                "dimtxsty": "NUM",
                "dimdsep": 46,
                "dimblk": "",
                "dimtsz": 0.7 * S,
                "dimasz": S,
                "dimlwd": 15,
                "dimlwe": 13,
                "dimscale": 1,
            },
        )
    d.header["$DIMSTYLE"] = dim_name(S)
    d.header["$TEXTSTYLE"] = "CN"
    d.header["$TEXTSIZE"] = 2.4 * S
    d.header["$CLAYER"] = layers["s"][0]
    d.layouts.rename("Layout1", "W-01")
    d.layouts.new("W-02")

    def data(key):
        return {"layer": layers[key][0]}

    off, pg = 0, 0

    def start(page):
        nonlocal off, pg
        pg = page
        off = 450 * S * (page - 1)
        paper = d.layouts.get(f"W-0{page}")
        paper.page_setup(
            size=(420, 297),
            margins=(0, 0, 0, 0),
            scale=(1, 1),
            name="ISO_full_bleed_A3",
            device="DWG To PDF.pc3",
        )
        paper.dxf_layout.dxf.plot_type = 5
        paper.dxf_layout.dxf.plot_layout_flags = paper.dxf_layout.dxf.plot_layout_flags | 128
        for paper_vp in paper.query("VIEWPORT"):
            if paper_vp.dxf.id == 1:
                paper_vp.dxf.layer = "0"
        vp = paper.add_viewport(
            center=(210, 148.5),
            size=(418, 295),
            view_center_point=(off + 210 * S, 148.5 * S),
            view_height=295 * S,
            dxfattribs=data("v"),
        )
        vp.dxf.flags = vp.dxf.flags | 16384
        pdf.scale(mm, mm)
        pdf.setLineJoin(1)
        pdf.setLineCap(1)

    def P(x, y):
        return (off + round(x * S, 8), round(y * S, 8))

    def style(k, lw=None):
        col = HexColor("#" + layers[k][2])
        pdf.setStrokeColor(col)
        pdf.setFillColor(col)
        pdf.setLineWidth(lw or layers[k][3])

    def path(pts, k="s", closed=False, cad=True, lw=None):
        if cad:
            if len(pts) == 2:
                m.add_line(P(*pts[0]), P(*pts[1]), dxfattribs=data(k))
            else:
                m.add_lwpolyline([P(*q) for q in pts], close=closed, dxfattribs=data(k))
        style(k, lw)
        v = pdf.beginPath()
        v.moveTo(*pts[0])
        for q in pts[1:]:
            v.lineTo(*q)
        if closed:
            v.close()
        pdf.drawPath(v, stroke=1, fill=0)

    def line(x1, y1, x2, y2, k="s", **opt):
        path([(x1, y1), (x2, y2)], k, **opt)

    def box(x, y, w, h, k="s", **opt):
        path([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], k, True, **opt)

    def circ(x, y, r, k="n"):
        m.add_circle(P(x, y), r * S, dxfattribs=data(k))
        style(k)
        pdf.circle(x, y, r)

    def txt(x, y, t, size=3.25, k="t", a="L", bold=False, rot=0, font=None, cad=True):
        if not font:
            font = ("NB" if bold else "NUM") if t.isascii() else ("CB" if bold else "CN")
        if cad:
            e = m.add_text(t, height=size * 0.72 * S, rotation=rot, dxfattribs={**data(k), "style": font})
            e.set_placement(
                P(x, y), align={"L": TA.MIDDLE_LEFT, "C": TA.MIDDLE_CENTER, "R": TA.MIDDLE_RIGHT}[a]
            )
        pdf.saveState()
        pdf.translate(x, y)
        pdf.rotate(rot)
        style(k)
        pdf.setFont(font, size)
        wid = fm.stringWidth(t, font, size)
        pdf.drawString(
            {"L": 0, "C": -wid * 0.5, "R": -wid}[a], -size * (0.345 if font in ("NUM", "NB") else 0.375), t
        )
        pdf.restoreState()

    def dashed(x, y, X, Y, k="a", seg=2, space=1):
        dx = X - x
        dy = Y - y
        L = math.hypot(dx, dy)
        n = max(1, round((L + space) / (seg + space)))
        l = L / (n * (seg + space) - space)
        for j in range(n):
            u = j * (seg + space) * l / L
            v = u + seg * l / L
            line(x + u * dx, y + u * dy, x + v * dx, y + v * dy, k)

    def arrow(x, y, X, Y, k="a", size=3):
        line(x, y, X, Y, k)
        ang = math.atan2(Y - y, X - x)
        for a in (ang + 0.44, ang - 0.44):
            line(X, Y, X - size * cos(a), Y - size * sin(a), k)

    def lead(pts, t, side="L", sz=3.05, key="i"):
        x, y = pts[-1]
        path(pts, key)
        a, b = pts[0]
        circ(a, b, 0.55, key)
        txt(x + (1.2 if side == "L" else -1.2), y, t, sz, "t", side)

    def sec_tag(x, y, t, r=3.3):
        circ(x, y, r)
        txt(x, y, t, 3.15, "n", "C", True)

    def subtitle(x, y, num, title, sc=None):
        sec_tag(x, y, num, 3.55)
        txt(x + 6, y, title, 3.9, "t", "L", True)
        if sc:
            txt(x + 8 + fm.stringWidth(title, "CB", 3.9), y - 0.15, sc, 3.2, "n", "L", True)

    def hatch(x, y, w, h, step=2.4, k="h"):
        b = step
        while b < w + h - 0.3:
            line(x + max(0, b - h), y + max(0, h - b), x + min(w, b), y + min(h, h - b + w), k)
            b += step

    def atwall(x, y, w, h):
        hatch(x, y, w, h)
        box(x, y, w, h, "w")

    dims = []

    def dimension(u1, u2, at, z, vertical=False, scale=S, sz=3.0, flip=False, other=None):
        if other is None:
            other = at
        value = round((u2 - u1) * scale, 7)
        if value <= 0:
            raise ValueError("尺寸必须为正")
        dims.append((pg, value, scale))

        def pt(u, v):
            return (v, u) if vertical else (u, v)

        attrs = {"dimtxt": sz * 0.72 * S, "dimtad": 4 if flip else 1, "dimgap": 0.6 * S, "dimexo": 0.7 * S}
        obj = m.add_linear_dim(
            base=P(*pt(u1, z)),
            p1=P(*pt(u1, at)),
            p2=P(*pt(u2, other)),
            angle=90 if vertical else 0,
            dimstyle=dim_name(scale),
            dxfattribs=data("d"),
            override=attrs,
        )
        obj.render()

        def seg(a, b, c, e, width=0.14):
            path([pt(a, b), pt(c, e)], "d", cad=False, lw=width)

        for u, t in [(u1, at), (u2, other)]:
            q = 1 if z > t else -1
            seg(u, t + q * 0.7, u, z + q * 1.15, 0.13)
            seg(u - 0.72, z - 0.72, u + 0.72, z + 0.72, 0.28)
        seg(u1 - 1, z, u2 + 1, z)
        txt(
            *pt((u1 + u2) * 0.5, z + (1 if flip else -1) * (1 if vertical else -1) * (sz * 0.36 + 0.62)),
            num(value),
            sz,
            "d",
            "C",
            rot=90 if vertical else 0,
            font="NUM",
            cad=False,
        )

    def dh(a, b, y, z, sc=S, **o):
        dimension(a, b, y, z, False, sc, **o)

    def dv(a, b, x, z, sc=S, **o):
        dimension(a, b, x, z, True, sc, **o)

    def header(p, title):
        start(p)
        box(7, 7, 406, 283, "l")
        line(7, 267, 413, 267, "l")
        txt(13, 282.4, "格条提拉窗", 6.6, "t", "L", True)
        line(53, 279.2, 53, 286, "u")
        txt(59, 282.2, title, 4.65, "n", "L", True)
        txt(13, 273.6, f"{rev}   /   {position}", 3.55, "n", "L", True)
        txt(80, 273.6, "A3", 3.4, "i", "R", True)
        txt(105, 273.6, "施工确认图", 3.35, "i", "R")
        for xx in [111, 165, 290, 326, 369, 388]:
            line(xx, 267, xx, 290, "u")
        for x, end, label, key in PROJECT_FIELDS:
            txt(x + 4, 284.9, label, 3.05, "i")
            value = spec[key]
            if not value:
                line(x + 4, 272, end - 4, 272, "u", lw=0.13)
                continue
            address = key == "shipping_address"
            font = ("NUM" if address else "NB") if value.isascii() else ("CN" if address else "CB")
            rows, size = title_rows(value, label, end - x - 8, font, 3.7 if address else 4.1)
            for y, row in zip([275.0] if len(rows) == 1 else [277.9, 272.1], rows):
                txt(x + 4, y, row, size, "t" if key == "date" else "c", font=font)
        for a, b, c in [
            (330, "洞口宽 × 高", f"{num(w)} × {num(h)}"),
            (373, "单位", "mm"),
            (392, "图号", f"W-0{p}"),
        ]:
            txt(a, 284.9, b, 3.05, "i")
            size = min(4.2, 35 / fm.stringWidth(c, "CB", 1)) if a == 330 else 4.2
            txt(a, 275, c, size, "t" if a != 392 else "n", "L", True)

    # Plate 1, paper mm, geometry in model mm
    def handle(cx, cy, sc=S):
        h = 9 / sc
        q = 66 / sc
        for sign in [-1, 1]:
            line(cx - q, cy + sign * h, cx + q, cy + sign * h, "k")
            b = 90 if sign == -1 else -90
            m.add_arc(P(cx + sign * q, cy), S * h, b, b + 180, dxfattribs=data("k"))
            style("k")
            x = cx + sign * q
            pdf.arc(x - h, cy - h, x + h, cy + h, b, 180)

    def ripples(x, y):
        for i, (dx, h) in enumerate([(0, 9.5), (1.65, 13), (3.3, 7.8)]):
            pts = []
            for j in range(37):
                t = h * (j / 36 - 0.5)
                pts.append((x + dx + 0.36 * sin(t * 1.1 + i * 0.65) + 0.19 * sin(t * 0.55 + 0.7), y + t))
            path(pts, "r")

    def facade(cx, closed):
        x = cx - owp / 2
        right = x + owp
        for n, k in [(0, "f"), (45 / S, "s"), (60 / S, "s")]:
            box(x + n, bot + n, owp - 2 * n, ohp - 2 * n, k)
        for u in (x + 45 / S, right - 45 / S):
            line(u, bot, u, bot + 45 / S, "p")
            line(u, top - 45 / S, u, top, "p")
        q = 40 / S
        for row in [0, 1] if closed else [1]:
            base = bot + 60 / S + row * (sh - q)
            if not row or not closed:
                box(x + 60 / S, base, sw, sh, "s")
            for inset, k in [(40, "s"), (46, "p")]:
                z = inset / S
                box(x + 60 / S + z, base + z, sw - 2 * z, sh - 2 * z, k)
            for col in xloc:
                for yy in yloc:
                    a, b = x + col, base + yy
                    box(a - 6 / S, b - 6 / S, cw + 12 / S, ch + 12 / S, "p")
                    box(a, b, cw, ch, "b")
                    if "水波" in glass and min(cw, ch) > 17:
                        ripples(a + min(cw * 0.52, 12), b + ch * 0.55)
                    elif "透明" in glass:
                        for n in (0, 2):
                            line(
                                a + cw * 0.48 + n,
                                b + ch * 0.42,
                                a + cw * 0.48 + n + 4,
                                b + ch * 0.42 + 4,
                                "r",
                            )
            # Square-ended bars. The mitres terminate at the inner sash edge.
            for u, sign in [(x + 100 / S, -1), (right - 100 / S, 1)]:
                line(u, base + sh - q, u + sign * q, base + sh, "b")
                if not (row and closed):
                    line(u, base + q, u + sign * q, base, "b")
        low, high = bot + 60 / S, top - 60 / S
        if closed:
            handle(cx, low + 20 / S)
            lead([(cx + 50 / S, low + 20 / S), (cx + 17, bot - 6), (cx + 21, bot - 6)], "内凹把手", sz=3.1)
            dh(x + 60 / S, right - 60 / S, high, top + 6)
            dh(x, right, top, top + 12)
            dv(bot, top, x, x - 13)
            dv(low, high, x + 60 / S, x - 6)
            dv(low, low + sh, right - 60 / S, right + 6)
            subtitle(55, 71, "01", "房间内立面 · 闭合", main_scale)
        else:
            dh(x + 60 / S, right - 60 / S, high, top + 12)
            for a in xloc:
                dh(x + a, x + a + cw, high - 60 / S, top + 6)
            dv(bot, top, right, right + 13)
            dv(low, high, right - 60 / S, right + 6)
            dv(high - sh, high, x + 60 / S, x - 6)
            for y in yloc:
                dv(high - sh + y, high - sh + y + ch, x + xloc[0], x + xloc[0] + 5)
            arrow(cx, low + sh * 0.28, cx, low + sh * 0.63, size=3)
            txt(cx, low + sh * 0.16, "下扇向上提拉", 3.45, "n", "C", True)
            if nx > 1:
                bx = x + xloc[-1] - 10 / S
                lead(
                    [
                        (bx, high - sh + yloc[0] + ch * 0.4),
                        (bx + 4, high - sh - 7),
                        (bx + 9, high - sh - 7),
                    ],
                    "竖格条宽 20",
                    sz=3.0,
                )
            subtitle(202, 71, "02", "房间外立面 · 开启示意", main_scale)

    def molding(x, y, sc, turn=False):
        def Q(a, b):
            return (x + b / sc, y + a / sc) if turn else (x + a / sc, y + b / sc)

        for sign in (1, -1):
            pr = [(-10, half), (-10, 6), (-4, 6), (-4, 0), (4, 0), (4, 6), (10, 6), (10, half)]
            path([Q(a, b if sign == 1 else 40 - b) for a, b in pr], "b", True)

    def vert_section():
        x = 361.5 - t / (2 * S)
        for sign, z in [(1, bot), (-1, top)]:
            atwall(x, z + 10 * sign / S if sign < 0 else z + 10 / S - 12, t / S, 12)
            box(x, z + 20 * sign / S, t / S, sign * 40 / S, "f")
            for a, u in [(x, -1), (x + t / S, 1)]:
                box(a, z, 12 * u / S, 45 * sign / S, "b")
                box(a, z + 39 * sign / S, -u * 10 / S, sign * 6 / S, "p")
        base0, base1 = top - 60 / S - sh, bot + 60 / S
        for q, v in zip(planes, [base0, base1]):
            u = x + q / S
            box(u, v, 40 / S, 40 / S, "s")
            box(u, v + sh - 40 / S, 40 / S, 40 / S, "s")
            box(u + half / S, v + 40 / S, g / S, sh - 80 / S, "g")
            for dy in [e - 10 / S for e in yloc] + [sh - 50 / S]:
                molding(u, v + dy, S, turn=True)
            for X in (u, u + 40 / S):
                line(X, v + 40 / S, X, v + sh - 40 / S, "p")
        for X in [x - 12 / S, x + (t + 12) / S]:
            dashed(X, bot + 45 / S, X, top - 45 / S, "p", 2, 0.9)
        dv(bot + 10 / S, top - 10 / S, x, 332)
        dv(bot + 60 / S, top - 60 / S, x, 340)
        dv(bot, top, x + (t + 12) / S, 407)
        for v, q in zip([base0, base1], planes):
            dv(v + 40 / S, v + sh - 40 / S, x + (q + 40) / S, 399.5)
        dh(x, x + t / S, bot + 10 / S - 12, bot - 17)
        for i, (q, base) in enumerate(zip(planes, [base0, base1])):
            y = base + sh * (0.63 if i == 0 else 0.33)
            lead([(x + (q + 20) / S, y), (375, y + 9), (378, y + 9)], ["上固定扇", "下活动扇"][i], sz=3.3)
        lead([(x + (planes[1] + 20) / S, 168), (375, 178), (378, 178)], "搭接 40", sz=3.05)
        txt(348, bot - 7, "房间外", 3.05, "i", "C")
        txt(376, bot - 7, "房间内", 3.05, "i", "C")
        arrow(372, base1 + 0.62 * sh, 372, base1 + 0.84 * sh, size=2)
        subtitle(382, 71, "03", "竖剖面", main_scale)

    def trim_h(x, y, sgn=1, sc=S):
        def Bx(a, b, wid, ht, k):
            box(x + sgn * a / sc, y + b / sc, sgn * wid / sc, ht / sc, k)

        Bx(-60, 12, 40, t, "f")
        for level in (0, t + 12):
            Bx(-45, level, 45, 12, "b")
        for level in (12, t + 2):
            Bx(-45, level, 6, 10, "p")

    def plan():
        x = 99 - owp / 2
        depth = (24 + t) / S
        y = 37 - depth / 2
        right = x + owp
        for j, sign in [(x, -1), (right, 1)]:
            atwall(j - 10 / S if sign > 0 else j + 10 / S - 13, y + 12 / S, 13, t / S)
            trim_h(j, y, sign)
        for q in planes:
            v = y + (12 + q) / S
            for xx in (x + 60 / S, right - 100 / S):
                box(xx, v, 40 / S, 40 / S, "s")
            box(x + 100 / S, v + half / S, sw - 80 / S, g / S, "g")
            for xx in [x + col - 10 / S for col in xloc] + [right - 110 / S]:
                molding(xx, v, S)
            for z in [v, v + 40 / S]:
                line(x + 100 / S, z, right - 100 / S, z, "p")
        for z in (y, y + depth):
            dashed(x + 45 / S, z, right - 45 / S, z, "p")
        dh(x + 10 / S, right - 10 / S, y + 12 / S, 24)
        dh(x, right, y, 18.8)
        dh(x + 60 / S, right - 60 / S, y + (12 + t) / S, 55.6)
        for a in xloc:
            dh(x + a, x + a + cw, y + (12 + planes[1] + 40) / S, 49.55)
        dv(y + 12 / S, y + (12 + t) / S, x + 10 / S - 13, x - 18)
        txt(right + 2, 50.5, "房间内", 3.0, "i")
        txt(right + 2, 24, "房间外", 3.0, "i")
        subtitle(67, 12.5, "04", "平面图 · " + position, main_scale)

    def schedule():
        line(191, 7, 191, 62, "l")
        for yy in (21, 34, 48):
            line(191, yy, 413, yy, "u")
        for xx in (219, 301, 328):
            line(xx, 7, xx, 62, "u")

        def pair(v):
            return f"宽 {num(v[0])}  ×  高 {num(v[1])}"

        items = [
            ("木作", wood, "玻璃", glass),
            ("窗洞", pair([w, h]) + f"  ×  墙厚 {num(t)}", "外轮廓", pair(spec["outline"])),
            (
                "窗扇",
                f"单扇 {num(B)} × {num(H)}，闭合搭接 40",
                "格条",
                f"每扇 {nx} 列 × {ny} 行，共 {2 * nx * ny} 格",
            ),
            ("包框尺寸", pair(spec["frame"]), "单格见光", f"约 {num(gw)} × {num(gh)}，格条宽 20"),
        ]
        for i, (k, left, r, right) in enumerate(items):
            y = [55, 41, 27.5, 14][i]
            txt(205, y, k, 3.45, "n", "C", True)
            txt(314.5, y, r, 3.45, "n", "C", True)
            for xx, content in ((223, left), (332, right)):
                size = min(3.55, 73 / fm.stringWidth(content, "CB" if not i else "CN", 1))
                if size < 2.55:
                    raise ValueError("表格文字过长，请缩短材料说明或分行排版")
                txt(xx, y, content, size, "t", "L", not i)

    def page1():
        header(1, "立面与剖面")
        line(7, 62, 413, 62, "l")
        for xx in [162, 320]:
            line(xx, 62, xx, 267, "u")
        facade(87, True)
        facade(239, False)
        vert_section()
        plan()
        schedule()
        pdf.showPage()

    def opening():
        Wp, Hp = w / S, h / S
        x, y = 85 - Wp / 2, 168 - Hp / 2
        dz = t / (sqrt(2) * S)
        box(x, y, Wp, Hp, "w")
        path([(x, y), (x + dz, y + dz), (x + dz, y + Hp)], "s")
        line(x + dz, y + dz, x + Wp, y + dz, "s")
        dh(x, x + Wp, y + Hp, y + Hp + 9)
        dv(y, y + Hp, x, x - 9)
        a = (x, y)
        b = (x + dz, y + dz)
        dist = dz * sqrt(2) + 5
        dd = m.add_aligned_dim(
            p1=P(*a), p2=P(*b), distance=-dist * S, dimstyle=dim_name(S), dxfattribs=data("d")
        )
        dd.render()
        dims.append((2, t, S))
        e = dist / sqrt(2)
        for xx, yy in [a, b]:
            line(xx + 0.5, yy - 0.5, xx + e + 0.9, yy - e - 0.9, "d", cad=False)
            line(xx + e, yy - e - 0.88, xx + e, yy - e + 0.88, "d", cad=False, lw=0.27)
        line(x + e - 0.7, y - e - 0.7, x + e + dz + 0.7, y - e + dz + 0.7, "d", cad=False)
        txt(x + e + dz / 2 - 1.23, y - e + dz / 2 + 1.23, num(t), 3, "d", "C", rot=45, cad=False)
        cx = 85 + dz / 2
        room = Wp - dz - 5
        for yy, content, sz, k in [
            (184, "窗洞尺寸", 4.15, "n"),
            (168.5, f"{num(w)} × {num(h)}", 6.4, "t"),
            (158, f"墙厚 {num(t)}", 3.9, "i"),
            (144, f"框内净宽 {num(B)}，净高 {num(spec['clear'][1])}", 3.6, "t"),
            (136, "四边框宽 40，安装缝各 10", 3.35, "i"),
        ]:
            fs = min(sz, room / fm.stringWidth(content, "CB", 1))
            if fs < 2.35 or yy < y + dz + 2:
                raise ValueError("洞口示意文字需另行排版")
            txt(cx, yy, content, fs, k, "C", yy >= 168)
        line(cx - min(26, room / 2), 177, cx + min(26, room / 2), 177, "u")
        subtitle(62, 71, "05", "原始窗洞图", main_scale)
        line(7, 62, 162, 62, "l")
        txt(14, 54, "下单前复核", 4.1, "n", "L", True)
        for j, st in enumerate(
            [
                "现场复尺，核对洞口净宽、净高、墙厚及两侧套线收口。",
                "确认玻璃样品、纹面方向（如有）和钢化要求。",
                "根据活动扇重量复核提拉五金、导轨、限位和防坠装置。",
                "按压条与玻璃槽复核下料尺寸，单格见光尺寸仅供分格。",
            ]
        ):
            z = 44 - j * 9.9
            txt(14, z, "0" + str(j + 1), 3.15, "n", bold=True)
            txt(22, z, st, 3.4)

    def jamb():
        x = 254
        y = 186.5 - (t + 24) / (2 * J)
        lo = y + 12 / J
        hi = lo + t / J
        end = hi + 12 / J
        atwall(x - 10 / J, lo, 18 + 10 / J, t / J)
        trim_h(x, y, 1, J)
        for index, q in enumerate(planes):
            v = lo + q / J
            box(x - 100 / J, v, 40 / J, 40 / J, "s")
            box(188, v + half / J, x - 100 / J - 188, g / J, "g")
            molding(x - 110 / J, v, J)
            for z in (v, v + 40 / J):
                line(188, z, x - 100 / J, z, "p")
            txt(x - 80 / J, v + 20 / J, ["固定扇", "活动扇"][index], min(3.2, 11 / J), "i", "C")
        for z in (y, end):
            dashed(188, z, x - 45 / J, z, "p", 2.8, 1.3)
        dv(lo, hi, 272, 280, J)
        dv(y, end, x, 287, J)
        for a, b in [(-120, -100), (-100, -60), (-60, -20), (-20, -10)]:
            if (b - a) / J > 3.8:
                dh(
                    x + a / J,
                    x + b / J,
                    lo if a >= -60 else lo + outside / J,
                    y - 7,
                    J,
                    sz=2.8 if a == -20 else 3,
                )
        dh(x - 45 / J, x, end, end + 7, J)
        for a, b in [
            (0, outside),
            (outside, outside + 40),
            (outside + 43, outside + 83),
            (outside + 83, t),
        ]:
            if (b - a) / J > 7:
                dv(lo + a / J, lo + b / J, 188, 181, J)
        for a, z in [(lo, outside), (hi, inside)]:
            if z > 0:
                dashed(188, a, x - 60 / J, a, "p", 2.8, 1.3)
        if J <= 3:
            for a in (y, hi):
                dv(a, a + 12 / J, x, 260, J, sz=2.8)
        txt(x - 44 / J, 186.5, "安装缝 10", 2.95, "i", "C", False, 90)
        lead_x = x - 15 / J
        line(x - 34 / J, 186.5, lead_x, 186.5, "i")
        circ(lead_x, 186.5, 0.55, "i")
        txt(198, end + 7, "房间内", 3.3, "i", "C")
        txt(185, y - 7, "房间外", 3.25, "i", "C")
        txt(227, 258, f"{position}，距外墙面 {num(outside)}，距内墙面 {num(inside)}", 3.6, "n", "C", True)
        txt(227, 250.5, "套线宽 45、厚 12，侧框宽 40，每侧安装缝 10", 3.3, "t", "C")
        txt(227, 243, f"套线盖墙 10，框面露宽 15，内外总深 {num(t + 24)}", 3.3, "i", "C")
        subtitle(187, 121, "06", "右侧框横剖 · " + position, f"1:{J:g}")

    def overlap():
        x = 331
        y = 179
        for xx, sign in [(x, 1), (x + 21.5, -1)]:
            box(xx, y, 20, 20, "s")
            v = y + 20 if sign == 1 else y
            box(xx + half / 2, v, g / 2, 35 * sign, "g")
            molding(xx, v + 5 * sign, 2, turn=True)
            for a in [xx, xx + 20]:
                line(a, v, a, v + 35 * sign, "p")
        dv(y, y + 20, x, 319, 2)
        dh(x, x + 20, y + 20, y + 63, 2)
        dh(x + 21.5, x + 41.5, y, y - 44, 2)
        dv(y + 20, y + 30, x, 324, 2)
        dv(y - 10, y, x + 41.5, 380.5, 2)
        # centrelines, notes
        lead([(x + 10, 223), (326, 230), (319, 230)], "上固定扇", side="R", sz=3.4)
        lead([(x + 31.5, 153), (378, 146), (384, 146)], "下活动扇", sz=3.4)
        lead([(x + 20.75, 198), (370, 221), (376, 221)], "扇间隙 3", sz=3.2)
        lead([(x + 30, 189), (383, 201), (388, 201)], "搭接 40", sz=3.25)
        lead([(x + 31.5, 166), (341, 155), (331, 155)], f"玻璃厚 {num(g)}", side="R")
        arrow(388, 156, 388, 179, size=3.3)
        txt(394, 167.5, "提拉方向", 3.15, "n", "C", False, 90)
        txt(312, 212, "房间外", 3.2, "i", "C")
        txt(395, 212, "房间内", 3.2, "i", "C")
        txt(353, 255, f"两扇等高 {num(H)}，闭合搭接 40，框内净高 {num(spec['clear'][1])}", 3.4, "t", "C")
        subtitle(322, 121, "07", "上下扇搭接竖剖", "1:2")

    def bar():
        x = 222
        y = 36
        box(x - 33, y + half, 66, g, "g")
        molding(x, y, 1)
        dh(x - 10, x + 10, y + 34, y + 48, 1)
        dh(x - 4, x + 4, y, y - 6, 1)
        for a, b in [(0, half), (half, half + g), (half + g, 40)]:
            dv(y + a, y + b, x + 10 if a != half else x + 33, 264, 1, sz=2.9)
        dv(y, y + 40, x + 4, 272, 1)
        lead([(x - 8, y + 28), (198, 76), (193, 76)], "格条", side="R")
        lead([(x - 23, y + 20), (190, 43), (185, 43)], "玻璃", side="R")
        txt(226, 104, f"玻璃厚 {num(g)}，每扇一整片，双面格条对位", 3.45, "t", "C")
        txt(226, 96, f"格条宽 20，每扇横向 {nx} 等分、竖向 {ny} 等分", 3.3, "i", "C")
        subtitle(195, 16, "08", "格条与玻璃横剖", "1:1")

    def pull():
        cx = 350
        cy = 61
        # 40 rail with centred recess
        line(cx - 44, cy - 10, cx + 44, cy - 10, "s")
        line(cx - 44, cy + 10, cx + 44, cy + 10, "s")
        for a in (cx - 44, cx + 44):
            path(
                [
                    (a, cy - 10),
                    (a, cy - 2),
                    (a - 1.3, cy - 1),
                    (a + 1.3, cy + 1),
                    (a, cy + 2),
                    (a, cy + 10),
                ],
                "p",
            )
        handle(cx, cy, 2)
        dashed(cx, cy - 15, cx, cy + 15, "p", 3, 1)
        dh(cx - 37.5, cx + 37.5, cy, cy + 21, 2)
        dv(cy - 4.5, cy + 4.5, cx + 33, cx + 50.5, 2)
        dv(cy - 10, cy + 10, cx + 44, cx + 56, 2)
        lead([(cx - 35.5, cy - 3.75), (cx - 42, cy - 20), (cx - 45, cy - 20)], "R9", side="R", sz=3.2)
        txt(354, 104, "下扇底框居中设内凹把手，房间内配插销", 3.45, "t", "C")
        txt(354, 96, "把手按样窗轮廓示意，开槽按五金实物复核", 3.3, "i", "C")
        txt(350, 35.5, "下横框高 40", 3.3, "i", "C")
        subtitle(323, 16, "09", "内凹把手正立面", "1:2")

    def page2():
        header(2, "洞口与构造节点")
        for xx in (162, 292):
            line(xx, 7, xx, 267, "u" if xx == 292 else "l")
        line(162, 112, 413, 112, "u")
        opening()
        jamb()
        overlap()
        bar()
        pull()
        pdf.showPage()

    page1()
    page2()
    pdf.save()
    d.set_modelspace_vport(height=339 * S, center=(435 * S, 148.5 * S))
    d.header["$EXTMIN"] = (7 * S, 7 * S, 0)
    d.header["$EXTMAX"] = (863 * S, 290 * S, 0)
    d.header["$LIMMAX"] = (870 * S, 297 * S)
    d.header["$TILEMODE"] = 1
    audit = d.audit()
    if audit.errors or audit.fixes or len(dims) != len(m.query("DIMENSION")):
        raise ValueError("图元或标注检查未通过")
    d.saveas(work / "window.dxf")
    return dims
