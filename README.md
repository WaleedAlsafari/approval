# Approvals (Odoo 19)

A custom-built approval workflow developed using **Odoo 19 Community Edition**, designed to manage internal approval requests including request types, approver rules, parallel approval, veto rejection, company roles, notifications, and reporting.

---

## Project Overview

Odoo provides the Approvals application only in the Enterprise edition. Companies running the Community edition still need internal approvals for purchases, discounts, leave requests, and many other cases.

This project fills that gap. It simulates a real approval process inside Odoo ERP, starting from the request creation, passing through the approvers, and ending with an approved or refused decision.

The module is also built to be reused. Other documents, such as a sale order or a purchase order, can require approval without repeating the same logic.

---

## Key Features

### Request Types

* Create request types that carry their own approval rules
* Define the minimum number of approvals required
* Option to require the approval of every assigned approver
* Archive types that are no longer used

### Approver Selection

* Two ways to choose approvers: a fixed list of users, or a company role
* Approvers are copied onto the request when it is submitted
* Changing a request type later does not affect requests that already exist

### Company Roles

* Roles are set on the user form under Human Resources, as a simple Yes or No
* Available roles: CEO, CFO, General Manager, HR Manager, Finance Manager, Procurement Manager, Department Manager
* Roles do not grant any rights in other applications, they are labels only

### Approval Workflow

* Parallel approval, so all approvers see the request at the same time
* Veto rejection, so one refusal refuses the whole request immediately
* Cancel a request before the decision, and reset a cancelled request to draft
* Automatic reference numbers such as `APR/2026/0001`

### Security

* Three groups: User, Approver, and Administrator
* Users see only their own requests, approvers see what is assigned to them
* The approver check is done inside the business logic, not only in the access rules
* Protection against acting on a closed request and against voting twice

### Notifications

* A to-do activity is created for each approver when the request is submitted
* Activities are removed once the approver answers or the request is decided
* The request owner receives an email when the request is approved or refused

### Reporting

PDF report generated for the approval request. The report shows the request details together with the answer and decision date of every approver, which gives the company a printable record for audit purposes.

---

## Workflow Diagram

Draft → Submitted → Approved or Refused

---

## Technical Architecture

* **Framework:** Odoo 19 Community Edition
* **Language:** Python 3.10
* **Database:** PostgreSQL
* **UI:** XML Views (Form, List, Kanban, Search)
* **Architecture Style:** MVC (Model - View - Controller)

---

## Core Concepts Used

* Odoo ORM (create, write, search, unlink)
* Model relationships:

  * One2many / Many2one / Many2many
* Abstract model as a reusable mixin (`approval.mixin`)
* Model inheritance (`_inherit`)
* Security groups, access rights, and record rules
* Computed fields and constraints
* Chatter, tracking, and scheduled activities (`mail.thread`)
* Report engine (QWeb PDF reports)
* Automated tests (49 tests)

---

## Integrations

* Odoo Mail (`mail.thread`, `mail.activity`) for chatter, activities, and email
* Odoo Users and Groups (`res.users`, `res.groups`) for approvers and company roles
* Sale, Purchase, and Time Off through the `approval.mixin` abstract model

---

## Bridge Modules

Each application connects to this engine through a small, separate bridge module.
The engine itself never depends on those applications, so you install only the
bridges you need.

* [Approvals for Purchase](https://github.com/WaleedAlsafari/approvals_purchase) — approval before confirming a purchase order
* [Approvals for Sales](https://github.com/WaleedAlsafari/approvals_sale) — approval before confirming a sale order
* [Approvals for Time Off](https://github.com/WaleedAlsafari/approvals_hr_holidays) — approval before validating a leave

---

## Installation

```bash
# Clone repository
git clone https://github.com/your-username/approvals.git

# Move to Odoo addons path
cp -r approvals /odoo/custom_addons/

# Install the module
./odoo-bin -c odoo.conf -d <database> -i approvals --stop-after-init

# Upgrade after changing views, security, or data files
./odoo-bin -c odoo.conf -d <database> -u approvals --stop-after-init
```

---

## Module Structure

```
approvals/
├── models/
├── views/
├── report/
├── security/
├── data/
├── demo/
├── i18n/
├── tests/
├── static/
└── __manifest__.py
```

---

## Author

**Waleed Alsafari**
Odoo Developer | Python | ERP Systems

---

## Note

This project is built for educational and portfolio purposes to demonstrate Odoo development skills and ERP system design capabilities.
