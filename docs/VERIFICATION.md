# Verification and release status

## Actual tests performed

| Check | Actual result |
|---|---|
| Original ZIP hash | Unchanged across before/after checks |
| Original migration files | 64 preserved, zero byte differences |
| Python AST syntax | All parsed; see `runtime_attempts.json` for file count |
| TypeScript parser | 5 files passed, 0 parse failures |
| Static canonical React route inventory | 36 unique, 0 unapproved route names |
| Scoped API URL pattern inventory | 61 unique |
| Local URL handler references | 383 checked, 0 missing definitions |
| Approved legacy template URL references | 96 checked, 0 missing registered names |
| Old database and media | Absent from delivery |
| Django system check | Attempted, exit 1: Django not installed |
| Django migration dry run | Attempted, exit 1: Django not installed |
| Django runtime integration tests | 17 test methods authored; 0 executed, 0 passed, 0 assertion failures; test command exited before loading Django |
| TypeScript strict type check | Attempted by `npm run build`; unsuccessful due to missing packages/types; not certified |
| Vite production build | Not generated; npm build command failed at dependency/type-check stage |
| Browser, responsive rendering and screenshots | Not performed. No generated UI mockup or fake screenshot supplied |
| Fresh database initialization | Setup script provided; migration execution not possible here |

The Python package installation returned `No matching distribution found for Django`. A direct npm registry request could not resolve `registry.npmjs.org`; a PyPI request timed out resolving its host. npm installation did not complete. These are environment blockers, not passing test results. Diagnostic excerpts and static-check JSON outputs accompany this document. The supplied source should be treated as an unverified implementation candidate until the runtime tests and manual acceptance checks pass.

## Module acceptance requirements

| Approved module | Authored functionality | Required runtime verification / known limits |
|---|---|---|
| Authentication and shell | Django session login/logout, CSRF token acquisition and rotation on login, protected React routes, responsive sidebar, session-only superuser API guard, no cached admin responses | Test fresh login, failed credentials, CSRF rejection, logout, expired session, role restrictions, refresh/deep links, private media ownership and production proxy. Staff/area ADMIN access is deliberately not enabled pending approved role policy. |
| Dashboard | Exactly four KPI cards with real Django-backed context | Compare actual records to source-defined KPI counts, reconcile service payment casing and approved revenue basis. Existing calculation retained; no fabricated metrics. |
| Customers | Search/filter/paginated directory, details/addresses/order and booking history, block/unblock | Test authorized visibility, customer-only scope, data persistence and customer app access after blocking. |
| E-commerce | Categories/subcategories, product forms, stock updates, order details/packing, coupon management, return listing/approval | Validate create/edit/delete, image uploads, related-record deletion, availability, stock integrity, concurrent checkout, order state transitions, coupon effect and return approval with real data. Product `draft` is the declared unpublished status. Order cancellation, return rejection and refunds remain blocked. Automatic stock/status reconciliation and payment verification remain unresolved. |
| Services | Service categories, fixed-price home-service listings, provider activation, booking listing/guarded provider assignment, time-slot management | Test provider candidate selection, rejected booking reassignment, mobile receipt and response, pricing/slot behavior and persistence. The older customer service-catalog API groups services through subcategories; category-direct listings must be verified against the real mobile contract. No new service-subcategory UI was invented. Cancellation and settlement remain blocked in React. |
| Delivery | Partner listing/verification/activation, guarded dispatch of unassigned packed orders, delivery tracking including ASSIGNED and PICKED_UP | Confirm mobile feed acceptance/rejection, pickup/delivery status, candidate eligibility and OTP behavior. No new GPS or tracking features. Existing delivery settlement must be verified; no new fee rule chosen. |
| Payments & Reports | Read payment records, read commission configuration, read provider payout requests, date-filtered reports and CSV export | Verify complete payment data, accounting totals, approved filters, CSV contents and authorization. Existing payment page caps each section at 25 records; financial reconciliation and contract review remain required. Commission and payout mutations remain blocked. |

Tests are in `myapp/tests_react_admin.py`. They cover source-supported preview behavior and guard failures; they are not complete end-to-end coverage of the entire platform. No production transactions were invoked.

## Specific decisions and remaining blockers

1. **Owner financial rules:** refund destination and order/return rejection effects; gross/net revenue and payment status; provider completion percentage, ₹500 fallback and duplicate-credit prevention; GST/commission/flat-fee fields and formulas; payout hold/release/transfer accounting; delivery remuneration and financial idempotency. The PDFs do not settle those conflicts. No replacement values were selected. The React adapter blocks unresolved financial mutations, but the retained old Django and mobile APIs still require review; do not deploy this as a financial security boundary.
2. **Inventory and cancellation:** new publication mapping uses declared `draft` and preserves `out_of_stock` on unchecked edits, without inventing automatic reactivation. Confirm restock/return/cancellation rules and atomic checkout concurrency. Both order and booking cancellation remain disabled in React.
3. **Assignments:** the portal now allows initial or released/rejected dispatch only. Service candidate guard uses the existing active SERVICE_PROVIDER/VENDOR list; delivery candidate guard uses active verified delivery partner accounts and the dedicated JSON endpoint's `ASSIGNED`/`PENDING` state. No automatic geography, online, category, schedule, fee or reassignment override rule was invented. Owner confirmation and mobile acceptance tests are still required for additional eligibility and concurrency rules.
4. **Authentication and privacy:** superuser-only preview is intentionally narrower than the old global staff/ADMIN policy. Confirm global/area restrictions before broadening. The new KYC and delivery document media guard permits their recorded active owner or active superuser; old mobile clients that retrieve private files without a session or authorization header may need contract-compatible changes. The rest of the legacy API security review, including CSRF-exempt session mutations and state-changing GETs, remains open. Production web server settings must not bypass the media guard.
5. **Legacy dependencies:** bid/credit/subscription interfaces and exclusive handlers are removed; shared models, related fields, historical migration definitions, legacy CMS seed source and mobile or financial dependencies remain where their external consumers are unknown. The new database setup does not populate historical data or CMS seeds. Full removal awaits mobile contracts, worker/cron evidence and dependency verification. The removed legacy custom-job routes may affect clients that still use them; approved workflows must be verified against actual applications before deployment.
6. **Runtime and deployment:** install dependencies, run Django checks and migrations on a new local database, execute the tests, run TypeScript strict checking and the Vite build, perform manual/browser and actual mobile integration testing, then collect genuine screenshots. Dependency versions and lockfiles must be validated. Do not cut over the retained Django frontend or deploy this development settings module.
7. **Branding:** React uses Sindhiga Enterprises based on the approved document name and retains the old panel's burgundy typography/layout direction. Existing legacy panel branding remains as supplied; final brand assets were not independently approved or replaced.

**Release decision: NOT READY FOR PRODUCTION / ACCEPTANCE.** Actual source implementation and static checks are supplied. Runtime testing, unresolved business rules and production deployment remain blocked. The original archive remains available as an untouched recovery reference.
