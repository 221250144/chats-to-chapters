"""Optional print pipeline. Render only trusted templates. No chat file is handed to Chromium."""

from __future__ import annotations

import os
import re
import zipfile
from html import escape
from io import BytesIO

from .edition import STYLES, asset
from .figures import short
from .insights import captions, observations
from .model import InputError


def _page(i, book, stats, chart, item, note):
    title, value, body = item
    start = stats["period"]["start"][:10].replace("-", ".")
    end = stats["period"]["end"][:10].replace("-", ".")
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
    <style>{asset("album.css")}</style></head><body class="{book.mode}">
    <section><header>聊以成书　/　{STYLES[book.mode][0]}<b>{i:02d}　/　09</b></header>
    <div class="art">{asset(book.mode + ".svg")}</div><h1>{escape(title)}</h1>
    <div class="value">{escape(value)}</div><p class="body">{escape(body)}</p>
    <div class="chart">{chart}</div><div class="measure"><b>侧记</b><span>{escape(note)}</span></div>
    <footer>{escape(short(book.notes.title, 20))}<span>{start}　—　{end}</span></footer>
    </section></body></html>"""


def _month_map(stats):
    from .figures import HEAT, INK, MUTED, Figure

    f = Figure(1, "每月的文字", "从一月读到十二月，数字为当月文字条数。")
    peak = max(v["messages"] for v in stats["months"].values())
    for m in range(12):
        f.text(130 + m * 57, 120, f"{m + 1}月", MUTED, 13, "middle")
    y = 132
    for year in stats["years"]:
        f.text(34, y + 23, year)
        for m in range(12):
            count = stats["months"].get(f"{year}-{m + 1:02d}", {}).get("messages", 0)
            level = min(4, int((count / peak) ** 0.5 * 3) + 1) if count else 0
            f.box(104 + m * 57, y, 53, 34, HEAT[level], 3)
            f.text(
                130 + m * 57,
                y + 22,
                count if count else "·",
                "#fff" if level == 4 else INK,
                12,
                "middle",
            )
        y += 39
    return f.finish(y + 14)


def _html_pages(book, stats, charts):
    details = captions(stats, book.notes.aliases)
    for i, (chart, item, note) in enumerate(zip(charts.values(), details, observations(stats)), 1):
        if i == 1 and int(stats["period"]["end"][:4]) - int(stats["period"]["start"][:4]) >= 4:
            chart = _month_map(stats)
        # Do not repeat the figure number in the inner SVG.
        chart = re.sub(r"(<text [^>]*>)\d{2}(</text>)", r"\1\2", chart, count=1).replace(
            '<text x="82" y="40"', '<text x="34" y="40"'
        )
        yield _page(i, book, stats, chart, item, note)


def _rasterize(pages):
    from playwright.sync_api import Error, sync_playwright

    browser_path = os.getenv("CHAPTERS_BROWSER")
    try:
        with sync_playwright() as engine:
            browser = engine.chromium.launch(headless=True, executable_path=browser_path or None)
            try:
                page = browser.new_page(
                    viewport={"width": 900, "height": 1200}, device_scale_factor=2, offline=True
                )
                page.route("**/*", lambda route: route.abort())
                for index, html in enumerate(pages, 1):
                    page.set_content(html, wait_until="load")
                    fits = page.evaluate("""async () => {
                      await document.fonts.ready;
                      const el = s=>document.querySelector(s);
                      const box = s=>el(s).getBoundingClientRect();
                      return document.documentElement.scrollWidth===900 &&
                        box('.body').bottom<box('.chart').top &&
                        box('.chart').bottom<box('.measure').top &&
                        box('footer').right<=900;
                    }""")
                    if not fits:
                        raise InputError(f"图册第 {index} 页超出边界，请缩短别名或标题。")
                    yield page.screenshot(type="png")
            finally:
                browser.close()
    except Error:
        raise InputError(
            "无法渲染图册。请运行 python -m playwright install chromium 或用 CHAPTERS_BROWSER 指定 Chromium。"
        ) from None


def render_album(dest, book, stats, charts):
    """Make nine 1800×2400 plates and a pixel-matched, bookmarked 9-page PDF."""
    try:
        from PIL import Image, ImageStat
        from playwright.sync_api import sync_playwright  # noqa: F401
        from pypdf import PdfReader
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen.canvas import Canvas
    except ImportError:
        raise InputError("图册需要可选依赖。请先执行 python -m pip install '.[album]'。") from None

    pngs = dest / "png"
    pngs.mkdir()
    contact = Image.new("RGB", (1128, 1488), "#ddd6c8")
    pdf = dest / "album.pdf"
    canvas = Canvas(str(pdf), pagesize=(540, 720), pageCompression=1, invariant=1)
    canvas.setAuthor("Chats to Chapters")
    canvas.setTitle(book.notes.title)
    with zipfile.ZipFile(dest / "plates.zip", "w") as archive:
        for i, (raw, key) in enumerate(zip(_rasterize(_html_pages(book, stats, charts)), charts)):
            name = key + ".png"
            with Image.open(BytesIO(raw)) as frame:
                if frame.size != (1800, 2400) or max(ImageStat.Stat(frame).stddev) < 4:
                    raise InputError("图册分辨率或渲染异常。")
                thumb = frame.resize((360, 480), Image.Resampling.LANCZOS)
                contact.paste(thumb, (12 + (i % 3) * 372, 12 + (i // 3) * 492))
            (pngs / name).write_bytes(raw)
            archive.writestr(zipfile.ZipInfo(name), raw)
            canvas.bookmarkPage(key)
            canvas.addOutlineEntry(captions(stats, book.notes.aliases)[i][0], key)
            canvas.drawImage(ImageReader(BytesIO(raw)), 0, 0, width=540, height=720)
            canvas.showPage()
    canvas.save()
    contact.save(dest / "contact.png")
    if len(PdfReader(str(pdf)).pages) != 9 or len(list(pngs.iterdir())) != 9:
        raise InputError("图册校验失败，请重新生成。")
