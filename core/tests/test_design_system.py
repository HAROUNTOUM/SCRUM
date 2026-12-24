import re
from pathlib import Path

from django.test import SimpleTestCase


def contrast_ratio(foreground, background):
    def luminance(color):
        channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
        channels = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
        return sum(channel * weight for channel, weight in zip(channels, (0.2126, 0.7152, 0.0722)))

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class DesignSystemTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        css_path = Path(__file__).resolve().parents[2] / "static" / "css" / "app.css"
        cls.css = css_path.read_text()

    def test_form_text_and_boundaries_meet_wcag_contrast_in_both_themes(self):
        self.assertRegex(
            self.css,
            r"input::placeholder,\s*textarea::placeholder\s*\{\s*color:\s*var\(--ink-soft\);\s*\}",
        )

        self.assertIsNotNone(
            re.search(
                r"input\[type=text\].*?\{\s*width:\s*100%;.*?border:\s*1px solid var\(--control-border\);",
                self.css,
                re.S,
            )
        )
        for selector in (r":root", r'\[data-theme="dark"\]'):
            with self.subTest(theme=selector):
                block = re.search(rf"{selector}\s*\{{([^{{}}]*)\}}", self.css).group(1)
                ink = re.search(r"--ink-soft:\s*(#[0-9a-fA-F]{6})", block).group(1)
                surface = re.search(r"--surface:\s*(#[0-9a-fA-F]{6})", block).group(1)
                control_border = re.search(r"--control-border:\s*(#[0-9a-fA-F]{6})", block).group(1)
                self.assertGreaterEqual(contrast_ratio(ink, surface), 4.5)
                self.assertGreaterEqual(contrast_ratio(control_border, surface), 3)
