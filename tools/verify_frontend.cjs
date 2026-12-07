/* Static route and parser checks. This is NOT a TypeScript type check or build.
 * After installing frontend dependencies: node tools/verify_frontend.cjs
 * If TypeScript is installed globally: set NODE_PATH to its npm global root.
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
let ts;
try { ts = require(path.join(__dirname, '..', 'frontend', 'node_modules', 'typescript')); }
catch { ts = require('typescript'); }
const frontend = path.resolve(__dirname, '..', 'frontend');
const files = fs.readdirSync(path.join(frontend, 'src')).filter(f => /\.tsx?$/.test(f)).map(f => path.join(frontend, 'src', f));
files.push(path.join(frontend, 'vite.config.ts'));
const failures = [];
for (const file of files) {
  const source = ts.createSourceFile(file, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true, file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  for (const diag of source.parseDiagnostics) failures.push({file: path.basename(file), message: ts.flattenDiagnosticMessageText(diag.messageText, '\n')});
}
const scope = fs.readFileSync(path.join(frontend, 'src', 'scope.ts'), 'utf8');
const transpiled = ts.transpileModule(scope, {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}}).outputText;
const sandbox = {exports: {}};
vm.runInNewContext(transpiled, sandbox, {timeout: 1000});
const {lists, forms, groups} = sandbox.exports;
const routes = ['login', 'dashboard', ...lists.map(x => x.path), ...forms.flatMap(x => [x.path + '/create', x.path + '/:id/edit']), 'customers/:id', 'ecom/orders/:id', 'payments', 'commissions', 'reports'];
const forbidden = /(?:^|\/)(bids?|credits?|subscriptions?|jobs|cms|settings|disputes?|messages)(?:\/|$)/i;
if (routes.length !== 36 || new Set(routes).size !== 36 || routes.some(r => forbidden.test(r))) failures.push({message: 'Canonical route scope mismatch.'});
const app = fs.readFileSync(path.join(frontend, 'src', 'App.tsx'), 'utf8');
const kpis = [...app.matchAll(/['"](total_customers|total_orders|total_service_bookings|total_revenue)['"]/g)].map(x => x[1]);
if (new Set(kpis).size !== 4) failures.push({message:'Four expected dashboard keys not present.'});
console.log(JSON.stringify({syntax_files:files.length, syntax_errors:failures, canonical_routes:routes.length, unique_routes:new Set(routes).size, navigation_links:groups.reduce((n,g)=>n+g.items.length,0), kpi_keys:[...new Set(kpis)]}, null, 2));
process.exitCode = failures.length ? 1 : 0;
