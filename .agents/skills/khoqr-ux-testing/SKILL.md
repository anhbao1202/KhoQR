---
name: khoqr-ux-testing
description: Verify KhoQR workflows in offscreen PySide6 and mobile Playwright.
---

# Khoqr Ux Testing

Use a temporary KHOQR_DB_PATH and KHOQR_STORAGE before importing backend.main. Use test accounts only. Run pytest, then QT_QPA_PLATFORM=offscreen with the local Python interpreter. Check 970 and 1366 wide screens, selection after filtering, draft recovery, map hit tests and pending counts. Render the mobile web at 390 and 360 widths, verify history scope, empty states, chat and focus. Test reduced motion. Do not claim actual iPhone camera coverage from browser emulation.
