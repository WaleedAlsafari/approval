from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval


class ApprovalCategory(models.Model):
    _name = 'approval.category'
    _description = "Approval Category"
    _order = 'sequence, name'

    name = fields.Char(string="Name", required=True, translate=True)
    active = fields.Boolean(string="Active", default=True)
    sequence = fields.Integer(string="Sequence", default=10)
    model_id = fields.Many2one(
        'ir.model',
        string="Applies To",
        ondelete='cascade', ##
        domain="[('id', 'in', available_model_ids)]",
        help="Leave empty for standalone requests that are not linked to a document.",
    )
    model_name = fields.Char(related='model_id.model', store=True, index=True) ##
    available_model_ids = fields.Many2many(
        'ir.model',
        string="Available Models",
        compute='_compute_available_model_ids',
    )
    domain = fields.Char(
        string="Condition",
        default='[]',
        help="Only documents matching this condition need this approval.",
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        default=lambda self: self.env.company,
    )
    approval_minimum = fields.Integer(
        string="Minimum Approvals",
        required=True,
        default=1,
        help="Minimum number of approvals required to approve any request of this type.",
    )
    requires_all = fields.Boolean(
        string="Requires All Approvers",
        help="If set, every assigned approver must approve before the request is approved.",
    )
    approver_type = fields.Selection(
        selection=[
            ('user', "Specific Users"),
            ('role', "Company Role"),
        ],
        string="Approvers Defined By",
        required=True,
        default='user',
    )
    approver_ids = fields.Many2many(
        'res.users',
        string="Approvers",
        help="Fixed list of users authorized to approve requests of this type.",
    )
    role_ids = fields.Many2many(
        'res.groups',
        'approval_category_role_rel', ##
        'category_id',
        'group_id',
        string="Roles",
        help="Everyone holding one of these roles is an approver for this request type.",
    )
    available_role_ids = fields.Many2many(
        'res.groups',
        string="Available Roles",
        compute='_compute_available_role_ids',
    )
    request_count = fields.Integer(string="Requests", compute='_compute_request_count')

    def _compute_available_role_ids(self):
        roles = self._company_role_groups()
        for category in self:
            category.available_role_ids = roles

    def _compute_available_model_ids(self):
        models = self._mixin_models()
        for category in self:
            category.available_model_ids = models

    @api.model
    def _mixin_models(self):
        mixin = self.env.registry['approval.mixin']
        names = [
            name for name in self.env.registry
            if not self.env.registry[name]._abstract
            and issubclass(self.env.registry[name], mixin)
        ]
        return self.env['ir.model'].sudo().search([('model', 'in', names)])

    @api.model
    def _company_role_groups(self):
        approver_group = self.env.ref('approvals.group_approval_approver', raise_if_not_found=False)
        manager_group = self.env.ref('approvals.group_approval_manager', raise_if_not_found=False)
        if not approver_group:
            return self.env['res.groups']
        roles = self.env['res.groups'].search([('implied_ids', 'in', approver_group.ids)])
        return roles - manager_group

    def _compute_request_count(self):
        data = self.env['approval.request']._read_group(
            [('category_id', 'in', self.ids)], ['category_id'], ['__count'],
        )
        counts = {category.id: count for category, count in data}
        for category in self:
            category.request_count = counts.get(category.id, 0)

    @api.model
    def _match_document(self, record):
        categories = self.sudo().search([('model_name', '=', record._name)])
        matched = self.browse()
        company = record.company_id if 'company_id' in record._fields else False
        for category in categories:
            if category.company_id and company and category.company_id != company:
                continue
            try:
                domain = safe_eval(category.domain or '[]')
            except (SyntaxError, ValueError):
                continue
            if record.filtered_domain(domain):
                matched |= category
        return matched

    @api.constrains('domain')
    def _check_domain(self):
        for category in self:
            try:
                safe_eval(category.domain or '[]')
            except (SyntaxError, ValueError) as error:
                raise ValidationError(self.env._(
                    "The condition of '%(name)s' is not a valid domain.", name=category.name,
                )) from error

    def _resolve_approvers(self):
        self.ensure_one()
        if self.approver_type == 'role':
            if not self.role_ids:
                return self.env['res.users']
            users = self.env['res.users'].sudo().search([('all_group_ids', 'in', self.role_ids.ids)])
        else:
            users = self.approver_ids
        if self.company_id:
            users = users.filtered(lambda user: self.company_id in user.company_ids)
        return users

    @api.constrains('approval_minimum')
    def _check_approval_minimum(self):
        for category in self:
            if category.approval_minimum < 1:
                raise ValidationError(self.env._("The minimum number of approvals must be at least 1."))

    @api.constrains('approver_type', 'approver_ids', 'role_ids')
    def _check_approvers_defined(self):
        for category in self:
            if category.approver_type == 'user' and not category.approver_ids:
                raise ValidationError(self.env._(
                    "'%(name)s' must have at least one approver.", name=category.name,
                ))
            if category.approver_type == 'role' and not category.role_ids:
                raise ValidationError(self.env._(
                    "'%(name)s' must have at least one role.", name=category.name,
                ))

    @api.constrains('approval_minimum', 'approver_ids', 'approver_type')
    def _check_minimum_reachable(self):
        for category in self:
            if category.approver_type != 'user':
                continue
            if category.approval_minimum > len(category.approver_ids):
                raise ValidationError(self.env._(
                    "'%(name)s' requires %(minimum)s approvals but only has %(count)s approver(s). "
                    "Requests of this type could never be approved.",
                    name=category.name,
                    minimum=category.approval_minimum,
                    count=len(category.approver_ids),
                ))

    def action_view_requests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Requests"),
            'res_model': 'approval.request',
            'view_mode': 'list,form',
            'domain': [('category_id', '=', self.id)],
            'context': {'default_category_id': self.id},
        }
