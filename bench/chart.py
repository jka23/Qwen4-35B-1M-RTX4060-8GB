"""Regenerate the bilingual, dependency-free SVG directly from the CSV."""
from html import escape

from verify import ROOT, WRITING, rates, read


def chart():
    data = read("runs.csv")
    blue, teal, fg, muted, line = "#77baff", "#59dfba", "#f0f5fb", "#aabfd3", "#263d53"
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="574" viewBox="0 0 1100 574" role="img" aria-labelledby="title desc">',
             '<title id="title">Qwen4-35B-A3B · RTX 4060 Laptop | Decode throughput / 解码速度</title>',
             '<desc id="desc">A6 cold decode 52.3 tok/s at 258K. M3 cold 41.4, warm writing 51.61 tok/s at 1M. Cold M3 time to first token 890.72 seconds.</desc>',
             '<rect width="1100" height="574" rx="18" fill="#0e1c2c"/>',
             '<g font-family="Segoe UI,Arial,Microsoft YaHei,sans-serif" style="font-variant-numeric:tabular-nums">']

    def label(x, y, content, size=17, color=fg, weight=400, anchor="start"):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(content)}</text>')

    def rect(x, y, w, h, color, radius=0):
        parts.append(f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{radius}" fill="{color}"/>')

    label(34, 46, "Qwen4-35B-A3B    /    RTX 4060 Laptop    ·    8 GiB", 27, fg, 700)
    label(1064, 44, "KVMem  v0.20.poly2", 19, muted, 500, "end")
    rect(34, 68, 14, 14, blue, 3)
    label(60, 81, "Cold decode  首轮解码", 17, blue, 600)
    rect(292, 68, 14, 14, teal, 3)
    label(318, 81, "Cached writing  复用前缀后写作", 17, teal, 600)
    label(1064, 81, "tok/s", 18, muted, 500, "end")
    rect(34, 100, 1032, 1, line)
    label(34, 132, "Input / 输入", 16, muted)
    label(1058, 132, "Cold TTFT / 首字", 16, muted, 500, "end")
    for tick in range(0, 61, 10):
        x = 276 + 9.4*tick
        rect(x, 147, 1, 333, line)
        label(x, 132, str(tick), 16, muted, 500, "middle")
    for y, run, caption in [(168, "A2", "258K   USB + PLE"), (206, "A3", "258K   NVMe weights"),
                            (244, "A6", "258K   All NVMe"), (298, "M1", "1M       2 GiB · auto"),
                            (370, "M2", "1M       1 GiB · 32"), (442, "M3", "1M       1 GiB · 32 · max")]:
        group = [r for r in data if r["run"] == run]
        cold = group[0]
        label(34, y+5, run, 17, blue, 700)
        label(82, y+5, caption, 16, fg, 500)
        label(1058, y+5, f'{float(cold["ttft_s"]):.2f} s', 17, fg, 500, "end")
        bars = [(float(cold["decode_tps"]), blue)]
        if run.startswith("M"):
            writing = [r for r in group if r["phase"] in WRITING]
            bars.append((rates(writing)[1], teal))
        for i, (value, color) in enumerate(bars):
            width = 9.4*value
            rect(276, y-11+24*i, width, 16, color, 4)
            label(286+width, y+3+24*i, f"{value:.2f}" if i else f"{value:.1f}", 16, color, 700)
    rect(34, 496, 1032, 1, line)
    label(34, 526, "Cold = zero reused tokens. Cached writing pools 2 / 4 / 2 responses for M1 / M2 / M3. Decode excludes prefill.", 16, muted)
    label(34, 553, "首轮前缀复用为零。M1、M2、M3 分别合并 2、4、2 次长回答。解码速度不含预填时间。", 16, muted)
    return "\n".join(parts + ["</g>", "</svg>", ""])


if __name__ == "__main__":
    path = ROOT / "assets" / "throughput.svg"
    path.parent.mkdir(exist_ok=True)
    path.write_text(chart(), encoding="utf-8", newline="\n")
