"""Static route and template integrity checks. No Django installation needed."""
from pathlib import Path
import ast
import re
import json
root=Path(__file__).resolve().parents[1]
app=root/'myapp'
modules={p.stem:ast.parse(p.read_text(encoding='utf-8')) for p in app.glob('*.py')}
definitions={name:{node.name for node in tree.body if isinstance(node,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))} for name,tree in modules.items()}
errors=[]
registered=set()
checks=0
for filename in ('urls','react_admin_urls'):
    tree=modules[filename]
    aliases={}
    for node in tree.body:
        if isinstance(node,ast.ImportFrom) and node.level==1:
            for name in node.names:
                if name.name in definitions:
                    aliases[name.asname or name.name]=name.name
    for node in ast.walk(tree):
        if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Name) or node.func.id not in ('path','re_path','endpoint'):
            continue
        for keyword in node.keywords:
            if keyword.arg=='name' and isinstance(keyword.value,ast.Constant): registered.add(keyword.value.value)
        target=node.args[1] if node.func.id in ('path','re_path') and len(node.args)>1 else node.args[0] if node.args else None
        if isinstance(target,ast.Attribute) and isinstance(target.value,ast.Name) and target.value.id in aliases:
            checks+=1
            module=aliases[target.value.id]
            if target.attr not in definitions[module]: errors.append(f'{filename}: missing {module}.{target.attr}')
refs=0
for template in (root/'templates/superadmin').glob('*.html'):
    for name in re.findall(r"{%\s*url\s+['\"]([^'\"]+)['\"]",template.read_text(encoding='utf-8')):
        refs+=1
        if name not in registered: errors.append(f'{template.name}: missing route {name}')
print(json.dumps({'local_handler_references_checked':checks,'template_url_references_checked':refs,'failures':errors},indent=2))
raise SystemExit(1 if errors else 0)
