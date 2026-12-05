"""
Business logic, one module per area. The UI (ui/*.py) only calls these.

Every function that changes data takes `actor` (the logged-in User) so the
change is written to the audit log.
"""
