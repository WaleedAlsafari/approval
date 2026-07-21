from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

LOCKED_AFTER_DRAFT = ('category_id', 'request_owner_id', 'request_date')


class ApprovalRequest(models.Model):
    _name = 'approval.request'
    _description = "Approval Request"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    reference = fields.Char(
        string="Reference",
        default="New",
        copy=False,
        readonly=True,
        index=True,
    )
    name = fields.Char(string="Title", required=True, tracking=True)
    category_id = fields.Many2one(
        'approval.category',
        string="Type",
        required=True,
        tracking=True,
        help="Request type; determines the rules and the approver list to apply.",
    )
    request_owner_id = fields.Many2one(
        'res.users',
        string="Request Owner",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
    )
    request_date = fields.Date(
        string="Request Date",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    description = fields.Text(string="Description")
    res_model = fields.Char(string="Document Model", index=True, copy=False)
    res_id = fields.Many2oneReference(
        string="Document ID",
        model_field='res_model',
        index=True,
        copy=False,
    )
    document_name = fields.Char(string="Document", compute='_compute_document_name')
    state = fields.Selection(
        selection=[
            ('draft', "Draft"),
            ('submitted', "Submitted"),
            ('approved', "Approved"),
            ('refused', "Refused"),
            ('cancelled', "Cancelled"),
        ],
        string="Status",
        required=True,
        default='draft',
        tracking=True,
    )
    approver_ids = fields.One2many(
        'approval.approver',
        'request_id',
        string="Approvers",
    )
    user_status = fields.Selection(
        selection=[
            ('none', "Not an approver"),
            ('pending', "Pending"),
            ('approved', "Approved"),
            ('refused', "Refused"),
        ],
        string="Your Status",
        compute='_compute_user_status',
        compute_sudo=False,
    )
    approved_count = fields.Integer(string="Approvals", compute='_compute_approval_counts')
    approver_count = fields.Integer(string="Total Approvers", compute='_compute_approval_counts')

    @api.depends('approver_ids.user_id', 'approver_ids.status')
    @api.depends_context('uid')
    def _compute_user_status(self):
        for request in self:
            line = request.approver_ids.filtered(lambda a: a.user_id == self.env.user)
            request.user_status = line[:1].status if line else 'none'

    @api.depends('res_model', 'res_id')
    def _compute_document_name(self):
        for request in self:
            document = request._document()
            request.document_name = document.sudo().display_name if document else False

    @api.depends('approver_ids.status')
    def _compute_approval_counts(self):
        for request in self:
            request.approver_count = len(request.approver_ids)
            request.approved_count = len(request.approver_ids.filtered(lambda a: a.status == 'approved'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('reference', 'New') == 'New':
                vals['reference'] = self.env['ir.sequence'].sudo().next_by_code('approval.request') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        locked = [f for f in LOCKED_AFTER_DRAFT if f in vals]
        if locked:
            for request in self:
                if request.state != 'draft':
                    raise UserError(self.env._(
                        "You cannot change %(fields)s once the request has been submitted.",
                        fields=", ".join(self._fields[f].string for f in locked),
                    ))
        return super().write(vals)

    @api.constrains('company_id', 'category_id')
    def _check_company(self):
        for request in self:
            category_company = request.category_id.company_id
            if category_company and category_company != request.company_id:
                raise ValidationError(self.env._(
                    "The request type '%(category)s' belongs to another company.",
                    category=request.category_id.name,
                ))

    def action_submit(self):
        for request in self:
            if request.state != 'draft':
                raise UserError(self.env._("Only draft requests can be submitted."))
            if not request.category_id:
                raise UserError(self.env._("You must select a request type before submitting."))
            approvers = request.category_id._resolve_approvers()
            if not approvers:
                raise UserError(self.env._("The selected request type has no approvers configured."))
            if len(approvers) < request.category_id.approval_minimum:
                raise UserError(self.env._(
                    "This request type needs %(minimum)s approvals but only %(count)s approver(s) "
                    "are available.",
                    minimum=request.category_id.approval_minimum,
                    count=len(approvers),
                ))
            request.sudo().write({
                'state': 'submitted',
                'approver_ids': [Command.clear()] + [
                    Command.create({'user_id': user.id}) for user in approvers
                ],
            })
            request._notify_approvers()

    def action_cancel(self):
        for request in self:
            if request.state not in ('draft', 'submitted'):
                raise UserError(self.env._("Only draft or submitted requests can be cancelled."))
            request.state = 'cancelled'
            request._clear_activities()

    def action_reset_to_draft(self):
        for request in self:
            if request.state != 'cancelled':
                raise UserError(self.env._("Only cancelled requests can be reset to draft."))
            request.sudo().write({'state': 'draft', 'approver_ids': [Command.clear()]})

    def action_approve(self):
        for request in self:
            request._lock_for_decision()
            line = request._get_current_approver_line()
            line._approve()
            request._clear_activities(users=self.env.user)
            request._evaluate_decision()

    def action_refuse(self):
        for request in self:
            request._lock_for_decision()
            line = request._get_current_approver_line()
            line._refuse()
            request.sudo().write({'state': 'refused'})
            request._clear_activities()
            request._notify_decision()
            request._notify_document()

    def _document(self):
        self.ensure_one()
        if not self.res_model or not self.res_id:
            return None
        if self.res_model not in self.env:
            return None
        document = self.env[self.res_model].sudo().browse(self.res_id).exists()
        return document or None

    def _notify_document(self):
        self.ensure_one()
        document = self._document()
        if document is None or not hasattr(document, '_on_approval_approved'):
            return
        document = document.with_context(approval_bypass=True)
        if self.state == 'approved':
            document._on_approval_approved()
        elif self.state == 'refused':
            document._on_approval_refused()

    def action_open_document(self):
        self.ensure_one()
        if not self.res_model or not self.res_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.res_model,
            'res_id': self.res_id,
            'view_mode': 'form',
        }

    def _lock_for_decision(self):
        self.ensure_one()
        self.env.flush_all()
        self.env.cr.execute('SELECT id FROM approval_request WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()

    def _get_current_approver_line(self):
        self.ensure_one()
        if self.state != 'submitted':
            raise UserError(self.env._("You can only act on a submitted request."))
        line = self.approver_ids.filtered(lambda a: a.user_id == self.env.user)
        if not line:
            raise UserError(self.env._("You are not an approver on this request."))
        return line

    def _evaluate_decision(self):
        self.ensure_one()
        if self.state != 'submitted':
            return
        category = self.category_id
        if category.requires_all:
            satisfied = all(a.status == 'approved' for a in self.approver_ids)
        else:
            approved_count = len(self.approver_ids.filtered(lambda a: a.status == 'approved'))
            satisfied = approved_count >= category.approval_minimum
        if satisfied:
            self.sudo().write({'state': 'approved'})
            self._clear_activities()
            self._notify_decision()
            self._notify_document()

    def _notify_approvers(self):
        self.ensure_one()
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if not activity_type:
            return
        for line in self.approver_ids.filtered(lambda a: a.status == 'pending'):
            self.sudo().activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=line.user_id.id,
                summary=self.env._("Approval requested: %(reference)s", reference=self.reference),
                note=self.env._(
                    "%(owner)s asked for your approval on '%(name)s'.",
                    owner=self.request_owner_id.name,
                    name=self.name,
                ),
            )

    def _clear_activities(self, users=None):
        self.ensure_one()
        domain = [
            ('res_model', '=', 'approval.request'),
            ('res_id', '=', self.id),
        ]
        if users is not None:
            domain.append(('user_id', 'in', users.ids))
        self.env['mail.activity'].sudo().search(domain).unlink()

    def _notify_decision(self):
        self.ensure_one()
        template = self.env.ref('approvals.mail_template_approval_decision', raise_if_not_found=False)
        if template:
            template.sudo().send_mail(self.id, force_send=False)
