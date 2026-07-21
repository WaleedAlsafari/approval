{
    'name': "Approvals",
    'version': '19.0.1.0.0',
    'description': "A generic, reusable approval-workflow module for Odoo Community Edition "
                   "(Odoo ships Approvals only in Enterprise). "
                   "Phase 1: fixed approver list per category, parallel approval, veto rejection.",
    'author': "Waleed Alsafari",
    'license': "LGPL-3",
    'category': "Category",
    'depends': [
        'base',
        'mail',
    ],
    'data': [
        'security/approvals_groups.xml',
        'security/approval_roles.xml',
        'security/ir.model.access.csv',
        'security/approvals_security.xml',
        'data/approval_sequence.xml',
        'data/mail_templates.xml',
        'views/approval_category_views.xml',
        'views/approval_request_views.xml',
        'views/approval_menus.xml',
        'report/approval_request_report.xml',
    ],
    'demo': [
        'demo/approval_demo.xml',
    ],
    'maintainer': "Waleed Alsafari",
    'application': True,
    'installable': True,
}
