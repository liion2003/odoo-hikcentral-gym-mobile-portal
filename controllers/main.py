from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request

from ..models.website import APP_COOKIE, APP_PREFIX, LEGACY_CLASSIC_COOKIE


class HikGymMobilePortal(http.Controller):
    """Mobile app-style pages. Every page reads the connected customer from the session only.

    No route takes a customer, booking, registration or card identifier from the browser: the
    pages list what belongs to ``request.env.user.partner_id`` in the company of the website, and
    existing routes (``/my/courses/<id>``, ``/my/access-qr``...) keep their own checks.
    """

    def _mobile_website(self):
        website = request.website
        if not website.hik_mp_enabled:
            raise NotFound()
        return website

    def _mobile_page_values(self, website, page_name, **extra):
        user = request.env.user
        values = {
            "website": website,
            "page_name": page_name,
            "features": website._hik_mp_features(),
            "logged": not user._is_public(),
            "partner": user.partner_id if not user._is_public() else False,
            "company": website.company_id.sudo(),
            "contact": website.company_id.partner_id.sudo(),
        }
        values.update(extra)
        return values

    def _render_app_page(self, website, template, page_name, no_store=False, **extra):
        """Render an app page and remember, in the browser, that the visitor is in the app."""
        response = request.render(template, self._mobile_page_values(website, page_name, **extra))
        response.set_cookie(APP_COOKIE, "1", path="/", samesite="Lax")
        # Cookie of the removed classic-site switch: expired, and never read any more.
        response.delete_cookie(LEGACY_CLASSIC_COOKIE, path="/")
        if no_store:
            # Personal figures on the page: never stored by a browser or proxy cache.
            response.headers["Cache-Control"] = "no-store"
        return response

    def _bookings(self, partner, company, features, upcoming):
        data = request.env["hik.gym.mobile.portal.data"]
        items = []
        if features["courses"]:
            items += data._course_bookings(partner, company, upcoming=upcoming)
        if features["fitness"]:
            items += data._fitness_bookings(partner, company, upcoming=upcoming)
        return sorted(items, key=lambda item: item["start"], reverse=not upcoming)

    # ------------------------------------------------------------------
    # Accueil (visiteur ou client)
    # ------------------------------------------------------------------
    @http.route([APP_PREFIX], type="http", auth="public", website=True, sitemap=False)
    def hik_mp_home(self, **_kw):
        website = self._mobile_website()
        home = website._hik_mp_home_values()
        return self._render_app_page(
            website, "hik_gym_mobile_portal.page_home", "hik_mp_home",
            no_store=home["logged"], home=home,
        )

    # ------------------------------------------------------------------
    # Réserver : Fitness et cours collectifs, avec présélection par l'accueil
    # ------------------------------------------------------------------
    @http.route([APP_PREFIX + "/book"], type="http", auth="public", website=True, sitemap=False)
    def hik_mp_book(self, tab=None, **_kw):
        website = self._mobile_website()
        features = website._hik_mp_features()
        if not features["reservations"]:
            raise NotFound()
        if tab not in ("fitness", "courses") or not features.get(tab):
            tab = "fitness" if features["fitness"] else "courses"
        sessions = []
        if tab == "courses":
            sessions = request.env["hik.gym.mobile.portal.data"]._course_sessions(
                website.company_id, partner=None if request.env.user._is_public() else request.env.user.partner_id,
            )
        return self._render_app_page(
            website, "hik_gym_mobile_portal.page_book", "hik_mp_book",
            features=features, tab=tab, sessions=sessions,
        )

    # ------------------------------------------------------------------
    # Mes séances
    # ------------------------------------------------------------------
    @http.route([APP_PREFIX + "/reservations"], type="http", auth="user", website=True, sitemap=False)
    def hik_mp_reservations(self, tab="upcoming", **_kw):
        website = self._mobile_website()
        features = website._hik_mp_features()
        if not features["reservations"]:
            raise NotFound()
        upcoming = tab != "past"
        partner = request.env.user.partner_id
        return self._render_app_page(
            website, "hik_gym_mobile_portal.page_reservations", "hik_mp_reservations", no_store=True,
            features=features, upcoming=upcoming,
            bookings=self._bookings(partner, website.company_id, features, upcoming),
        )

    # ------------------------------------------------------------------
    # Mon accès : lien vers la page QR existante (aucun QR généré ici)
    # ------------------------------------------------------------------
    @http.route([APP_PREFIX + "/access"], type="http", auth="user", website=True, sitemap=False)
    def hik_mp_access(self, **_kw):
        website = self._mobile_website()
        return self._render_app_page(
            website, "hik_gym_mobile_portal.page_access", "hik_mp_access", no_store=True,
            features=website._hik_mp_features(),
        )

    # ------------------------------------------------------------------
    # Mon compte : menu, coordonnées du centre, site classique, déconnexion
    # ------------------------------------------------------------------
    @http.route([APP_PREFIX + "/account"], type="http", auth="user", website=True, sitemap=False)
    def hik_mp_account(self, **_kw):
        website = self._mobile_website()
        return self._render_app_page(
            website, "hik_gym_mobile_portal.page_account", "hik_mp_account",
            features=website._hik_mp_features(),
        )

