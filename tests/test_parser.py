import tempfile
import unittest
from pathlib import Path

import pymupdf
from document_processor import _parts, chunk_pages, extract_pages, needs_ocr


class ParserTests(unittest.TestCase):
    def test_numeric_subsection(self):
        parts, _ = _parts("|Local|Cost|Stock|\n|---|---|---|\n|Soap|2|5|\n|Imports|||\n|Tea|6|9|")
        self.assertIn("Imports: Tea | Cost: 6 | Stock: 9", parts[0][1])
        self.assertNotIn("Local: Tea", parts[0][1])

    def test_caption_survives_chunk_boundary(self):
        parts, _ = _parts("|Model|FPS|\n|---|---|\n|A|32|\n|B|45|\n\nTable 3. Speed results. Extra notes.")
        chunks = chunk_pages([dict(page=9, text="", parts=parts)], "models.pdf", 55)
        rows = [c["text"] for c in chunks if c["kind"] == "table"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row.startswith("Table 3. Speed results. | Model:") for row in rows))

    def test_grouped_years_and_prior_forecast(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            for x, group in [(195,"Median"), (375,"Range")]:
                page.insert_text((x,70),group)
            for i in range(6):
                page.insert_text((150+60*i,86),str(2024+i%3))
            for y, x, label, values in [(105,40,"Output",["2","3","4","1-3","2-4","3-5"]),
                                        (120,49,"May projection",["1","2","3","0-2","1-3","2-4"])]:
                page.insert_text((x,y),label)
                for j,value in enumerate(values):
                    page.insert_text((155+60*j,y),value)
            md = ("Table 1. Forecasts for June 2024\n\nPercent\n\n"
                  "|Name|2024|2025|2026|\n|---|---|---|---|\n|Output|2|3|4|\n|May projection|1|2|3|")
            parts, count = _parts(md, page)
            rows = [s for kind,s in parts if kind == "table"]
            self.assertEqual(count, 1)
            self.assertEqual(len(rows), 4)
            self.assertIn("Output | Median | 2024: 2 | 2025: 3", rows[0])
            self.assertIn("May projection | Output | Range | 2024: 0-2", rows[-1])
            self.assertNotIn("June 2024", rows[-1])

    def test_broken_layer_detection(self):
        self.assertTrue(needs_ocr("The l u n a r module w i l l fly."))
        self.assertFalse(needs_ocr("A working text layer should be preserved on this page."))

    def test_table_alignment_and_chunk_limits(self):
        parts, count = _parts("Title\n\n|Item|Price|Stock|\n|---|---|---|\n||10|2|\n|Milk|12|4|")
        self.assertEqual(count, 1)
        self.assertIn("Price: 10 | Stock: 2", parts[1][1])
        rows = chunk_pages([dict(page=4, parts=parts, text="")], "example.pdf", 40)
        self.assertTrue(any("Item: Milk | Price: 12 | Stock: 4" in c["text"] for c in rows))
        self.assertTrue(all(c["page"] == 4 for c in rows))
        long = chunk_pages([dict(page=1, text="x"*2010)],"long.pdf")
        self.assertEqual(sum(len(c["text"]) for c in long),2010)
        self.assertLessEqual(max(len(c["text"]) for c in long),800)

    def test_real_scan_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"fixture.pdf"
            with pymupdf.open() as doc, pymupdf.open() as original:
                doc.new_page()
                page = original.new_page()
                page.insert_text((48,110), "Inventory count is 8274 units", fontsize=26)
                doc.new_page().insert_image(page.rect,stream=page.get_pixmap(dpi=180).tobytes())
                table = doc.new_page()
                for x in (40,190,340,490):
                    table.draw_line((x,80),(x,240))
                for y in (80,120,160,200,240):
                    table.draw_line((40,y),(490,y))
                for i,row in enumerate([("Product","Price","Stock"),("Milk","12","4"),
                                         ("Tea","15","7"),("Coffee","23","8")]):
                    for j,value in enumerate(row):
                        table.insert_text((55+150*j,105+40*i),value,fontsize=14)
                doc.save(path)
            pages = extract_pages(path)
            self.assertEqual([p["page"] for p in pages],[2,3])
            self.assertTrue(pages[0]["ocr"])
            self.assertIn("8274", pages[0]["text"])
            self.assertGreater(pages[1]["tables"],0)
            self.assertIn("Price: 12", pages[1]["text"])


if __name__ == "__main__":
    unittest.main()
