---
name: khoqr-premium-login
description: Design the KhoQR desktop login and authentication feedback.
---

# khoqr-premium-login

In desktop/main.py keep sign_in single-flight. Use /api/health for availability and leave sign-in available on probe failure. A health check is never proof of authentication. Show errors inline, clear the password after success and exclude credentials from snapshots. Preserve demo labelling.
