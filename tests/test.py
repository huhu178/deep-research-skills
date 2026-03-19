# ISDoc: 尝试按 GBK 读取 report_backup_gbk.md，并以 UTF-8 写回 report.md
from pathlib import Path

src = Path("report_backup_gbk.md")
dst = Path("report.md")

data = src.read_bytes()

for enc in ["gbk", "gb18030", "utf-16", "utf-16le", "utf-16be"]:
    try:
        text = data.decode(enc)
        print("解码成功, 使用编码:", enc)
        dst.write_text(text, encoding="utf-8")
        break
    except UnicodeDecodeError:
        continue