"""Offline interaction and print smoke tests enabled via CHAPTERS_TEST_ALBUM=1."""

import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from chat_yearbook.commands import showcase


@unittest.skipUnless(
    os.environ.get("CHAPTERS_TEST_ALBUM") == "1", "optional browser and album dependencies"
)
class PrintedBooks(unittest.TestCase):
    def test_mobile_and_desktop(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            base = Path(tmp)
            results = showcase(base)
            browser = pw.chromium.launch(executable_path=os.getenv("CHAPTERS_BROWSER") or None)
            try:
                for key, result in results.items():
                    for width in [320, 390, 1280]:
                        with self.subTest(book=key, width=width):
                            page = browser.new_page(
                                viewport={"width": width, "height": 820}, offline=True
                            )
                            page.set_default_timeout(4500)
                            page.on("pageerror", lambda exc: self.errors.append(str(exc)))
                            page.on(
                                "console",
                                lambda msg: (
                                    self.errors.append(msg.text[:120])
                                    if msg.type == "error"
                                    else None
                                ),
                            )
                            page.on(
                                "request",
                                lambda req: (
                                    self.errors.append("external request")
                                    if req.url.startswith(("http:", "https:"))
                                    else None
                                ),
                            )
                            self.errors = []
                            try:
                                page.goto((base / key / "index.html").as_uri())
                                self.assertEqual(
                                    page.locator(".story:visible").count(), result["pieces"]
                                )
                                self.assertEqual(page.locator("figure svg:visible").count(), 9)
                                self.assertEqual(
                                    page.locator(".thread-row").count(),
                                    len(result["years_with_evidence"]),
                                )
                                self.assertIn("条文字", page.inner_text("#thread-result p"))
                                page.select_option("#motif", index=1)
                                page.select_option("#voice", "P1")
                                page.select_option("#voice", "")
                                page.select_option("#motif", index=0)
                                page.locator(".thread-paths a").first.click()
                                self.assertEqual(page.locator(".story :focus").count(), 1)
                                scene = page.locator(".beat").last
                                day = scene.get_attribute("data-scene").split()[0]
                                sid = scene.evaluate("node=>node.closest('.story').id")
                                page.select_option("#calendar-month", day[:7])
                                page.locator(f'button[data-day="{day}"]').click()
                                page.locator(f'#fig-1 .hint:visible a[href="#{sid}"]').click()
                                self.assertIn(
                                    day, page.locator(".beat:focus").get_attribute("data-scene")
                                )
                                self.assertEqual(
                                    page.evaluate("document.documentElement.scrollWidth"), width
                                )
                                self.assertTrue(
                                    page.evaluate("""() => {
                                    const ids=Array.from(document.querySelectorAll('[id]'),n=>n.id);
                                    return new Set(ids).size===ids.length &&
                                      [...document.links].every(a=>a.hash && document.getElementById(a.hash.slice(1)));
                                }""")
                                )
                                page.select_option("#year", "2024")
                                self.assertTrue(
                                    page.locator("#calendar-month")
                                    .input_value()
                                    .startswith("2024-")
                                )
                                self.assertTrue(
                                    all(
                                        s.startswith("2024.")
                                        for s in page.locator(".thread-row>span").all_inner_texts()
                                    )
                                )
                                self.assertEqual(
                                    page.locator(".numbers:visible dd").first.inner_text(),
                                    {"couple": "18", "friendship": "11", "group": "20"}[key],
                                )
                                self.assertTrue(
                                    page.evaluate(
                                        """[...document.querySelectorAll('.story:not([hidden])')].every(n=>n.dataset.years.split(" ").includes("2024"))"""
                                    )
                                )
                                page.select_option("#year", "all")
                                page.locator(".comparison select").first.select_option("2024")
                                self.assertEqual(
                                    page.locator(".comparison")
                                    .first.locator("strong:visible")
                                    .inner_text(),
                                    {"couple": "18", "friendship": "11", "group": "20"}[key],
                                )
                                if key == "group":
                                    page.click('[data-genre="pair"]')
                                    self.assertEqual(page.locator(".story:visible").count(), 6)
                                    page.select_option("#who", "P1")
                                    page.select_option("#also", "P2")
                                    self.assertEqual(page.locator(".story:visible").count(), 1)
                                    self.assertIn(
                                        "替班", page.locator(".story:visible h3").inner_text()
                                    )
                                    page.click('[data-genre="profile"]')
                                    self.assertTrue(page.locator("#empty").is_visible())
                                    page.click("#clear")
                                    self.assertEqual(page.locator(".story:visible").count(), 14)
                                    page.locator('[data-person="P3"]:visible').click()
                                    self.assertEqual(page.locator("#who").input_value(), "P3")
                                    self.assertTrue(
                                        page.evaluate(
                                            """[...document.querySelectorAll('.story:not([hidden])')].every(n=>n.dataset.people.split(" ").includes("P3"))"""
                                        )
                                    )
                                cell = page.locator("#fig-1 .plot:visible rect:has(title)").first
                                cell.click()
                                self.assertIn(
                                    "条", page.locator("#fig-1 output:visible").inner_text()
                                )
                                self.assertEqual(
                                    page.evaluate("document.documentElement.scrollWidth"), width
                                )
                                self.assertEqual(
                                    page.locator(".plot:visible").evaluate_all(
                                        "xs=>xs.map(x=>x.scrollWidth-x.clientWidth)"
                                    ),
                                    [0] * 9,
                                )
                                page.click("#focus-day")
                                self.assertEqual(
                                    page.input_value("#from-day"), page.input_value("#to-day")
                                )
                                self.assertTrue(page.is_visible("#periods"))
                                self.assertIn(
                                    "1 天里", page.locator(".period-card p").first.inner_text()
                                )
                                page.click("#peak-range")
                                page.locator(".mini:visible span").first.click()
                                self.assertIn(
                                    "月", page.locator(".month-value:visible").first.inner_text()
                                )
                                page.click("#fig-1 .expand:visible")
                                self.assertEqual(page.locator("#viewer[open] svg").count(), 1)
                                page.click("#next")
                                self.assertIn("02", page.inner_text("#counter"))
                                page.keyboard.press("Escape")
                                self.assertFalse(page.is_visible("#viewer"))
                                if key == "group":
                                    page.select_option("#year", "all")
                                    self.assertEqual(page.locator(".duets:visible a").count(), 6)
                                    page.locator(".duets:visible a").last.click()
                                    self.assertTrue(page.is_visible("#story-14"))
                                    self.assertEqual(
                                        page.locator("h3:focus").inner_text(), "从价签想到推荐卡"
                                    )
                                self.assertEqual(self.errors, [])
                            finally:
                                page.close()
            finally:
                browser.close()

    def test_album_pixels_and_bookmarks(self):
        from PIL import Image, ImageStat
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            results = showcase(base, "group", album=True)
            self.assertTrue(results["group"]["album"])
            root = base / "group"
            report = PdfReader(str(root / "album.pdf"))
            self.assertEqual(len(report.pages), 9)
            self.assertEqual(len(report.outline), 9)
            with zipfile.ZipFile(root / "plates.zip") as z:
                self.assertEqual(len(z.namelist()), 9)
                self.assertEqual(
                    sorted(z.namelist()), sorted(f.name for f in (root / "png").glob("*.png"))
                )
                for i, name in enumerate(sorted(z.namelist())):
                    self.assertEqual(report.get_destination_page_number(report.outline[i]), i)
                    path = root / "png" / name
                    self.assertEqual(z.read(name), path.read_bytes())
                    with Image.open(path) as im:
                        self.assertEqual(im.size, (1800, 2400))
                        self.assertGreater(
                            max(ImageStat.Stat(im.crop((40, 860, 1730, 1820))).stddev), 5
                        )
            from playwright.sync_api import sync_playwright

            self.assertEqual(results["group"]["illustrated_pages"], list(range(1, 10)))
            self.assertEqual(report.outline[0].title, "从卖书到换书")
            # The entire gallery has to travel with the HTML, even if all siblings are gone.
            isolated = base / "copied.html"
            isolated.write_bytes((root / "index.html").read_bytes())
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHAPTERS_BROWSER") or None)
                try:
                    page = browser.new_page(viewport={"width": 320, "height": 700}, offline=True)
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on(
                        "request",
                        lambda r: (
                            errors.append(r.url[:20])
                            if r.url.startswith(("https:", "http:"))
                            else None
                        ),
                    )
                    page.set_default_timeout(5000)
                    page.goto(isolated.as_uri())
                    page.click("#gallery")
                    for _ in range(9):
                        page.locator("#frame img").evaluate("n=>n.decode()")
                        self.assertEqual(
                            page.locator("#frame img").evaluate("n=>n.naturalWidth"), 1800
                        )
                        self.assertTrue(
                            page.locator("#viewer").evaluate("n=>n.clientWidth===n.scrollWidth")
                        )
                        page.click("#next")
                    self.assertIn("01", page.inner_text("#counter"))
                    page.click("#zoom")
                    self.assertIn("适应", page.inner_text("#zoom"))
                    page.keyboard.press("ArrowLeft")
                    with page.expect_download() as download:
                        page.click("#save")
                    item = download.value
                    self.assertTrue(item.suggested_filename.startswith("09-"))
                    self.assertEqual(
                        item.path().read_bytes(),
                        (root / "png" / item.suggested_filename).read_bytes(),
                    )
                    page.click("#close")
                    self.assertEqual(errors, [])
                finally:
                    browser.close()
            with Image.open(root / "contact.png") as im:
                self.assertEqual(im.size, (1128, 1488))
