import json
from pathlib import Path
d = Path(__file__).parent
html = (d / "template.html").read_text(encoding="utf-8").replace("/*DATA*/null", (d / "data.json").read_text(encoding="utf-8").replace("</", "<\/"))
(d / "index.html").write_text(html, encoding="utf-8")
print("built", len(html) // 1024, "KB")
