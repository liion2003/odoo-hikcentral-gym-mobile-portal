from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    # Each field is a related field to the selected website (website_id, provided by the website
    # module): values are read and written on that website only, never on a global parameter.
    _inherit = "res.config.settings"

    hik_mp_enabled = fields.Boolean(related="website_id.hik_mp_enabled", readonly=False)
    hik_mp_devices = fields.Selection(related="website_id.hik_mp_devices", readonly=False)
    hik_mp_appearance = fields.Selection(related="website_id.hik_mp_appearance", readonly=False)
    hik_mp_title = fields.Char(related="website_id.hik_mp_title", readonly=False, translate=True)
    hik_mp_intro = fields.Text(related="website_id.hik_mp_intro", readonly=False, translate=True)
    hik_mp_show_fitness = fields.Boolean(related="website_id.hik_mp_show_fitness", readonly=False)
