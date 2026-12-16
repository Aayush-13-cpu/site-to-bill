from odoo import models

# Everything that feeds progress, billing or audit checks is audited.


class CmSiteLog(models.Model):
    _name = "cm.site.log"
    _inherit = ["cm.site.log", "cm.audit.mixin"]


class CmSiteLogWork(models.Model):
    _name = "cm.site.log.work"
    _inherit = ["cm.site.log.work", "cm.audit.mixin"]


class CmSiteLogLabour(models.Model):
    _name = "cm.site.log.labour"
    _inherit = ["cm.site.log.labour", "cm.audit.mixin"]


class CmSiteLogMaterial(models.Model):
    _name = "cm.site.log.material"
    _inherit = ["cm.site.log.material", "cm.audit.mixin"]


class CmSiteLogEquipment(models.Model):
    _name = "cm.site.log.equipment"
    _inherit = ["cm.site.log.equipment", "cm.audit.mixin"]


class CmSiteLogDelay(models.Model):
    _name = "cm.site.log.delay"
    _inherit = ["cm.site.log.delay", "cm.audit.mixin"]


class CmBoqItem(models.Model):
    _name = "cm.boq.item"
    _inherit = ["cm.boq.item", "cm.audit.mixin"]


class CmLocation(models.Model):
    _name = "cm.location"
    _inherit = ["cm.location", "cm.audit.mixin"]
