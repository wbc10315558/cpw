import json
from pathlib import Path
from pypdf import PdfReader

p = Path(__file__).resolve().parents[1] / "CPW-D4-设计说明.pdf"
r = PdfReader(str(p))
print("file", p.name, p.stat().st_size, "pages", len(r.pages))
print("metadata", dict(r.metadata or {}))
texts = []
for i, pg in enumerate(r.pages):
    t = pg.extract_text() or ""
    texts.append(t)
    print(i + 1, round(float(pg.mediabox.width), 1), round(float(pg.mediabox.height), 1),
          "chars", len(t), "head", t[:38].replace("\n", " / "))
txt = "\n".join(texts)
print("total_chars", len(txt))
checks = ["20 张 MySQL", "3 张 HBase", "57,972,208", "4,298,321", "36,122,792", "36,151,694",
          "p99", "idle_score", "183", "285", "126", "15.57", "0.4303", "3,216,159",
          "ads_grid_15min", "3,360,000", "Hive 3.1.3"]
print("text_checks", json.dumps({c: (c in txt) for c in checks}, ensure_ascii=False))
# Fonts
fonts = set()
for pg in r.pages:
    res = pg.get("/Resources")
    if not res:
        continue
    f = res.get("/Font")
    if not f:
        continue
    for _, ref in f.items():
        obj = ref.get_object()
        if hasattr(obj, "get"):
            fonts.add(str(obj.get("/BaseFont", "?")))
print("fonts", sorted(fonts))
# Confirm every page has a page-number footer (text extraction may order it separately).
for i, t in enumerate(texts):
    print("footer", i + 1, f"{i + 1:02d}" in t and ("/ 12" in t or "/12" in t))
