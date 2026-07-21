from odoo import fields, models
from odoo.exceptions import UserError


class ApprovalApprover(models.Model):
    _name = 'approval.approver'
    _description = "Approval Approver Line"

    request_id = fields.Many2one(
        'approval.request',
        string="Request",
        required=True,
        ondelete='cascade',
    )
    user_id = fields.Many2one(
        'res.users',
        string="Approver",
        required=True,
    )
    status = fields.Selection(
        selection=[
            ('pending', "Pending"),
            ('approved', "Approved"),
            ('refused', "Refused"),
        ],
        string="Status",
        required=True,
        default='pending',
    )
    approval_date = fields.Datetime(string="Decision Date", readonly=True)

    def _approve(self):
        self._check_can_respond()
        self.sudo().write({'status': 'approved', 'approval_date': fields.Datetime.now()})

    def _refuse(self):
        self._check_can_respond()
        self.sudo().write({'status': 'refused', 'approval_date': fields.Datetime.now()})

    def _check_can_respond(self):
        """A line may only be answered once, and only by the assigned approver."""
        self.ensure_one()
        if self.user_id != self.env.user:
            raise UserError(self.env._("You can only respond on your own approval line."))
        if self.status != 'pending':
            raise UserError(self.env._("You have already responded to this request."))
