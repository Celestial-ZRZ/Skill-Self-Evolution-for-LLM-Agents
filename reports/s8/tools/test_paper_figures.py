"""Offline checks for the figures and the exploratory paired room intervals."""
import csv
import unittest

import matplotlib
from PIL import Image

matplotlib.use("Agg")
from matplotlib import pyplot as plt

if __package__:
    from . import paper_figures as paper
    from .collect import COURSE, REPORT, load_metrics
else:
    import paper_figures as paper
    from collect import COURSE, REPORT, load_metrics


class PaperFigures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paper.configure()

    def test_room_intervals(self):
        # Values below are in percentage points. C2 - C1 must also match the original analysis.
        reference = [(20, 5.660377, 32.786885), (18.333333, 5.172414, 31.034483),
                     (18.333333, 3.636364, 31.884058), (-1.666667, -12.903226, 8.955224),
                     (-1.666667, -14.285714, 10.937500), (0, -10.344828, 10.344828)]
        groups = load_metrics()["groups"][COURSE]
        with (REPORT / "data/paired-room-intervals.csv").open(encoding="utf-8", newline="") as f:
            output = list(csv.DictReader(f))
        self.assertEqual(len(output), len(reference))
        self.assertEqual(len(paper.room_intervals()), len(reference))
        for (a, b, obs, lo, hi), row, expected in zip(paper.room_intervals(), output, reference):
            self.assertEqual((row["group"], row["reference"]), (b, a))
            self.assertEqual(round(100*(groups[b]["wins"] - groups[a]["wins"])/60, 6), expected[0])
            self.assertEqual(tuple(round(v, 6) for v in (obs, lo, hi)), expected)
            self.assertEqual(tuple(float(row[k]) for k in ("difference_pp", "lower_95_pp", "upper_95_pp")),
                             expected)

    def test_print_boundaries(self):
        for name, height, draw, _, _ in paper.FIGURES:
            with self.subTest(name=name):
                fig = plt.figure(figsize=(paper.WIDTH, height/25.4))
                try:
                    draw(fig)
                    fig.canvas.draw()
                    bbox = fig.get_tightbbox(fig.canvas.get_renderer())
                    self.assertGreaterEqual(min(bbox.x0, bbox.y0, paper.WIDTH - bbox.x1,
                                                height/25.4 - bbox.y1), 0)
                finally:
                    plt.close(fig)

    def test_png_and_vector_exports(self):
        names = {name for name, *_ in paper.FIGURES}
        self.assertEqual(len(names), 10)
        for name, height, *_ in paper.FIGURES:
            with self.subTest(name=name):
                with Image.open(paper.OUT/f"{name}.png") as img:
                    self.assertEqual(img.size, (int(paper.WIDTH*600), int(height/25.4*600)))
                    for dpi in img.info["dpi"]:
                        self.assertAlmostEqual(dpi, 600, delta=.1)
                    img.verify()
        for name in names | {"figures"}:
            with self.subTest(name=name):
                data = (paper.OUT/f"{name}.pdf").read_bytes()
                self.assertTrue(data.startswith(b"%PDF-"))
                self.assertIn(b"/FontFile2", data)
                self.assertNotIn(b"/Subtype /Image", data)
                self.assertEqual(data.count(b"/Type /Page "), 5 if name == "figures" else 1)


if __name__ == "__main__":
    unittest.main()
