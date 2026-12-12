"""Draw learned byte-stream tables as SVG (and Mermaid for Markdown).

State names are derived from each table, not supplied: a state is named by
the bytes the learned machine delivers when read until EAGAIN.
"""
import argparse
from pathlib import Path

from host.conform import load

W, H = 600, 460
COLORS = {"write": "#64748b", "read": "#2563eb", "flush": "#dc2626"}


def names(table):
    count = max(s for s, _ in table) + 1
    out = {}
    for start in range(count):
        state, got = start, ""
        for _ in range(count + 1):
            cell = table[state, "R"]
            if cell is None or cell[1].split(",")[2] == "-":
                break
            state, got = cell[0], got + cell[1].split(",")[2]
        out[start] = got or "empty"
    return out


def layout(label):
    layer = {"empty": 0}.get(label, len(label))
    col = {0: ["empty"], 1: ["A", "B"], 2: ["AA", "AB", "BA", "BB"]}.get(layer, [label])
    i = col.index(label) if label in col else 0
    x = 80 + layer * 200
    y = 60 + (H - 60) / 2 if len(col) == 1 else 110 + i * (H - 170) / (len(col) - 1)
    return x, y


def edge(x1, y1, x2, y2, color, bend, label="", dash=False):
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    dx, dy = x2 - x1, y2 - y1
    length = max((dx * dx + dy * dy) ** 0.5, 1)
    cx, cy = mx - dy / length * bend, my + dx / length * bend
    # Trim both ends to the node radius.
    def trim(px, py, qx, qy, r=26):
        vx, vy = qx - px, qy - py
        d = max((vx * vx + vy * vy) ** 0.5, 1)
        return px + vx / d * r, py + vy / d * r
    sx, sy = trim(x1, y1, cx, cy)
    ex, ey = trim(x2, y2, cx, cy)
    d = ' stroke-dasharray="6 4"' if dash else ""
    s = (f'<path d="M{sx:.0f},{sy:.0f} Q{cx:.0f},{cy:.0f} {ex:.0f},{ey:.0f}" fill="none" '
         f'stroke="{color}" stroke-width="2"{d} marker-end="url(#{color[1:]})"/>')
    if label:
        s += (f'<text x="{(sx + 2 * cx + ex) / 4:.0f}" y="{(sy + 2 * cy + ey) / 4 - 6:.0f}" '
              f'fill="{color}" font-size="13" text-anchor="middle">{label}</text>')
    return s


def svg(table, title, note):
    label = names(table)
    pos = {s: layout(n) for s, n in label.items()}
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H + 70}" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">',
             f'<rect width="100%" height="100%" fill="#ffffff"/>', "<defs>"]
    for c in COLORS.values():
        parts.append(f'<marker id="{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                     f'markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>')
    parts.append("</defs>")
    parts.append(f'<text x="{W / 2}" y="28" font-size="20" font-weight="600" '
                 f'text-anchor="middle" fill="#0f172a">{title}</text>')
    for (src, op), cell in sorted(table.items()):
        if cell is None or op == "O":
            continue
        dst, reply = cell
        (x1, y1), (x2, y2) = pos[src], pos[dst]
        y1, y2 = y1 + 20, y2 + 20
        if op in "AB":
            parts.append(edge(x1, y1, x2, y2, COLORS["write"], 10))
        elif op == "R" and dst != src:
            parts.append(edge(x1, y1, x2, y2, COLORS["read"], 18))
        elif op == "F":
            if dst == src and "ENOTTY" not in reply:
                continue  # flushing an empty queue: nothing to draw
            if dst == src:
                parts.append(f'<text x="{x1 + 30}" y="{y1 - 52}" font-size="12" text-anchor="start" '
                             f'fill="{COLORS["flush"]}">ENOTTY</text>')
                parts.append(f'<path d="M{x1 - 12},{y1 - 24} C{x1 - 30},{y1 - 70} {x1 + 30},{y1 - 70} '
                             f'{x1 + 12},{y1 - 24}" fill="none" stroke="{COLORS["flush"]}" stroke-width="2" '
                             f'marker-end="url(#{COLORS["flush"][1:]})"/>')
            elif src != dst:
                parts.append(edge(x1, y1, x2, y2, COLORS["flush"], -40, dash=True))
    for s, (x, y) in pos.items():
        y += 20
        parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="26" fill="#f8fafc" stroke="#0f172a" stroke-width="2"/>')
        parts.append(f'<text x="{x:.0f}" y="{y + 5:.0f}" font-size="{13 if label[s] == "empty" else 17}" '
                     f'text-anchor="middle" fill="#0f172a">{label[s]}</text>')
    legend = [("write A/B", "write"), ("read", "read"), ("tcflush", "flush")]
    for i, (text, key) in enumerate(legend):
        x = 30 + i * 130
        parts.append(f'<line x1="{x}" y1="{H + 30}" x2="{x + 30}" y2="{H + 30}" stroke="{COLORS[key]}" stroke-width="3"/>')
        parts.append(f'<text x="{x + 38}" y="{H + 35}" font-size="14" fill="#334155">{text}</text>')
    parts.append(f'<text x="{W / 2}" y="{H + 62}" font-size="14" text-anchor="middle" fill="#334155">{note}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def mermaid(table):
    label = names(table)
    lines = ["stateDiagram-v2"]
    for (src, op), cell in sorted(table.items()):
        if cell is not None and op != "O":
            lines.append(f"    {label[src]} --> {label[cell[0]]}: {op} {cell[1]}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table", type=Path)
    parser.add_argument("--title", default="Learned machine")
    parser.add_argument("--note", default="")
    parser.add_argument("--mermaid", action="store_true")
    args = parser.parse_args()
    table = load(args.table)
    print(mermaid(table) if args.mermaid else svg(table, args.title, args.note))


if __name__ == "__main__":
    main()
