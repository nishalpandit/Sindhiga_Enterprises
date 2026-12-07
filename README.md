# Sindhiga Enterprises — React + Django development delivery

**Status: implementation source delivered; runtime and production acceptance BLOCKED.**
This is an isolated, data-free development copy of the supplied project. It is not a production-ready release. No original archive or production environment was modified. Do not connect it to a production database.

## Included

- React 19 + TypeScript, Vite, Tailwind, React Router, Axios and TanStack Query. A 270px sidebar, burgundy accent and existing typography/design direction. Exactly four dashboard KPI cards. The app uses live Django responses; no fixture records are shipped as production data.
- 36 canonical page routes and 61 scoped API URL patterns (including auth). Most API adapters use the existing Django page handlers with explicit JSON field selection, not embedded HTML or an iframe. The guarded assignment adapters reuse the dedicated existing JSON handlers.
- Six approved modules. 30 approved legacy HTML templates retained for fallback; the 38 Not Approved/Verify templates are removed from this development copy.
- No archived SQLite database, old media, default admin credentials, virtual environment, npm installation, or built assets. Historical schema migrations and shared dependencies remain intact.
- `docs/IMPLEMENTATION_MANIFEST.md`: exact route and removal inventory.
- `docs/VERIFICATION.md`: actual check results, module acceptance requirements and blockers.

## Local setup (Windows PowerShell)

Use Python 3.12+ and Node 20.19+ or Node 22+, with access to the Python/npm registries. These are suggested local tool versions, not a tested dependency matrix. Extract this ZIP into a NEW folder; do not merge it into a production checkout.

From the directory containing `manage.py`:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools\verify_scope.py
.\.venv\Scripts\python.exe tools\verify_routes.py
.\.venv\Scripts\python.exe tools\init_dev.py
```

The initializer refuses to overwrite an existing database, runs Django checks and migrations against the explicitly local SQLite settings, and asks you to create an administrator with role ADMIN. Enter `CREATE` when prompted. Choose your own username and password. It does not import the archive's records, call `seed_cms`, or populate sample business data. If initialization fails after creating the local database, inspect the error rather than deleting any database automatically. A fresh extraction provides a new empty setup target.

If you need to create an admin after successful migrations, use `python manage.py create_dev_admin` (local development only). This avoids the default CUSTOMER role on an ordinary superuser creation.

On Linux/macOS, use `python3 -m venv .venv`, then `.venv/bin/python` instead of the PowerShell executable. Keep the remaining arguments the same.

### Run the two applications

Terminal 1, project root:

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Terminal 2:

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173/super-admin/login for the React panel. The Vite local proxy forwards `/api` and `/media` to Django. Use the local superuser you created. The retained Django panel is available separately at http://127.0.0.1:8000/super-admin/login/.

Both servers are development-only, bound to loopback. Do not expose Django DEBUG or Vite to the internet. Use the same host spelling (127.0.0.1) throughout to avoid cookie confusion.

### Tests and production build (after dependencies install)

From project root:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test myapp.tests_react_admin
.\.venv\Scripts\python.exe manage.py test
cd frontend
npm run build
```

Django's tests create a separate test database; synthetic records in tests are not business records. Never run the test suite using production settings or credentials. A successful build should create `frontend/dist/`. There is no dependency lockfile yet because dependency resolution failed in the delivery environment; after a validated installation, retain the generated lockfile and establish pinned, tested Python dependency versions before release.

## Production deployment / rollback — not authorized or certified yet

Use a separate staging host first, and a reviewed production settings module with DEBUG=False, a securely injected DJANGO_SECRET_KEY, explicit allowed hosts and trusted origins, HTTPS-only secure cookies, verified proxy headers, approved database configuration and private document access. The shipped settings module is intentionally local and must not be used for production. Existing mobile API authentication/security and payment verification require review. Never run the local initializer against production or import this development database into it.

For staging, serve the compiled React `dist` on a dedicated admin preview host with SPA history fallback for `/super-admin/*` and the Vite asset directory. Proxy `/api/*` and `/media/*` to the Django server on the same origin; forward the host and scheme correctly. Do not configure a public static alias for KYC, delivery-license or identity documents. Retain the old Django panel on its existing host and routes; avoid replacing its `/super-admin/` routes with the React SPA until acceptance. Do not expose the preview to real data or enable financial operations before the outstanding decisions are resolved.

Record the reviewed source/build revision, dependency locks, migration state, tests and deployment configuration. Before any eventual production cutover, take and verify a database/media backup and define a rollback to the previously accepted deployment. Switching traffic back to the retained Django frontend is the intended UI rollback; database rollback must be planned independently if future schema changes are made. This delivery introduces no new migration files. Production deployment is not performed.

## Important limits

Runtime validation could not run because Django and npm packages are unavailable and the package registries cannot be resolved. There is no created/migrated development database or successful build bundled, and no verified browser screenshots. The source is an implementation candidate, not a certified working application. Financial mutations (refunds, return rejection, commission changes, payout actions and cancellation settlement) intentionally remain disabled in React while their rules conflict. Initial/rejected provider dispatch, packed-order delivery dispatch and return approval use source-supported transitions with guards; full external-client compatibility and end-to-end testing remain pending. See `docs/VERIFICATION.md` for remaining blockers. Legacy routes and shared backend models are not a financial security boundary; the old Django and mobile handlers retain their existing behavior and require further review before deployment.
