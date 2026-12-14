"""Rewrites a supplied logo SVG so Qt can draw it reliably: Qt's SVG renderer skips nested <svg>
elements, and its CSS support is partial. Each nested <svg> viewport becomes a <g> with the same
transform, and each class becomes a plain fill. The artwork (every path and rect) is copied
unchanged. An optional third argument replaces the viewBox, to crop the empty artboard around it.

    python3 flatten_logo.py supplied.svg out.svg ["x y width height"]"""
import re
import sys
import xml.etree.ElementTree as ET

SRC, OUT = sys.argv[1], sys.argv[2]
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
tree = ET.parse(SRC)
root = tree.getroot()

css = "".join(e.text or "" for e in root.iter(f"{{{NS}}}style"))
fills = {m.group(1): m.group(2) for m in re.finditer(r"\.([\w-]+)\s*\{[^}]*?fill:\s*(#[0-9A-Fa-f]{6})", css)}


def num(s):
    return float(s)


view_box = sys.argv[3] if len(sys.argv) > 3 else root.get("viewBox")
out = ET.Element(f"{{{NS}}}svg", {"viewBox": view_box, "version": "1.1"})
vb = [num(v) for v in view_box.split()]
out.set("width", f"{vb[2]:g}")
out.set("height", f"{vb[3]:g}")


def convert(el, parent):
    tag = el.tag.split("}")[1]
    if tag in ("defs", "style"):
        return
    if tag == "svg":
        x, y = num(el.get("x", "0")), num(el.get("y", "0"))
        w, h = num(el.get("width")), num(el.get("height"))
        mx, my, vw, vh = (num(v) for v in el.get("viewBox").split())
        assert el.get("preserveAspectRatio") == "none"
        g = ET.SubElement(parent, f"{{{NS}}}g", {
            "transform": f"translate({x:.6g} {y:.6g}) scale({w / vw:.9g} {h / vh:.9g}) translate({-mx:.9g} {-my:.9g})"})
        for c in el:
            convert(c, g)
        return
    attrs = {k: v for k, v in el.attrib.items() if k not in ("class", "style", "id")}
    for cls in (el.get("class") or "").split():
        if cls in fills:
            attrs["fill"] = fills[cls]
    if tag == "g" and attrs.get("transform", "").startswith("rotate(0 "):
        del attrs["transform"]
    if tag == "g" and attrs.get("transform") == "matrix(1 0 0 1 0 0)":
        del attrs["transform"]
    attrs.pop("opacity", None) if attrs.get("opacity") == "1" else None
    new = ET.SubElement(parent, f"{{{NS}}}{tag}", attrs)
    for c in el:
        convert(c, new)


for child in root:
    convert(child, out)
ET.ElementTree(out).write(OUT, encoding="unicode", xml_declaration=False)
print("fills:", fills)
