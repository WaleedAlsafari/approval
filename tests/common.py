from odoo.tests.common import TransactionCase


class ApprovalCommon(TransactionCase):
    """Shared fixtures: one requester, three approvers, one manager, one outsider."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group_user = cls.env.ref('approvals.group_approval_user')
        cls.group_approver = cls.env.ref('approvals.group_approval_approver')
        cls.group_manager = cls.env.ref('approvals.group_approval_manager')

        cls.requester = cls._create_user('requester', cls.group_user)
        cls.outsider = cls._create_user('outsider', cls.group_user)
        cls.approver_a = cls._create_user('approver_a', cls.group_approver)
        cls.approver_b = cls._create_user('approver_b', cls.group_approver)
        cls.approver_c = cls._create_user('approver_c', cls.group_approver)
        cls.manager = cls._create_user('manager', cls.group_manager)

        # 2 approvals out of 3 approvers
        cls.category = cls.env['approval.category'].create({
            'name': "Purchase",
            'approval_minimum': 2,
            'approver_ids': [(6, 0, [cls.approver_a.id, cls.approver_b.id, cls.approver_c.id])],
        })

    @classmethod
    def _create_user(cls, login, group):
        return cls.env['res.users'].create({
            'name': login,
            'login': login,
            'email': '%s@example.com' % login,
            'group_ids': [(6, 0, [group.id])],
        })

    def _new_request(self, category=None, user=None):
        return self.env['approval.request'].with_user(user or self.requester).create({
            'name': "Buy laptops",
            'category_id': (category or self.category).id,
        })
