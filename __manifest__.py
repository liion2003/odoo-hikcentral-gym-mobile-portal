# -*- coding: utf-8 -*-
{
    "name": "Hik Gym Mobile Portal",
    "version": "19.0.1.1.0",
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
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
