---
name: khoqr-ai-testing
description: Regression-test KhoQR conversations and permission changes.
---

# khoqr-ai-testing

Use tests/test_chat_matrix.py with the in-memory sandbox. Cover no accents, abbreviations, wrong SKU, follow-ups after revoking grants, forged history, inactive sessions and unavailable inference. Assert protected names are absent from structured data as well as text.
