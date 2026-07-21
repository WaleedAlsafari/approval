from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install', 'approvals')
class TestApprovalFlow(ApprovalCommon):
    """Covers the state machine described in the project spec."""

    def test_reference_from_sequence(self):
        request = self._new_request()
        self.assertNotEqual(request.reference, 'New')
        self.assertTrue(request.reference.startswith('APR/'))

    def test_owner_defaults_to_current_user(self):
        request = self._new_request()
        self.assertEqual(request.request_owner_id, self.requester)
        self.assertEqual(request.state, 'draft')

    def test_submit_snapshots_approvers(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        self.assertEqual(request.state, 'submitted')
        self.assertEqual(len(request.approver_ids), 3)
        self.assertEqual(set(request.approver_ids.mapped('status')), {'pending'})

    def test_snapshot_is_isolated_from_later_category_change(self):
        """Editing the category afterwards must not affect submitted requests."""
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        original = request.approver_ids.mapped('user_id')

        # swap the category onto a different (still valid) set of approvers
        self.category.approver_ids = [(6, 0, [self.approver_a.id, self.manager.id])]

        self.assertEqual(len(request.approver_ids), 3, "existing request must keep its snapshot")
        self.assertEqual(request.approver_ids.mapped('user_id'), original)
        self.assertNotIn(self.manager, request.approver_ids.mapped('user_id'))

    def test_scenario_1_normal_approval(self):
        """2 of 3 approvals reaches the minimum and approves the request."""
        request = self._new_request()
        request.with_user(self.requester).action_submit()

        request.with_user(self.approver_a).action_approve()
        self.assertEqual(request.state, 'submitted', "one approval is below the minimum")

        request.with_user(self.approver_b).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_scenario_2_veto_refusal(self):
        """A single refusal refuses the whole request immediately."""
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.approver_a).action_refuse()
        self.assertEqual(request.state, 'refused')

        # remaining approvers can no longer act
        with self.assertRaises(UserError):
            request.with_user(self.approver_b).action_approve()

    def test_scenario_3_owner_cancels(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.requester).action_cancel()
        self.assertEqual(request.state, 'cancelled')

        with self.assertRaises(UserError):
            request.with_user(self.approver_a).action_approve()

    def test_scenario_4_non_approver_cannot_act(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        with self.assertRaises(UserError):
            request.with_user(self.outsider).action_approve()
        self.assertEqual(request.state, 'submitted')

    def test_scenario_5_no_double_vote(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.approver_a).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.approver_a).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.approver_a).action_refuse()

    def test_requires_all_waits_for_everyone(self):
        category = self.env['approval.category'].create({
            'name': "All required",
            'approval_minimum': 1,
            'requires_all': True,
            'approver_ids': [(6, 0, [self.approver_a.id, self.approver_b.id])],
        })
        request = self._new_request(category=category)
        request.with_user(self.requester).action_submit()

        request.with_user(self.approver_a).action_approve()
        self.assertEqual(request.state, 'submitted', "requires_all must wait for every approver")

        request.with_user(self.approver_b).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_cannot_submit_twice(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        with self.assertRaises(UserError):
            request.with_user(self.requester).action_submit()

    def test_cannot_cancel_after_decision(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.approver_a).action_refuse()
        with self.assertRaises(UserError):
            request.with_user(self.requester).action_cancel()

    def test_reset_to_draft_clears_approvers(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.requester).action_cancel()
        request.with_user(self.requester).action_reset_to_draft()
        self.assertEqual(request.state, 'draft')
        self.assertFalse(request.approver_ids)

    def test_approval_counts(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        self.assertEqual((request.approved_count, request.approver_count), (0, 3))
        request.with_user(self.approver_a).action_approve()
        self.assertEqual(request.approved_count, 1)

    def test_user_status_reflects_current_user(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        self.assertEqual(request.with_user(self.approver_a).user_status, 'pending')
        self.assertEqual(request.with_user(self.outsider).user_status, 'none')
        request.with_user(self.approver_a).action_approve()
        self.assertEqual(request.with_user(self.approver_a).user_status, 'approved')

    def test_decision_date_is_recorded(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        request.with_user(self.approver_a).action_approve()
        line = request.approver_ids.filtered(lambda a: a.user_id == self.approver_a)
        self.assertTrue(line.approval_date, "the decision must be timestamped for auditing")


@tagged('post_install', '-at_install', 'approvals')
class TestApprovalConstraints(ApprovalCommon):

    def test_minimum_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.env['approval.category'].create({
                'name': "Bad",
                'approval_minimum': 0,
                'approver_ids': [(6, 0, [self.approver_a.id])],
            })

    def test_minimum_cannot_exceed_approvers(self):
        """A category that can never be satisfied must be rejected."""
        with self.assertRaises(ValidationError):
            self.env['approval.category'].create({
                'name': "Impossible",
                'approval_minimum': 3,
                'approver_ids': [(6, 0, [self.approver_a.id])],
            })

    def test_category_cannot_be_left_without_approvers(self):
        """The constraint makes an unsatisfiable category impossible in the first place."""
        category = self.env['approval.category'].create({
            'name': "Empty",
            'approval_minimum': 1,
            'approver_ids': [(6, 0, [self.approver_a.id])],
        })
        with self.assertRaises(ValidationError):
            category.approver_ids = [(5, 0, 0)]

    def test_core_fields_frozen_after_submit(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        other = self.env['approval.category'].create({
            'name': "Other",
            'approval_minimum': 1,
            'approver_ids': [(6, 0, [self.approver_a.id])],
        })
        with self.assertRaises(UserError):
            request.with_user(self.requester).write({'category_id': other.id})

    def test_activities_scheduled_and_cleared(self):
        request = self._new_request()
        request.with_user(self.requester).action_submit()
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'approval.request'), ('res_id', '=', request.id),
        ])
        self.assertEqual(len(activities), 3, "each approver gets a to-do activity")

        request.with_user(self.approver_a).action_refuse()
        remaining = self.env['mail.activity'].search([
            ('res_model', '=', 'approval.request'), ('res_id', '=', request.id),
        ])
        self.assertFalse(remaining, "activities are cleared once the request is decided")
