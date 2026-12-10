from odoo import api, fields, models

# Set when a visitor has opened the app. Session cookie (no max-age): it never activates the layout,
# it only shows a way back to the app on native pages outside the configured screens.
APP_COOKIE = "hik_mp_app"
# Former switch cookie: no longer read, expired by the app pages so it cannot linger.
LEGACY_CLASSIC_COOKIE = "hik_mp_classic"
APP_PREFIX = "/hik-mobile"

DEVICE_SCOPES = [
    ("phone", "Smartphones uniquement"),
    ("tablet", "Smartphones et tablettes"),
    ("all", "Tous les appareils"),
]
APPEARANCES = [
    ("auto", "Selon le thème du site"),
    ("light", "Clair"),
    ("dark", "Sombre"),
]
# Checkout and payment steps: the native pages keep their own header and footer, no app bar is added.
FUNNEL_PREFIXES = (
    "/shop/cart",
    "/shop/address",
    "/shop/extra_info",
    "/shop/checkout",
    "/shop/confirm_order",
    "/shop/payment",
    "/shop/confirmation",
    "/payment",
    "/my/payment_method",
)


class Website(models.Model):
    _inherit = "website"

    hik_mp_enabled = fields.Boolean(
        string="Activer le portail mobile",
        default=False,
        help="When disabled, the website is unchanged. Each website is configured separately.",
    )
    hik_mp_devices = fields.Selection(
        DEVICE_SCOPES,
        string="Appareils concernés",
        default="phone",
        required=True,
        help=(
            "Phone: screen width up to 767 px. Tablet: up to 1024 px. All: every width. "
            "The choice is made by the browser's screen width (CSS media queries), not by the User-Agent."
        ),
    )
    hik_mp_appearance = fields.Selection(
        APPEARANCES,
        string="Apparence",
        default="auto",
        required=True,
        help=(
            "Automatic: the app reads the background colour of the website theme and uses the matching "
            "palette. Light or dark: the palette is forced, whatever the theme."
        ),
    )
    hik_mp_title = fields.Char(
        string="Titre d'accueil",
        translate=True,
        help="Title of the visitor home screen. Empty: « Bienvenue chez <nom du site> ».",
    )
    hik_mp_intro = fields.Text(
        string="Texte d'accueil",
        translate=True,
        help="Short text under the title of the visitor home screen. Empty: a text matching the enabled features.",
    )
    hik_mp_show_fitness = fields.Boolean(
        string="Afficher les réservations Fitness",
        default=True,
        help=(
            "Presentation only. Disable it when the centre gives Fitness access without booking: "
            "the portal then hides Fitness booking entries. Booking rules and access rights are not changed."
        ),
    )

    # ------------------------------------------------------------------
    # Layout decisions (called from the website layout template)
    # ------------------------------------------------------------------
    def _hik_mp_is_app_path(self, path):
        return path == APP_PREFIX or (path or "").startswith(APP_PREFIX + "/")

    @api.model
    def _hik_mp_is_funnel_path(self, path):
        """Checkout and payment steps, where the app bars are never added."""
        return any(path == prefix or path.startswith(prefix + "/") for prefix in FUNNEL_PREFIXES)

    def _hik_mp_layout_state(self, path="/", editable=False, app_cookie=None, home_request=False):
        """Everything the layout needs to decide what to render. No personal data.

        The portal is decided only by its configuration and the screen width:
        - Pages under ``/hik-mobile`` always use the app layout, whatever the screen width.
        - When the portal is enabled, the other pages use it on the configured screens only (CSS).
        - The home screen replaces the content of the path ``/`` only. The path ``/shop`` is never
          the home screen, even when the website home page is set to ``/shop``. The homepage
          setting itself is never changed.
        - The cookie ``hik_mp_app`` never activates the layout. It only tells that the visitor
          opened the app in this browser session: on a screen outside the configured scope, the
          native page then shows a "Retour à mon espace" link. Nothing lasts beyond the session.
        - Nothing is changed in website edit mode, when the portal is disabled, nor in the
          checkout and payment steps (see FUNNEL_PREFIXES).
        """
        self.ensure_one()
        app_page = self._hik_mp_is_app_path(path)
        funnel = self._hik_mp_is_funnel_path(path)
        in_app = app_cookie == "1"
        active = bool(not editable and self.hik_mp_enabled and not funnel)
        if not active:
            return {"active": False, "app_page": False, "home": False, "classes": "", "logged": False,
                    "return_link": False, "features": {}, "nav": [], "theme": "auto"}
        # home_request: the request is "/", rerouted by Odoo to the home page (homepage_url) so that
        # path reads e.g. "/shop". Only the "/" route sets it (controllers/website.py).
        home = bool(not app_page and (path == "/" or home_request))
        scope = "hik-mp-scope-all" if app_page else "hik-mp-scope-%s" % self.hik_mp_devices
        # Way back from a native page, only where the app layout is not shown on that screen.
        return_link = bool(in_app and not app_page and self.hik_mp_devices != "all")
        classes = ["hik-mp-on", scope]
        if app_page:
            classes.append("hik-mp-app-page")
        if home:
            classes.append("hik-mp-home")
        # Appearance: forced palette, or automatic (the script reads the theme background).
        theme = self.hik_mp_appearance or "auto"
        classes.append("hik-mp-theme-%s" % theme)
        logged = not self.env.user._is_public()
        features = self._hik_mp_features()
        return {
            "active": True,
            "app_page": app_page,
            "home": home,
            "return_link": return_link,
            "classes": " ".join(classes),
            "logged": logged,
            "features": features,
            "theme": theme,
            "nav": self._hik_mp_nav_items(features, logged, path),
        }

    @api.model
    def _hik_mp_default_intro(self, features):
        """Visitor text used when the website has none. It names only features really enabled."""
        if features.get("reservations"):
            return "Réservez vos séances en quelques touches."
        return "Découvrez nos services en quelques touches."

    @api.model
    def _hik_mp_nav_items(self, features, logged, path):
        """Bottom navigation. Only the entries really available are returned, in this order:
        Accueil, Réserver, Mon accès (central, highlighted), Mes séances, Mon compte.
        """
        items = [("home", "Accueil", "fa-home", APP_PREFIX, False)]
        if features.get("reservations"):
            items.append(("book", "Réserver", "fa-calendar-plus-o", APP_PREFIX + "/book", False))
        if logged:
            if features.get("access"):
                items.append(("access", "Mon accès", "fa-qrcode", APP_PREFIX + "/access", True))
            if features.get("reservations"):
                items.append(("sessions", "Mes séances", "fa-calendar-check-o", APP_PREFIX + "/reservations", False))
            items.append(("account", "Mon compte", "fa-user", APP_PREFIX + "/account", False))
        else:
            items.append(("login", "Connexion", "fa-sign-in", "/web/login?redirect=" + APP_PREFIX, False))
        return [
            {
                "key": key, "label": label, "icon": icon, "url": url, "center": center,
                "active": path == url.split("?")[0] or (key == "book" and path.startswith(APP_PREFIX + "/book")),
            }
            for key, label, icon, url, center in items
        ]

    # ------------------------------------------------------------------
    # Feature detection
    # ------------------------------------------------------------------
    @api.model
    def _hik_mp_module_installed(self, name):
        return bool(self.env["ir.module.module"].sudo().search_count([
            ("name", "=", name), ("state", "=", "installed"),
        ]))

    def _hik_mp_features(self):
        """Business features usable on this website, detected at runtime.

        Presence of a model is not enough: each flag also checks the configuration it needs.
        The result contains only booleans, never data about a customer.
        """
        self.ensure_one()
        env = self.env
        fitness = False
        if "hik.gym.room" in env and self.hik_mp_show_fitness:
            fitness = bool(env["hik.gym.room"].sudo().search_count([
                ("active", "=", True), ("gym_enabled", "=", True), ("company_id", "=", self.company_id.id),
            ]))
        courses = "event.event" in env and "is_gym_course" in env["event.event"]._fields
        access = False
        if "hik.config" in env:
            config = env["hik.config"].sudo().search([], limit=1)
            access = bool(config and config.portal_qr_enabled)
        subscriptions = (
            "sale.order" in env
            and "is_subscription" in env["sale.order"]._fields
            and "subscription_state" in env["sale.order"]._fields
        )
        return {
            "fitness": fitness,
            "courses": courses,
            "reservations": fitness or courses,
            "access": access,
            "subscriptions": subscriptions,
            "credits": "hik.gym.course.credit.allocation" in env,
            "shop": self._hik_mp_module_installed("website_sale"),
            "invoices": "account.move" in env,
            "signup": env["res.users"]._get_signup_invitation_scope() == "b2c",
        }

    # ------------------------------------------------------------------
    # Home screen data
    # ------------------------------------------------------------------
    def _hik_mp_home_values(self):
        """Values of the home screen. Personal figures only for the connected customer."""
        self.ensure_one()
        user = self.env.user
        company = self.company_id
        # Public identity of the centre only (name, phone, email, address). A portal user cannot
        # read the company partner record, and none of this data belongs to a customer.
        features = self._hik_mp_features()
        values = {
            "website": self,
            "company": company.sudo(),
            "contact": company.partner_id.sudo(),
            "features": features,
            "title": (self.hik_mp_title or "").strip() or "Bienvenue chez %s" % self.name,
            "intro": (self.hik_mp_intro or "").strip() or self._hik_mp_default_intro(features),
            "logged": not user._is_public(),
            "first_name": "",
            "subscription": None,
            "credits": None,
            "next_booking": None,
        }
        if values["logged"]:
            partner = user.partner_id
            data = self.env["hik.gym.mobile.portal.data"]
            values["first_name"] = (partner.name or "").split(" ")[0] if partner.name else ""
            if values["features"]["subscriptions"]:
                values["subscription"] = data._subscription_summary(partner, company)
            if values["features"]["credits"]:
                values["credits"] = data._credit_summary(partner, company)
            if values["features"]["reservations"]:
                values["next_booking"] = data._next_booking(
                    partner, company, include_fitness=values["features"]["fitness"],
                )
        return values
