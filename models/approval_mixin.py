from odoo import fields, models

APPROVAL_STATES = {
    'draft': 'pending',
    'submitted': 'pending',
    'approved': 'approved',
    'refused': 'refused',
}


class ApprovalMixin(models.AbstractModel):
    _name = 'approval.mixin'
    _description = "Approval Mixin"

    approval_ids = fields.Many2many(
        'approval.request',
        string="Approvals",
        compute='_compute_approvals',
    )
    approval_count = fields.Integer(string="Approval Count", compute='_compute_approvals')
    approval_state = fields.Selection(
        selection=[
            ('none', "No Approval"),
            ('pending', "Waiting Approval"),
            ('approved', "Approved"),
            ('refused', "Refused"),
        ],
        string="Approval Status",
        compute='_compute_approvals',
    )

    def _compute_approvals(self):
        requests = self.env['approval.request'].sudo().search([
            ('res_model', '=', self._name),
            ('res_id', 'in', self.ids),
            ('state', '!=', 'cancelled'),
        ], order='id')
        grouped = {}
        for request in requests:
            grouped.setdefault(request.res_id, requests.browse())
            grouped[request.res_id] |= request
        for record in self:
            linked = grouped.get(record.id, requests.browse())
            record.approval_ids = linked
            record.approval_count = len(linked)
            record.approval_state = APPROVAL_STATES.get(linked[-1:].state, 'none') if linked else 'none'

    def _approval_categories(self):
        self.ensure_one()
        return self.env['approval.category']._match_document(self)

    def _approval_needed(self):
        self.ensure_one()
        if self.env.context.get('approval_bypass'):
            return False
        if self.approval_state in ('pending', 'approved'):
            return False
        return bool(self._approval_categories())

    def _approval_request_values(self, category):
        self.ensure_one()
        values = {
            'name': self.display_name,
            'category_id': category.id,
            'res_model': self._name,
            'res_id': self.id,
        }
        if 'company_id' in self._fields and self.company_id:
            values['company_id'] = self.company_id.id
        return values

    def _approval_request_create(self):
        self.ensure_one()
        requests = self.env['approval.request'].sudo()
        for category in self._approval_categories():
            request = requests.create(self._approval_request_values(category))
            request.action_submit()
            requests |= request
        return requests

    def _approval_check(self):
        blocked = self.browse()
        for record in self:
            if record._approval_needed():
                record._approval_request_create()
                blocked |= record
        return blocked

    def _on_approval_approved(self):
        return True

    def _on_approval_refused(self):
        return True

    def action_request_approval(self):
        self.ensure_one()
        return self._approval_request_create()

    def action_open_approvals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Approvals"),
            'res_model': 'approval.request',
            'view_mode': 'list,form',
            'domain': [('res_model', '=', self._name), ('res_id', '=', self.id)],
        }
