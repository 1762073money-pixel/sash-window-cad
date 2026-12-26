"""格条提拉窗参数入口。--calc 只用 Python 标准库。"""

import argparse
import json
import math
import shutil
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory


def title_text(value, label):
    value = value.strip()
    if value and (not value.isprintable() or any(code in value for code in ("%%", "\\", "%<", ">%"))):
        raise ValueError(f"{label}请用单行文字，避免 CAD 控制字符")
    return value


def parameters(a):
    w, h, t = a.width, a.height, a.wall
    try:
        day = date.today() if a.date is None else date.fromisoformat(a.date)
    except ValueError as exc:
        raise ValueError("日期须为有效的公历日期，格式为 YYYY-MM-DD") from exc
    if a.date is not None and day.isoformat() != a.date:
        raise ValueError("日期格式须为 YYYY-MM-DD")
    if not all(math.isfinite(v) and v > 0 for v in (w, h, t)) or (
        a.glass_mm is not None and not (0 < a.glass_mm < math.inf)
    ):
        raise ValueError("窗洞、墙厚和玻璃厚度须为正的有限数值")
    if min(a.cols, a.rows) < 1:
        raise ValueError("每扇行列数必须为正整数")
    if a.glass_mm is not None and a.glass_mm >= 28:
        raise ValueError("玻璃与本款 40 厚线脚不相容，需另画剖面")
    if not math.isfinite(a.inset) or a.inset < 0:
        raise ValueError("退距须为非负的有限数值")
    if a.position == "居中" and a.inset:
        raise ValueError("居中按两侧等距计算，无需另设退距")
    gap, frame, trim, cover = 10, 40, 45, 10
    sash, overlap, track, bead, bar = 40, 40, 3, 20, 20
    bw, bh = w - 2 * gap, h - 2 * gap
    sw, clear = bw - 2 * frame, bh - 2 * frame
    sh = (clear + overlap) / 2
    cw = (sw - 2 * (sash + bead) - (a.cols - 1) * bar) / a.cols
    ch = (sh - 2 * (sash + bead) - (a.rows - 1) * bar) / a.rows
    if min(cw, ch) <= 0 or sw < 230:
        raise ValueError("框料、分格或把手放不下，请复核洞口及分格")
    margin = t - 2 * sash - track
    if margin < 0 or a.inset > margin:
        raise ValueError("两扇及间隙共占 83 mm，现有墙厚或退距无法容纳")
    if a.inset > margin / 2:
        raise ValueError("退距已使窗扇靠近另一侧，请核对墙面方向和退距")
    out = {"居中": margin / 2, "靠房间外": a.inset, "靠房间内": margin - a.inset}[a.position]
    inside = margin - out
    if not all(
        math.isclose(u, v)
        for u, v in [
            (a.cols * cw + (a.cols - 1) * bar + 2 * (sash + bead), sw),
            (a.rows * ch + (a.rows - 1) * bar + 2 * (sash + bead), sh),
            (sw + 2 * (frame + gap), w),
            (2 * sh - overlap + 2 * (frame + gap), h),
            (out + 2 * sash + track + inside, t),
        ]
    ):
        raise ValueError("尺寸链未闭合")
    return {
        "opening": [w, h],
        "wall": t,
        "frame": [bw, bh],
        "outline": [w + 2 * cover, h + 2 * cover],
        "clear": [sw, clear],
        "sash": [sw, sh],
        "grid": [a.cols, a.rows],
        "lights": 2 * a.cols * a.rows,
        "light": [cw, ch],
        "position": a.position,
        "outside": out,
        "inside": inside,
        "trim": trim,
        "jamb": frame,
        "gap": gap,
        "overlap": overlap,
        "track": track,
        "bar": bar,
        "wood": a.wood,
        "glass": a.glass,
        "glass_mm": a.glass_mm,
        "revision": a.revision,
        "customer": title_text(a.customer, "客户名称"),
        "shipping_address": title_text(a.shipping_address, "发货地址"),
        "date": day.isoformat(),
    }


def main():
    p = argparse.ArgumentParser(description="上固定、下提拉的双面格条窗。尺寸单位 mm，行列数为单扇。")
    for key in ("width", "height", "wall"):
        p.add_argument("--" + key, required=True, type=float)
    for key in ("cols", "rows"):
        p.add_argument("--" + key, required=True, type=int)
    p.add_argument("--position", choices=("居中", "靠房间外", "靠房间内"), required=True)
    p.add_argument("--inset", type=float, default=0, help="靠内或靠外时，整组窗扇离所选墙面的距离")
    p.add_argument("--wood", help="木作材质及颜色")
    p.add_argument("--glass", help="玻璃品种，不含厚度")
    p.add_argument("--glass-mm", type=float, help="实际玻璃厚度，出图时必填")
    p.add_argument("--revision", default="R0")
    p.add_argument("--customer", default="", help="客户名称，未填时保留空栏")
    p.add_argument("--shipping-address", "--address", default="", help="发货地址，未填时保留空栏")
    p.add_argument("--date", help="图签日期 YYYY-MM-DD，默认为本机出图当天")
    p.add_argument("--out", type=Path, help="新输出目录，已有文件不会被替换")
    p.add_argument("--calc", action="store_true", help="仅输出尺寸 JSON")
    p.add_argument("--dwg", action="store_true", help="同时使用本机 AutoCAD 核心控制台生成并回读 DWG")
    p.add_argument("--acad", type=Path, help="自定义 accoreconsole.exe 位置")
    a = p.parse_args()
    try:
        spec = parameters(a)
    except ValueError as e:
        p.error(str(e))
    # Keep the local title block and parameter file complete without echoing personal details to logs.
    summary = {k: v for k, v in spec.items() if k not in ("customer", "shipping_address")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if a.calc:
        return
    if not a.out or a.glass_mm is None or not all((v or "").strip() for v in [a.wood, a.glass, a.revision]):
        p.error("绘图需 --out、--wood、--glass、--glass-mm 以及非空版本号")
    if (
        any(not x.isprintable() or "%%" in x or "\\" in x for x in (a.wood, a.glass, a.revision))
        or len(a.revision) > 10
    ):
        p.error("请用单行材料文字及十字以内的版本号，避免 CAD 控制字符")
    if a.out.exists() and (not a.out.is_dir() or any(a.out.iterdir())):
        p.error("输出目录已有内容，请使用新的修订目录")
    try:
        from drawing import generate
        from verify import convert, verify
    except ImportError as err:
        p.error(f"缺少绘图库或版本不兼容，请按 SKILL.md 检查当前 Python 环境。{err}")
    dest = a.out.resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    issue = None
    with TemporaryDirectory(prefix="sash-", dir=dest.parent) as temp:
        wd = Path(temp)
        try:
            expected = generate(spec, wd)
            verify(wd / "window.dxf", expected, spec)
        except (ValueError, OSError) as err:
            p.error(str(err))
        if a.dwg:
            try:
                convert(wd, expected, spec, a.acad)
            except (RuntimeError, OSError, ValueError) as err:
                issue = str(err)
        dest.mkdir(exist_ok=True)
        with (dest / "parameters.json").open("x", encoding="utf8") as fp:
            json.dump(spec, fp, ensure_ascii=False, indent=2)
        for ext in ["dxf", "pdf"] + (["dwg"] if a.dwg and not issue else []):
            with (wd / f"window.{ext}").open("rb") as src, (dest / f"window.{ext}").open("xb") as dst:
                shutil.copyfileobj(src, dst)
        print(f"已核查 {len(expected)} 处尺寸，输出目录 {dest}")
    if issue:
        p.exit(2, "已保留 DXF 和 PDF，DWG 未通过验证。" + issue + "\n")


if __name__ == "__main__":
    main()
