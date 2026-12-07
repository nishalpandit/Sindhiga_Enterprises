"""Static verification of the data-free development copy; no Django import."""
from pathlib import Path
import ast, json
root=Path(__file__).resolve().parents[1]
expected=set('base login dashboard customers customer_detail ecom_categories ecom_category_form ecom_subcategory_form ecom_products ecom_product_form ecom_orders ecom_order_detail ecom_coupons ecom_coupon_form ecom_returns service_categories service_category_form service_catalog service_catalog_form service_providers service_bookings service_time_slots service_time_slot_form delivery_partners delivery_assignments delivery_tracking payments commissions payouts reports'.split())
actual={p.stem for p in (root/'templates/superadmin').glob('*.html')}
assert actual==expected, (actual-expected,expected-actual)
assert not (root/'myapp/super_admin_views.py').exists()
assert not (root/'db.sqlite3').exists(), 'This check must run before initializing the fresh database.'
assert not (root/'media').exists(), 'Old uploaded media must not be packaged.'
paths=[]
for f in list((root/'myapp').rglob('*.py'))+list((root/'myproject').rglob('*.py')):
    ast.parse(f.read_text(encoding='utf-8'),filename=str(f))
    if f.name=='react_admin_urls.py':
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='path':
                paths.append(n.args[0].value)
assert len(paths)==len(set(paths))
assert not any(any(word in p for word in ('bid','credit','subscription','cms','dispute','messages')) for p in paths)
assert set(['auth/session/','auth/login/','auth/logout/','dashboard/']).issubset(paths)
print(json.dumps({'approved_templates':len(actual),'scoped_api_paths':len(paths),'database_shipped':False,'old_uploaded_media_shipped':False,'python_ast':'pass','unapproved_portal_paths':'none'},indent=2))
