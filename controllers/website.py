from odoo.http import request, route

from odoo.addons.website.controllers.main import Website as WebsiteMain


class HikGymMobileWebsite(WebsiteMain):
    """Website home page: the mobile home may show the connected customer's figures on `/`.

    The page is then marked ``no-store`` so that no browser or shared cache keeps it. Visitors
    get the unchanged page.
    """

    @route()
    def index(self, **kw):
        response = super().index(**kw)
        if not request.env.user._is_public() and hasattr(response, "headers"):
            response.headers["Cache-Control"] = "no-store"
        return response
