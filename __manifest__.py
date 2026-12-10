# -*- coding: utf-8 -*-
{
    "name": "Hik Gym Mobile Portal",
    "version": "19.0.1.2.0",
    "summary": "Smartphone app-style navigation and dashboard on top of the Odoo website",
    "description": (
        "Generic mobile presentation layer for gym websites: bottom navigation, visitor home, "
        "personal client dashboard and simplified pages. Business features (Fitness bookings, "
        "courses, credits, subscriptions, access QR codes) are detected at runtime and reused "
        "through their existing routes and models; none of them is required. See README.md."
    ),
    "author": "Vincent",
    "license": "OPL-1",
    "category": "Website",
    "depends": [
        "website",
        "portal",
        "auth_signup",
    ],
    "data": [
        "views/res_config_settings_views.xml",
        "views/website_layout_templates.xml",
        "views/mobile_portal_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "hik_gym_mobile_portal/static/src/scss/mobile_portal.scss",
        ],
        # Minimal bundle: loaded deferred in the head, before the lazy bundle. The palette must be
        # applied before the first measure; web.assets_frontend_lazy only loads after the page.
        "web.assets_frontend_minimal": [
            "hik_gym_mobile_portal/static/src/js/mobile_portal_theme.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
