from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install', 'approvals')
class TestApprovalRoles(ApprovalCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.role_cfo = cls.env.ref('approvals.group_role_cfo')
        cls.role_gm = cls.env.ref('approvals.group_role_general_manager')
        cls.cfo = cls._create_user('cfo', cls.role_cfo)
        cls.gm = cls._create_user('gm', cls.role_gm)
        cls.role_category = cls.env['approval.category'].create({
            'name': "Capital Expenditure",
            'approval_minimum': 2,
            'approver_type': 'role',
            'role_ids': [(6, 0, [cls.role_cfo.id, cls.role_gm.id])],
        })

    def test_role_holder_is_an_approver(self):
        self.assertIn(self.cfo, self.role_category._resolve_approvers())
        self.assertIn(self.gm, self.role_category._resolve_approvers())

    def test_non_role_holder_is_not_an_approver(self):
        self.assertNotIn(self.approver_a, self.role_category._resolve_approvers())

    def test_submit_snapshots_role_holders(self):
        request = self._new_request(category=self.role_category)
        request.with_user(self.requester).action_submit()
        self.assertEqual(request.approver_ids.mapped('user_id'), self.cfo | self.gm)

    def test_role_approval_reaches_decision(self):
        request = self._new_request(category=self.role_category)
        request.with_user(self.requester).action_submit()
        request.with_user(self.cfo).action_approve()
        self.assertEqual(request.state, 'submitted')
        request.with_user(self.gm).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_role_veto(self):
        request = self._new_request(category=self.role_category)
        request.with_user(self.requester).action_submit()
        request.with_user(self.gm).action_refuse()
        self.assertEqual(request.state, 'refused')

    def test_new_role_holder_joins_future_requests_only(self):
        request = self._new_request(category=self.role_category)
        request.with_user(self.requester).action_submit()
        latecomer = self._create_user('late_cfo', self.role_cfo)

        self.assertNotIn(latecomer, request.approver_ids.mapped('user_id'))

        later = self._new_request(category=self.role_category)
        later.with_user(self.requester).action_submit()
        self.assertIn(latecomer, later.approver_ids.mapped('user_id'))

    def test_role_category_requires_a_role(self):
        with self.assertRaises(ValidationError):
            self.env['approval.category'].create({
                'name': "No role",
                'approval_minimum': 1,
                'approver_type': 'role',
                'role_ids': [(6, 0, [])],
            })

    def test_user_category_requires_users(self):
        with self.assertRaises(ValidationError):
            self.env['approval.category'].create({
                'name': "No user",
                'approval_minimum': 1,
                'approver_type': 'user',
                'approver_ids': [(6, 0, [])],
            })

    def test_submit_blocked_when_role_has_too_few_holders(self):
        category = self.env['approval.category'].create({
            'name': "Board approval",
            'approval_minimum': 2,
            'approver_type': 'role',
            'role_ids': [(6, 0, [self.env.ref('approvals.group_role_ceo').id])],
        })
        self._create_user('only_ceo', self.env.ref('approvals.group_role_ceo'))
        request = self._new_request(category=category)
        with self.assertRaises(UserError):
            request.with_user(self.requester).action_submit()

    def test_role_holder_can_act_without_extra_groups(self):
        request = self._new_request(category=self.role_category)
        request.with_user(self.requester).action_submit()
        visible = self.env['approval.request'].with_user(self.cfo).search([]).ids
        self.assertIn(request.id, visible)

    def test_available_roles_exclude_approval_groups(self):
        available = self.role_category.available_role_ids
        self.assertIn(self.role_cfo, available)
        self.assertNotIn(self.env.ref('approvals.group_approval_manager'), available)
