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

    approval_count = fields.Integer(
        string="Approval Count",
        compute='_compute_approvals',
        compute_sudo=True,
    )
    approval_state = fields.Selection(
        selection=[
            ('none', "No Approval"),
            ('pending', "Waiting Approval"),
            ('approved', "Approved"),
            ('refused', "Refused"),
        ],
        string="Approval Status",
        compute='_compute_approvals',
        compute_sudo=True,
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
            record.approval_count = len(linked)
            record.approval_state = APPROVAL_STATES.get(linked[-1:].state, 'none') if linked else 'none'

    def _approval_categories(self):
        self.ensure_one()
        return self.env['approval.category']._match_document(self)

    def _approval_request_states(self):
        self.ensure_one()
        requests = self.env['approval.request'].sudo().search([
            ('res_model', '=', self._name),
            ('res_id', '=', self.id),
            ('state', '!=', 'cancelled'),
        ])
        return set(requests.mapped('state'))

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
            if record.env.context.get('approval_bypass'):
                continue
            if not record._approval_categories():
                continue
            states = record._approval_request_states()
            if 'submitted' in states:
                blocked |= record
                continue
            if 'approved' in states:
                continue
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
