from odoo.http import request, route

from odoo.addons.website.controllers.main import Website as WebsiteMain


class HikGymMobileWebsite(WebsiteMain):
    """Website home page: the mobile home may show the connected customer's figures on `/`.

    The page is then marked ``no-store`` so that no browser or shared cache keeps it. Visitors
    get the unchanged page.
    """

    @route()
    def index(self, **kw):
        # Odoo reroutes "/" to the website home page (homepage_url, e.g. /shop) before rendering. The
        # request path then reads "/shop", so the flag tells the layout that this is the home request.
        # Only this route sets it: a visit to /shop itself never gets the home screen.
        request.update_context(hik_mp_home=True)
        response = super().index(**kw)
        if not request.env.user._is_public() and hasattr(response, "headers"):
            response.headers["Cache-Control"] = "no-store"
        return response
