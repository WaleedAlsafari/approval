from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install', 'approvals')
class TestApprovalSecurity(ApprovalCommon):
    """Access rights and record rules described in the project spec."""

    def test_owner_sees_own_request(self):
        request = self._new_request()
        visible = self.env['approval.request'].with_user(self.requester).search([]).ids
        self.assertIn(request.id, visible)

    def test_outsider_cannot_see_other_requests(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        visible = self.env['approval.request'].with_user(self.outsider).search([]).ids
        self.assertNotIn(request.id, visible, "a user must not see requests they are unrelated to")

    def test_approver_sees_assigned_request(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        visible = self.env['approval.request'].with_user(self.approver_c).search([]).ids
        self.assertIn(request.id, visible)

    def test_manager_sees_everything(self):
        request = self._new_request()
        visible = self.env['approval.request'].with_user(self.manager).search([]).ids
        self.assertIn(request.id, visible)

    def test_only_manager_manages_categories(self):
        with self.assertRaises(AccessError):
            self.env['approval.category'].with_user(self.requester).create({
                'name': "Sneaky",
                'approval_minimum': 1,
                'approver_ids': [(6, 0, [self.approver_a.id])],
            })

    def test_manager_can_create_category(self):
        category = self.env['approval.category'].with_user(self.manager).create({
            'name': "Managed",
            'approval_minimum': 1,
            'approver_ids': [(6, 0, [self.approver_a.id])],
        })
        self.assertTrue(category.id)

    def test_user_cannot_write_approver_lines_directly(self):
        """Approving must go through the action, not by editing the line."""
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        line = request.approver_ids.filtered(lambda a: a.user_id == self.approver_a)
        with self.assertRaises(AccessError):
            line.with_user(self.approver_a).write({'status': 'approved'})
