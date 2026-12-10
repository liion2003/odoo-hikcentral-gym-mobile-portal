import uuid

from odoo.tests import HttpCase, TransactionCase, tagged

# Test-only password, generated for each run: nothing secret is stored in the repository.
TEST_PASSWORD = uuid.uuid4().hex


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalLayout(TransactionCase):
    """Layout decisions: configuration, screen scope, app pages, home screen and navigation."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")

    def test_disabled_by_default_leaves_website_unchanged(self):
        # The default of the field is what a fresh install gets; the live DEV website may be enabled.
        self.assertFalse(self.env["website"]._fields["hik_mp_enabled"].default(self.env["website"]))
        self.website.hik_mp_enabled = False
        state = self.website._hik_mp_layout_state("/")
        self.assertFalse(state["active"])
        self.assertEqual(state["classes"], "")

    def test_disabled_portal_ignores_app_memory(self):
        self.website.hik_mp_enabled = False
        self.assertFalse(self.website._hik_mp_layout_state("/shop", app_cookie="1")["active"])
        self.assertFalse(self.website._hik_mp_layout_state("/hik-mobile", app_cookie="1")["active"])

    def test_enabled_phone_scope_marks_the_layout(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        state = self.website._hik_mp_layout_state("/shop")
        self.assertTrue(state["active"])
        self.assertIn("hik-mp-on", state["classes"].split())
        self.assertIn("hik-mp-scope-phone", state["classes"].split())
        self.assertFalse(state["app_page"])

    def test_scope_choice_is_reflected_in_css_class(self):
        self.website.hik_mp_enabled = True
        for devices in ("tablet", "all"):
            self.website.hik_mp_devices = devices
            state = self.website._hik_mp_layout_state("/shop")
            self.assertIn("hik-mp-scope-%s" % devices, state["classes"].split())

    def test_no_classic_switch_argument_any_more(self):
        # The layout depends only on the path, edit mode and the app memory: no classic choice.
        self.website.hik_mp_enabled = True
        state = self.website._hik_mp_layout_state("/shop")
        self.assertNotIn("switch", state)
        self.assertNotIn("allow_classic", state)
        self.assertFalse(hasattr(self.website, "hik_mp_allow_classic"))

    def test_app_pages_use_all_widths(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        state = self.website._hik_mp_layout_state("/hik-mobile/account")
        self.assertTrue(state["active"])
        self.assertTrue(state["app_page"])
        self.assertIn("hik-mp-scope-all", state["classes"].split())
        self.assertIn("hik-mp-app-page", state["classes"].split())

    def test_app_cookie_never_widens_the_layout_to_other_pages(self):
        # The cookie is not an activation switch: native pages keep the configured screens only.
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        without = self.website._hik_mp_layout_state("/shop", app_cookie=None)
        in_app = self.website._hik_mp_layout_state("/appointment", app_cookie="1")
        self.assertIn("hik-mp-scope-phone", without["classes"].split())
        self.assertIn("hik-mp-scope-phone", in_app["classes"].split())
        self.assertNotIn("hik-mp-scope-all", in_app["classes"].split())
        self.assertFalse(without["return_link"])
        self.assertTrue(in_app["return_link"])

    def test_app_cookie_gives_no_return_link_when_all_devices_are_covered(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "all"
        self.assertFalse(self.website._hik_mp_layout_state("/shop", app_cookie="1")["return_link"])
        self.assertFalse(self.website._hik_mp_layout_state("/hik-mobile")["return_link"])

    def test_website_edit_mode_is_never_changed(self):
        self.website.hik_mp_enabled = True
        state = self.website._hik_mp_layout_state("/hik-mobile", editable=True)
        self.assertFalse(state["active"])

    def test_home_screen_only_on_the_website_home_page(self):
        self.website.hik_mp_enabled = True
        self.assertTrue(self.website._hik_mp_layout_state("/")["home"])
        self.assertFalse(self.website._hik_mp_layout_state("/shop")["home"])
        self.assertFalse(self.website._hik_mp_layout_state("/hik-mobile")["home"])

    def test_app_path_detection(self):
        self.assertTrue(self.website._hik_mp_is_app_path("/hik-mobile"))
        self.assertTrue(self.website._hik_mp_is_app_path("/hik-mobile/book"))
        self.assertFalse(self.website._hik_mp_is_app_path("/hik-mobile-other"))
        self.assertFalse(self.website._hik_mp_is_app_path("/shop"))

    def test_visitor_navigation_has_no_personal_entries(self):
        features = {"reservations": True, "access": True}
        keys = [item["key"] for item in self.website._hik_mp_nav_items(features, False, "/hik-mobile")]
        self.assertEqual(keys, ["home", "book", "login"])
        self.assertTrue(self.website._hik_mp_nav_items(features, False, "/hik-mobile")[0]["active"])

    def test_navigation_adapts_to_available_features(self):
        nav = self.website._hik_mp_nav_items({"reservations": False, "access": False}, True, "/hik-mobile/account")
        self.assertEqual([item["key"] for item in nav], ["home", "account"])
        self.assertTrue(nav[-1]["active"])

    def test_full_navigation_for_customer_with_all_features(self):
        nav = self.website._hik_mp_nav_items({"reservations": True, "access": True}, True, "/hik-mobile")
        self.assertEqual([item["key"] for item in nav], ["home", "book", "access", "sessions", "account"])
        centre = [item["key"] for item in nav if item["center"]]
        self.assertEqual(centre, ["access"])

    def test_active_entry_is_the_book_section_for_its_subpages(self):
        nav = self.website._hik_mp_nav_items({"reservations": True, "access": False}, False, "/hik-mobile/book?tab=courses")
        self.assertEqual([item["key"] for item in nav if item["active"]], ["book"])


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalFeatures(TransactionCase):
    """Runtime feature detection and presentation settings, without customer data."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")

    def test_features_are_booleans(self):
        features = self.website._hik_mp_features()
        for key, value in features.items():
            self.assertIsInstance(value, bool, key)
        self.assertEqual(features["reservations"], features["fitness"] or features["courses"])

    def test_fitness_presentation_setting_hides_fitness_entries(self):
        # The portal is switched on explicitly: the live DEV website may be disabled, and a disabled
        # layout has no features (by design), which is not what this test checks.
        self.website.hik_mp_enabled = True
        self.website.hik_mp_show_fitness = False
        self.assertFalse(self.website._hik_mp_features()["fitness"])
        self.assertFalse(self.website._hik_mp_home_values()["features"]["fitness"])
        self.assertFalse(self.website._hik_mp_layout_state("/hik-mobile")["features"]["fitness"])

    def test_empty_partner_gives_no_data(self):
        data = self.env["hik.gym.mobile.portal.data"]
        company = self.website.company_id
        empty = self.env["res.partner"]
        self.assertIsNone(data._subscription_summary(empty, company))
        self.assertEqual(data._course_bookings(empty, company), [])
        self.assertEqual(data._fitness_bookings(empty, company), [])
        self.assertIsNone(data._next_booking(empty, company))

    def test_customer_without_booking_has_no_next_booking(self):
        partner = self.env["res.partner"].create({"name": "Client Sans Réservation"})
        data = self.env["hik.gym.mobile.portal.data"]
        company = self.website.company_id
        self.assertIsNone(data._next_booking(partner, company))
        self.assertEqual(data._course_bookings(partner, company, upcoming=False), [])

    def test_credit_wording_singular_and_plural(self):
        data = self.env["hik.gym.mobile.portal.data"]
        self.assertEqual(data.credit_label(0), "Aucun crédit disponible")
        self.assertEqual(data.credit_label(1), "1 crédit disponible")
        self.assertEqual(data.credit_label(39), "39 crédits disponibles")

    def test_course_sessions_are_public_and_grouped(self):
        sessions = self.env["hik.gym.mobile.portal.data"]._course_sessions(self.website.company_id)
        self.assertIsInstance(sessions, list)
        for group in sessions:
            self.assertTrue(group["day"])
            for item in group["items"]:
                self.assertIn(item["status"], ("open", "full", "registered"))
                self.assertNotIn("partner", item)

    def test_public_home_values_contain_no_personal_data(self):
        values = self.website.with_user(self.env.ref("base.public_user"))._hik_mp_home_values()
        self.assertFalse(values["logged"])
        self.assertIsNone(values["subscription"])
        self.assertIsNone(values["credits"])
        self.assertIsNone(values["next_booking"])
        self.assertEqual(values["first_name"], "")


@tagged("post_install", "-at_install", "hik_gym_mobile_portal")
class TestMobilePortalHttp(HttpCase):
    """HTTP behaviour: availability, no classic switch, no redirect loop, login, cache, navigation."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref("website.default_website")

    def _client_user(self):
        return self.env["res.users"].create({
            "name": "Client Test Mobile",
            "login": "client.mobile.portal@example.com",
            "password": TEST_PASSWORD,
            "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
        })

    def test_pages_are_not_found_while_disabled(self):
        self.website.hik_mp_enabled = False
        response = self.url_open("/hik-mobile", allow_redirects=False)
        self.assertEqual(response.status_code, 404)

    def test_visitor_home_shows_login_and_no_customer_page(self):
        self.website.hik_mp_enabled = True
        response = self.url_open("/hik-mobile")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Se connecter", response.text)
        self.assertIn("hik-mp-tabbar", response.text)
        self.assertNotIn("Mon compte", response.text)

    def test_customer_only_pages_require_login(self):
        self.website.hik_mp_enabled = True
        for path in ("/hik-mobile/account", "/hik-mobile/access", "/hik-mobile/reservations"):
            response = self.url_open(path, allow_redirects=False)
            self.assertIn(response.status_code, (302, 303), path)
            self.assertIn("/web/login", response.headers.get("Location", ""), path)

    def test_former_classic_switch_routes_are_gone(self):
        self.website.hik_mp_enabled = True
        self.assertEqual(self.url_open("/hik-mobile/classic", allow_redirects=False).status_code, 404)
        self.assertEqual(self.url_open("/hik-mobile/app", allow_redirects=False).status_code, 404)

    def test_no_classic_switch_on_visitor_home(self):
        self.website.hik_mp_enabled = True
        text = self.url_open("/hik-mobile").text.lower()
        self.assertNotIn("site complet", text)
        self.assertNotIn("site classique", text)
        self.assertNotIn("/hik-mobile/classic", text)
        self.assertNotIn("version application", text)

    def test_no_classic_switch_in_customer_account(self):
        self.website.hik_mp_enabled = True
        self._client_user()
        self.authenticate("client.mobile.portal@example.com", TEST_PASSWORD)
        text = self.url_open("/hik-mobile/account").text.lower()
        self.assertNotIn("site classique", text)
        self.assertNotIn("revenir au site", text)
        self.assertNotIn("/hik-mobile/classic", text)
        self.assertIn("/web/session/logout", text)

    def test_legacy_classic_cookie_has_no_effect(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        self.opener.cookies.set("hik_mp_classic", "1")
        # The portal still applies: the old cookie cannot hide it any more, and it is expired.
        response = self.url_open("/", allow_redirects=False)
        self.assertEqual(response.status_code, 200)
        self.assertIn("hik-mp-on", response.text)
        self.assertIn("hik-mp-scope-phone", response.text)
        app = self.url_open("/hik-mobile", allow_redirects=False)
        self.assertEqual(app.status_code, 200)
        self.assertIn("hik_mp_classic=", app.headers.get("Set-Cookie", ""))

    def test_untouched_desktop_site_without_app_visit(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        native = self.url_open("/contactus", allow_redirects=False)
        self.assertEqual(native.status_code, 200)
        self.assertIn("hik-mp-scope-phone", native.text)
        self.assertNotIn("hik-mp-scope-all", native.text)
        self.assertNotIn("Retour à mon espace", native.text)

    def test_app_visit_adds_a_way_back_on_native_pages_without_redirect(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        self.url_open("/hik-mobile")
        native = self.url_open("/contactus", allow_redirects=False)
        self.assertEqual(native.status_code, 200)
        self.assertIn("Retour à mon espace", native.text)
        self.assertIn("hik-mp-return-phone", native.text)
        # The layout itself stays on the configured screens: no app-wide switch.
        self.assertNotIn("hik-mp-scope-all", native.text)
        home = self.url_open("/", allow_redirects=False)
        self.assertEqual(home.status_code, 200)

    def test_header_shows_only_logo_and_profile_icon(self):
        self.website.hik_mp_enabled = True
        text = self.url_open("/hik-mobile").text
        # Logo: an image in a non-clickable block, followed by the profile icon (visitor: login).
        self.assertRegex(text, r'class="hik-mp-brand">\s*<img[^>]*>\s*</div>')
        self.assertNotRegex(text, r'<a[^>]*class="hik-mp-brand"')
        self.assertIn('aria-label="Se connecter"', text)
        self.assertNotIn('class="hik-mp-profile hik-mp-profile-login"', text)

    def test_website_home_gets_app_layout_on_phones_only_by_css_scope(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        response = self.url_open("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("hik-mp-scope-phone", response.text)
        self.assertIn("hik-mp-home", response.text)

    def test_classic_website_unchanged_when_disabled(self):
        self.website.hik_mp_enabled = False
        response = self.url_open("/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("hik-mp-", response.text)

    def test_customer_home_is_personal_and_not_cached(self):
        self.website.hik_mp_enabled = True
        self._client_user()
        self.authenticate("client.mobile.portal@example.com", TEST_PASSWORD)
        response = self.url_open("/hik-mobile")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Bonjour, Client", response.text)
        self.assertIn("Actions rapides", response.text)
        self.assertNotIn("Se connecter", response.text)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        account = self.url_open("/hik-mobile/account")
        self.assertEqual(account.status_code, 200)
        self.assertIn("/my/account", account.text)
        self.assertIn("/web/session/logout", account.text)

    def test_customer_on_website_home_is_not_cached(self):
        self.website.hik_mp_enabled = True
        self._client_user()
        self.authenticate("client.mobile.portal@example.com", TEST_PASSWORD)
        response = self.url_open("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_desktop_app_page_shows_the_navigation_bar(self):
        self.website.hik_mp_enabled = True
        self.website.hik_mp_devices = "phone"
        response = self.url_open("/hik-mobile/book")
        self.assertEqual(response.status_code, 200)
        self.assertIn("hik-mp-scope-all", response.text)
        self.assertIn("hik-mp-tabbar", response.text)

    def test_booking_page_follows_available_features(self):
        self.website.hik_mp_enabled = True
        features = self.website._hik_mp_features()
        response = self.url_open("/hik-mobile/book?tab=courses", allow_redirects=False)
        if features["reservations"]:
            self.assertEqual(response.status_code, 200)
        else:
            self.assertEqual(response.status_code, 404)
