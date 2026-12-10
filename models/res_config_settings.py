from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    hik_mp_enabled = fields.Boolean(related="website_id.hik_mp_enabled", readonly=False)
    hik_mp_devices = fields.Selection(related="website_id.hik_mp_devices", readonly=False)
    hik_mp_show_fitness = fields.Boolean(related="website_id.hik_mp_show_fitness", readonly=False)
