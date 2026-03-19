"""
Report format conversion helpers.

ISDoc:
- 功能: Markdown/HTML/PDF 报告转换
"""
from __future__ import annotations

import sys
from pathlib import Path

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Research Report</title>
<style>
  body {{
    background: #1e1e2e;
    color: #cdd6f4;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    line-height: 1.6;
    max-width: 860px;
    margin: 2rem auto;
    padding: 0 1.5rem;
  }}
  h1, h2, h3, h4, h5, h6 {{ color: #89b4fa; }}
  a {{ color: #89dceb; }}
  code {{
    background: #313244;
    padding: 0.15em 0.3em;
    border-radius: 4px;
    font-family: "Fira Code", "Cascadia Code", Consolas, monospace;
    font-size: 0.9em;
  }}
  pre {{
    background: #313244;
    padding: 1em;
    border-radius: 6px;
    overflow-x: auto;
  }}
  pre code {{ background: none; padding: 0; }}
  blockquote {{
    border-left: 3px solid #585b70;
    margin-left: 0;
    padding-left: 1em;
    color: #a6adc8;
  }}
  table {{
    border-collapse: collapse;
    width: 100%;
    margin: 1em 0;
  }}
  th, td {{
    border: 1px solid #585b70;
    padding: 0.5em 0.75em;
    text-align: left;
  }}
  th {{ background: #313244; }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def md_to_html(report_text: str) -> str:
    """
    ISDoc:
    - 功能: markdown 转完整 HTML 文档
    """
    import markdown as _markdown

    body = _markdown.markdown(
        report_text,
        extensions=["fenced_code", "tables", "codehilite"],
    )
    return _HTML_TEMPLATE.format(body=body)


def research_plan_md_to_html(plan_text: str) -> str:
    """
    ISDoc:
    - 功能: research_plan.md 的专用 HTML 渲染器
    """
    try:
        import markdown as _markdown

        body = _markdown.markdown(
            plan_text,
            extensions=["fenced_code", "tables", "codehilite"],
        )
    except Exception:
        import html as _html

        body = f"<pre>{_html.escape(plan_text)}</pre>"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Research Plan</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
      max-width: 980px;
      margin: 2rem auto;
      padding: 0 1rem;
      line-height: 1.7;
      color: #1f2937;
      background: #f9fafb;
    }}
    article {{
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 12px;
      padding: 2rem;
    }}
    h1, h2, h3, h4 {{
      color: #111827;
    }}
    code {{
      background: #f3f4f6;
      padding: 0.1rem 0.35rem;
      border-radius: 4px;
    }}
    pre {{
      background: #0f172a;
      color: #e2e8f0;
      padding: 1rem;
      border-radius: 8px;
      overflow-x: auto;
    }}
    blockquote {{
      border-left: 4px solid #93c5fd;
      margin-left: 0;
      padding-left: 1rem;
      color: #475569;
    }}
  </style>
</head>
<body>
  <article>
    {body}
  </article>
</body>
</html>
"""


def convert_report(report_text: str, fmt: str, output_path: str) -> None:
    """
    ISDoc:
    - 功能: 按格式写出报告文件
    """
    if fmt == "md":
        Path(output_path).write_text(report_text)
    elif fmt == "html":
        Path(output_path).write_text(md_to_html(report_text))
    elif fmt == "pdf":
        try:
            from weasyprint import HTML as _WeasyHTML  # type: ignore[import-untyped]
        except ImportError:
            print("PDF export requires weasyprint: pip install weasyprint", file=sys.stderr)
            sys.exit(1)
        html_str = md_to_html(report_text)

        def _block_fetcher(url, timeout=10, ssl_context=None):
            raise ValueError(f"URL fetching blocked for security: {url}")

        _WeasyHTML(string=html_str).write_pdf(output_path, url_fetcher=_block_fetcher)
    else:
        Path(output_path).write_text(report_text)
