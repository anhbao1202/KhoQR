---
name: khoqr-database-migration
description: Upgrade existing SQLite warehouses without losing data. Use when working on this workflow in KhoQR.
---

# khoqr-database-migration

Use SQLite online backup before additive init_db. Run quick_check and foreign_key_check on a temporary copy, compare original rows, run twice and preserve media. Keep backups outside version control.
