---
name: khoqr-inventory-forecast
description: Estimate stock coverage using authorized outbound movements.
---

# khoqr-inventory-forecast

Use actual OUT quantities over a rolling UTC window. Exclude transfers, corrections and future movements. Divide current stock by daily demand and round coverage up. Distinguish no demand from zero stock. Report the window, assumptions and lack of data explicitly.
