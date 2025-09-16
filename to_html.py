import re
import html

def _linkify_escaped(s: str) -> str:
    return re.sub(r'(https?://[^\s<]+)', r'<a href="\1">\1</a>', s)

def _para_from_text(block: str) -> str:
    escaped = html.escape(block.strip()).replace("\n", "<br/>")
    return f"<p>{_linkify_escaped(escaped)}</p>"

def _list_from_text(block: str) -> str:
    items, lines = [], [ln for ln in block.strip().splitlines() if ln.strip()]
    for line in lines:
        m = re.match(r'^\s*[-*•]\s+(.*)$', line)
        if not m:
            return _para_from_text(block)
        items.append(f"<li>{_linkify_escaped(html.escape(m.group(1)))}</li>")
    return f"<ul>{''.join(items)}</ul>"

def text_to_html(text: str) -> str:
    if not text or not text.strip():
        return ""
    blocks = re.split(r'\n\s*\n+', text.strip())
    html_blocks = []
    for b in blocks:
        lines = [ln for ln in b.splitlines() if ln.strip()]
        if lines and all(re.match(r'^\s*[-*•]\s+', ln) for ln in lines):
            html_blocks.append(_list_from_text(b))
        else:
            html_blocks.append(_para_from_text(b))
    return "\n".join(html_blocks)

def build_email_html(generic_text: str, personalised_text: str, signature_name: str = "DSCubed Team") -> str:
    """Order is (generic, personalised) to match callers."""
    generic_html = text_to_html(generic_text)
    personalised_html = text_to_html(personalised_text)
    return f"""<div style="font-family:Arial,Segoe UI,sans-serif;font-size:14px;line-height:1.6;color:#111;">
  {generic_html}
  <div style="margin:16px 0 0 0;">{personalised_html}</div>
  <p style="margin-top:16px;">Best regards,<br/>{html.escape(signature_name)}</p>
</div>"""
