from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import ApprovalCommon


@tagged('post_install', '-at_install', 'approvals')
class TestApprovalDocument(ApprovalCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner_model = cls.env['ir.model']._get('res.partner')
        cls.big_partner = cls.env['res.partner'].create({'name': "Big Co", 'color': 9})
        cls.small_partner = cls.env['res.partner'].create({'name': "Small Co", 'color': 1})
        cls.rule = cls.env['approval.category'].create({
            'name': "High priority partner",
            'approval_minimum': 1,
            'approver_ids': [(6, 0, [cls.approver_a.id])],
            'model_id': cls.partner_model.id,
            'domain': "[('color', '>', 5)]",
        })

    def test_available_models_excludes_plain_models(self):
        available = self.env['approval.category']._mixin_models().mapped('model')
        self.assertNotIn('res.partner', available)

    def test_rule_matches_document_over_threshold(self):
        matched = self.env['approval.category']._match_document(self.big_partner)
        self.assertIn(self.rule, matched)

    def test_rule_ignores_document_under_threshold(self):
        matched = self.env['approval.category']._match_document(self.small_partner)
        self.assertNotIn(self.rule, matched)

    def test_rule_ignores_other_models(self):
        matched = self.env['approval.category']._match_document(self.requester)
        self.assertNotIn(self.rule, matched)

    def test_standalone_category_never_matches(self):
        matched = self.env['approval.category']._match_document(self.big_partner)
        self.assertNotIn(self.category, matched)

    def test_invalid_domain_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.env['approval.category'].create({
                'name': "Broken",
                'approval_minimum': 1,
                'approver_ids': [(6, 0, [self.approver_a.id])],
                'model_id': self.partner_model.id,
                'domain': "[('color', '>'",
            })

    def test_request_resolves_its_document(self):
        request = self.env['approval.request'].create({
            'name': "Linked",
            'category_id': self.rule.id,
            'res_model': 'res.partner',
            'res_id': self.big_partner.id,
        })
        self.assertEqual(request._document(), self.big_partner)
        self.assertEqual(request.document_name, self.big_partner.display_name)

    def test_request_without_document_is_standalone(self):
        request = self._new_request()
        self.assertIsNone(request._document())
        self.assertFalse(request.document_name)

    def test_deleted_document_does_not_break_the_request(self):
        partner = self.env['res.partner'].create({'name': "Temp"})
        request = self.env['approval.request'].create({
            'name': "Orphan",
            'category_id': self.rule.id,
            'res_model': 'res.partner',
            'res_id': partner.id,
        })
        partner.unlink()
        request.invalidate_recordset()
        self.assertIsNone(request._document())
        self.assertFalse(request.document_name)

    def test_decision_on_document_without_hook_is_safe(self):
        request = self.env['approval.request'].create({
            'name': "No hook",
            'category_id': self.rule.id,
            'res_model': 'res.partner',
            'res_id': self.big_partner.id,
        })
        request.with_user(self.requester).action_submit()
        request.with_user(self.approver_a).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_open_document_action(self):
        request = self.env['approval.request'].create({
            'name': "Linked",
            'category_id': self.rule.id,
            'res_model': 'res.partner',
            'res_id': self.big_partner.id,
        })
        action = request.action_open_document()
        self.assertEqual(action['res_model'], 'res.partner')
        self.assertEqual(action['res_id'], self.big_partner.id)
