from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalAppearance(TransactionCase):
    """Appearance (light, dark, automatic), checkout protection, home path and module texts (19.0.1.2.0)."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        self.public = self.env.ref("base.public_user")

    def _classes(self, path, **kwargs):
        return self.website._hik_mp_layout_state(path, **kwargs)["classes"].split()

    # Appearance -----------------------------------------------------------

    def test_appearance_defaults_to_automatic(self):
        self.assertEqual(self.website._fields["hik_mp_appearance"].default(self.website), "auto")
        self.website.hik_mp_appearance = "auto"
        self.assertIn("hik-mp-theme-auto", self._classes("/shop"))

    def test_forced_light_and_dark_palettes(self):
        self.website.hik_mp_appearance = "light"
        classes = self._classes("/shop")
        self.assertIn("hik-mp-theme-light", classes)
        self.assertNotIn("hik-mp-theme-auto", classes)
        self.website.hik_mp_appearance = "dark"
        classes = self._classes("/shop")
        self.assertIn("hik-mp-theme-dark", classes)
        self.assertNotIn("hik-mp-theme-light", classes)

    def test_appearance_state_is_reported(self):
        self.website.hik_mp_appearance = "dark"
        self.assertEqual(self.website._hik_mp_layout_state("/")["theme"], "dark")

    def test_appearance_does_not_change_a_disabled_website(self):
        self.website.hik_mp_enabled = False
        self.website.hik_mp_appearance = "dark"
        state = self.website._hik_mp_layout_state("/shop")
        self.assertFalse(state["active"])
        self.assertEqual(state["classes"], "")

    # Checkout and payment protection ---------------------------------------

    def test_checkout_and_payment_steps_get_no_app_layer(self):
        for path in (
            "/shop/cart",
            "/shop/address",
            "/shop/checkout",
            "/shop/payment",
            "/shop/payment/validate",
            "/shop/confirmation",
            "/payment/mollie/return",
            "/my/payment_method",
        ):
            state = self.website._hik_mp_layout_state(path, app_cookie="1")
            self.assertFalse(state["active"], path)
            self.assertEqual(state["classes"], "", path)
            self.assertFalse(state["return_link"], path)
            self.assertEqual(state["nav"], [], path)

    def test_shop_catalogue_keeps_the_app_layer(self):
        for path in ("/shop", "/shop/product-name-1", "/appointment"):
            self.assertTrue(self.website._hik_mp_layout_state(path)["active"], path)

    def test_similar_paths_are_not_mistaken_for_funnel_steps(self):
        self.assertFalse(self.website._hik_mp_is_funnel_path("/shop/cartography"))
        self.assertFalse(self.website._hik_mp_is_funnel_path("/payments-info"))
        self.assertTrue(self.website._hik_mp_is_funnel_path("/shop/cart"))

    # Home screen only on "/" -------------------------------------------------

    def test_shop_is_never_home_even_when_it_is_the_homepage(self):
        self.website.homepage_url = "/shop"
        self.assertFalse(self.website._hik_mp_layout_state("/shop")["home"])
        self.assertTrue(self.website._hik_mp_layout_state("/")["home"])

    def test_rerouted_home_request_keeps_the_home_screen(self):
        # Odoo reroutes "/" to /shop when homepage_url is /shop: the path reads /shop, the request is home.
        self.website.homepage_url = "/shop"
        self.assertTrue(self.website._hik_mp_layout_state("/shop", home_request=True)["home"])
        self.assertFalse(self.website._hik_mp_layout_state("/shop")["home"])
        self.assertFalse(self.website._hik_mp_layout_state("/hik-mobile", home_request=True)["home"])

    def test_homepage_setting_is_never_changed_by_the_layout(self):
        self.website.homepage_url = "/shop"
        self.website._hik_mp_layout_state("/")
        self.website._hik_mp_layout_state("/shop")
        self.assertEqual(self.website.homepage_url, "/shop")

    # Texts -------------------------------------------------------------------

    def test_default_intro_matches_enabled_features(self):
        intro = self.website._hik_mp_default_intro
        self.assertIn("séances", intro({"reservations": True}))
        self.assertNotIn("séance", intro({"reservations": False}))
        self.assertNotIn("accès", intro({"reservations": False, "access": True}))

    def test_custom_title_and_intro_are_used_on_the_visitor_home(self):
        self.website.hik_mp_title = "Bienvenue au club"
        self.website.hik_mp_intro = "Ouvert tous les jours."
        values = self.website.with_user(self.public)._hik_mp_home_values()
        self.assertEqual(values["title"], "Bienvenue au club")
        self.assertEqual(values["intro"], "Ouvert tous les jours.")

    def test_empty_texts_fall_back_to_defaults(self):
        self.website.hik_mp_title = False
        self.website.hik_mp_intro = "   "
        values = self.website.with_user(self.public)._hik_mp_home_values()
        self.assertEqual(values["title"], "Bienvenue chez %s" % self.website.name)
        self.assertEqual(values["intro"], self.website._hik_mp_default_intro(values["features"]))

    def test_texts_are_translatable(self):
        self.assertTrue(self.website._fields["hik_mp_title"].translate)
        self.assertTrue(self.website._fields["hik_mp_intro"].translate)
