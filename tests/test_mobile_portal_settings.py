import os
import re

from odoo.tests import TransactionCase, tagged

SCSS = os.path.join(os.path.dirname(__file__), "..", "static", "src", "scss", "mobile_portal.scss")


def _contrast(a, b):
    def lum(hex_colour):
        channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    la, lb = sorted([lum(a), lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalSettings(TransactionCase):
    """res.config.settings exposes every website field of the portal, per website, with no global value."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")
        self.other = self.env["website"].create({
            "name": "Site secondaire",
            "company_id": self.website.company_id.id,
        })

    def test_every_portal_field_is_exposed_as_related_to_the_website(self):
        fields = self.env["res.config.settings"]._fields
        for name in ("hik_mp_enabled", "hik_mp_devices", "hik_mp_appearance",
                     "hik_mp_title", "hik_mp_intro", "hik_mp_show_fitness"):
            self.assertIn(name, fields, name)
            self.assertEqual(fields[name].related, "website_id.%s" % name, name)
            self.assertFalse(fields[name].store, name)

    def test_texts_stay_translatable_in_settings(self):
        fields = self.env["res.config.settings"]._fields
        self.assertTrue(fields["hik_mp_title"].translate)
        self.assertTrue(fields["hik_mp_intro"].translate)

    def test_settings_write_on_the_selected_website_only(self):
        settings = self.env["res.config.settings"].create({
            "website_id": self.other.id,
            "hik_mp_enabled": True,
            "hik_mp_appearance": "dark",
            "hik_mp_title": "Titre secondaire",
        })
        self.assertTrue(self.other.hik_mp_enabled)
        self.assertEqual(self.other.hik_mp_appearance, "dark")
        self.assertEqual(self.other.hik_mp_title, "Titre secondaire")
        self.assertFalse(self.website.hik_mp_title)
        self.assertEqual(self.website.hik_mp_appearance, "auto")
        self.assertEqual(settings.hik_mp_appearance, "dark")

    def test_settings_read_the_selected_website(self):
        self.website.hik_mp_appearance = "light"
        self.other.hik_mp_appearance = "dark"
        settings = self.env["res.config.settings"].new({"website_id": self.other.id})
        self.assertEqual(settings.hik_mp_appearance, "dark")
        settings = self.env["res.config.settings"].new({"website_id": self.website.id})
        self.assertEqual(settings.hik_mp_appearance, "light")

    def test_homepage_of_the_other_website_is_not_shared(self):
        # Odoo 19 defines homepage_url as a plain Char without default (website/models/website.py):
        # a new website starts with False, not with "/". The initial value of the default website is
        # therefore read first, and must stay exactly the same, whatever is set on the other website.
        initial = self.website.homepage_url
        for value in (False, "/", "/shop"):
            with self.subTest(homepage_url=value):
                self.other.homepage_url = value
                self.assertEqual(self.website.homepage_url, initial)
        self.assertEqual(self.other.homepage_url, "/shop")


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalFallbackContrast(TransactionCase):
    """Without JavaScript, the fixed fallbacks of the stylesheet already meet WCAG 2.2 AA (4.5:1)."""

    def _scss(self):
        with open(SCSS, encoding="utf-8") as handle:
            return handle.read()

    def test_fallback_button_states_keep_4_5_to_1_with_white_text(self):
        css = self._scss()
        self.assertRegex(css, r"--hik-mp-accent: #0b5ed7;")
        self.assertRegex(css, r"--hik-mp-accent-hover: #0a4fb5;")
        self.assertRegex(css, r"--hik-mp-accent-active: #093f8f;")
        for colour in ("#0b5ed7", "#0a4fb5", "#093f8f"):
            self.assertGreaterEqual(_contrast("#ffffff", colour), 4.5, colour)

    def test_fallback_link_colours_keep_4_5_to_1(self):
        css = self._scss()
        self.assertRegex(css, r"--hik-mp-link: #0b5ed7;")
        self.assertRegex(css, r"--hik-mp-link: #c46666;")
        self.assertGreaterEqual(_contrast("#0b5ed7", "#ffffff"), 4.5)
        self.assertGreaterEqual(_contrast("#0b5ed7", "#f4f5f7"), 4.5)
        self.assertGreaterEqual(_contrast("#c46666", "#161616"), 4.5)
        self.assertGreaterEqual(_contrast("#c46666", "#0d0d0d"), 4.5)

    def test_no_theme_colour_is_read_by_the_stylesheet(self):
        # The accent of the theme is applied by the script only, which checks its contrast.
        self.assertNotIn("var(--o-color-1", self._scss())

    def test_main_is_never_painted_by_the_stylesheet(self):
        # <main> keeps the native background: the automatic appearance reads it (mobile_portal_theme.js).
        # Only background declarations matter: layout rules (display, padding) on "> main" are allowed.
        css = self._scss()
        rules = re.findall(r"([^{}]*>\s*main\b[^{}]*)\{([^}]*)\}", css)
        self.assertTrue(rules, "the layout rules of <main> should still be checked")
        for selector, declarations in rules:
            self.assertNotRegex(declarations, r"background", selector.strip())

    def test_no_filter_brightness_is_left_on_buttons(self):
        # A filter changes the rendered colours without a check: states use the tokens instead.
        self.assertNotIn("brightness", self._scss())
