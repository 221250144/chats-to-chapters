"""Rebuild or compare the three reviewed fictional reading copies and optional previews."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

from chat_yearbook.commands import SAMPLES, showcase
from scripts.build_skill import ROOT, check_samples


def preview(root):
    from PIL import Image
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHAPTERS_BROWSER") or None)
        try:
            page = browser.new_page(
                viewport={"width": 390, "height": 772}, device_scale_factor=2, offline=True
            )
            sheet = Image.new("RGB", (3 * 780 + 4 * 30, 1544 + 60), "#ded6c8")
            for i, key in enumerate(SAMPLES):
                page.goto((root / key / "index.html").as_uri())
                page.evaluate("document.fonts.ready")
                shot = root / f"{key}.png"
                page.screenshot(path=shot)
                with Image.open(shot) as img:
                    sheet.paste(img, (30 + i * 810, 30))
            sheet.thumbnail((1620, 1120), Image.Resampling.LANCZOS)
            sheet.save(root / "editions.png", optimize=True)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="只更新经审核的虚构样书")
    parser.add_argument(
        "--preview", action="store_true", help="同时用图册扩展生成 README 的 PNG 预览"
    )
    args = parser.parse_args()
    if args.preview and not args.update:
        parser.error("请配合 --update 使用 --preview。")
    check_samples()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        results = showcase(root)
        files = {f"examples/books/{key}.html": root / key / "index.html" for key in SAMPLES}
        if args.preview:
            preview(root)
            showcase(root / "print", "group", album=True)
            files.update(
                {
                    "docs/preview/editions.png": root / "editions.png",
                    "docs/preview/album.png": root / "print" / "group" / "contact.png",
                }
            )
        for name, source in files.items():
            path = ROOT / name
            if path.resolve() != path:
                raise SystemExit("拒绝写入符号链接。")
            data = source.read_bytes()
            if args.update:
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(data)
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"示例需要更新 {name}")
        for key, review in results.items():
            print(f"{key}: {review['messages']} messages · {review['pieces']} chapters · OK")


if __name__ == "__main__":
    main()
