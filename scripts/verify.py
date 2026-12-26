"""回读图纸，核查尺寸、轮廓和分格。可选用本机 AutoCAD 转存 DWG。"""

import math
import os
import re
import subprocess
from pathlib import Path

import ezdxf
from drawing import PROJECT_FIELDS, num


def verify_headers(model, scale, spec):
    for page in (1, 2):
        fields = {key: [] for _, _, _, key in PROJECT_FIELDS}
        for text in model.query("TEXT"):
            point = text.get_placement()[1]
            x = point.x / scale - (page - 1) * 450
            y = point.y / scale
            if not 267 < y < 290:
                continue
            for start, end, _, key in PROJECT_FIELDS:
                if start < x < end:
                    fields[key].append((y, text.dxf.text))
        for _, _, label, key in PROJECT_FIELDS:
            lines = [value for _, value in sorted(fields[key], reverse=True)]
            values = {"".join(lines[1:]), " ".join(lines[1:])}
            if not lines or lines[0] != label or spec[key] not in values:
                raise ValueError(f"W-0{page} 图签的{label}缺失或与输入不符")


def verify(path, expected, spec):
    d = ezdxf.readfile(path)
    if d.units != 4 or not {"W-01", "W-02"}.issubset(d.layouts.names()):
        raise ValueError("图纸单位或布局不符")
    m = d.modelspace()
    dims = list(m.query("DIMENSION"))
    if not expected or len(dims) != len(expected):
        raise ValueError("标注数量改变")
    scale = expected[0][2]
    verify_headers(m, scale, spec)
    for e, (page, value, ratio) in zip(dims, expected):
        vector = e.dxf.defpoint3 - e.dxf.defpoint2
        factor = e.get_dim_style().dxf.dimlfac
        if (e.dxf.dimtype & 7) == 1:
            length = vector.magnitude
        else:
            rad = math.radians(e.dxf.get("angle", 0))
            length = abs(vector.x * math.cos(rad) + vector.y * math.sin(rad))
        texts = [item.plain_text() for item in e.virtual_entities() if item.dxftype() in ("TEXT", "MTEXT")]
        if (
            not math.isclose(factor, ratio / scale, abs_tol=1e-8)
            or abs(length * factor - value) > 1e-4
            or len(texts) != 1
            or abs(float(texts[0]) - value) > 0.00501
        ):
            raise ValueError(f"W-0{page} 标注不符，期望 {value}，测量 {length * factor}，显示 {texts}")
    labels = {e.dxf.text for e in m.query("TEXT")}
    bw, bh = spec["frame"]
    if (
        not {
            "包框尺寸",
            f"宽 {num(bw)}  ×  高 {num(bh)}",
            spec["wood"],
            f"{num(spec['glass_mm'])} mm {spec['glass']}",
        }.issubset(labels)
        or "五金" in labels
    ):
        raise ValueError("材料表或包框尺寸错误")

    def key(*items):
        return tuple(round(n, 4) for n in items)

    boxes = set()
    lights = []
    for e in m.query("LWPOLYLINE"):
        if not e.closed or len(e) != 4:
            continue
        x, y = zip(*e.get_points("xy"))
        rect = key(min(x), min(y), max(x) - min(x), max(y) - min(y))
        boxes.add(rect)
        if e.dxf.layer == "W03-格条及压条" and min(x) < 320 * scale and min(y) > 62 * scale:
            lights.append(rect)
    w, h = spec["opening"]
    ow, oh = spec["outline"]
    sw, sh = spec["sash"]
    cw, ch = spec["light"]
    cols, rows = spec["grid"]
    t = spec["wall"]
    bottom = 168 * scale - oh / 2
    left = 87 * scale - ow / 2
    targets = {
        key(left, bottom, ow, oh),
        key(left + 60, bottom + 60, *spec["clear"]),
        key(left + 60, bottom + 60, sw, sh),
        key(535 * scale - w / 2, 168 * scale - h / 2, w, h),
    }
    for setback, y in [(spec["outside"], bottom + oh - 60 - sh), (spec["outside"] + 43, bottom + 60)]:
        targets.add(key(361.5 * scale - t / 2 + setback, y, 40, 40))
        for sign in [-1, 1]:
            targets.add(key(99 * scale + sign * (sw / 2 - 20) - 20, 37 * scale - t / 2 + setback, 40, 40))
    if targets - boxes:
        raise ValueError(f"轮廓、平面或剖面位置不符 {targets - boxes}")
    required = []
    for centre, row in [(87, 0), (87, 1), (239, 1)]:
        for a in range(cols):
            for b in range(rows):
                required.append(
                    key(
                        centre * scale - ow / 2 + 120 + a * (cw + 20),
                        bottom + 120 + row * (sh - 40) + b * (ch + 20),
                        cw,
                        ch,
                    )
                )
    if sorted(lights) != sorted(required):
        raise ValueError("内外立面分格数量、位置或见光尺寸不符")


def convert(work, expected, spec, acad):
    if acad is None:
        base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Autodesk"
        acad = next(iter(sorted(base.glob("AutoCAD 20*/accoreconsole.exe"), reverse=True)), None)
    if not acad or acad.name.lower() != "accoreconsole.exe" or not acad.is_file():
        raise RuntimeError("未找到 AutoCAD 核心控制台，请用 --acad 指定其路径")
    acad = acad.resolve()

    def run(source, commands, output):
        script = work / "operation.scr"
        lines = ["_.FILEDIA", "0", "_.AUDIT", "_N", *commands, "_.QUIT", "_Y", "", ""]
        script.write_bytes("\r\n".join(lines).encode("ascii"))
        try:
            result = subprocess.run(
                [str(acad), "/i", str(work / source), "/s", str(script), "/l", "zh-CN"],
                cwd=work,
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=150,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as err:
            raise RuntimeError("AutoCAD 超时，请检查本机安装与许可") from err
        log = result.stdout.decode("utf-16-le", errors="replace")
        if result.returncode or not (work / output).is_file():
            raise RuntimeError(f"AutoCAD 未能生成 {output}，返回码 {result.returncode}")
        if not re.search(r"共发现\s*0\s*个错误|Total errors found\s*[:=]?\s*0\b", log, re.IGNORECASE):
            raise RuntimeError(f"无法确认 {source} 的 AutoCAD AUDIT 结果为零错误")

    run(
        "window.dxf",
        [
            "_.-LAYOUT",
            "_Set",
            "W-02",
            "_.ZOOM",
            "_E",
            "_.-LAYOUT",
            "_Set",
            "W-01",
            "_.ZOOM",
            "_E",
            "_.TILEMODE",
            "1",
            "_.ZOOM",
            "_E",
            "_.ZOOM",
            "0.94x",
            "_.SAVEAS",
            "_2018",
            "converted.dwg",
        ],
        "converted.dwg",
    )
    dwg = work / "converted.dwg"
    with dwg.open("rb") as fp:
        if fp.read(6) != b"AC1032":
            raise RuntimeError("DWG 版本异常")
    run("converted.dwg", ["_.DXFOUT", "check.dxf", "16"], "check.dxf")
    try:
        verify(work / "check.dxf", expected, spec)
    except (ezdxf.DXFError, ValueError) as err:
        raise RuntimeError(f"DWG 回读未通过。{err}") from err
    dwg.rename(work / "window.dwg")
