/* Presentation helpers only: forms, destinations and server actions stay intact. */
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.querySelector('.sidebar');
  const toggle = document.querySelector('.menu-toggle');
  const close = document.querySelector('.sidebar-close');
  const backdrop = document.querySelector('.sidebar-backdrop');
  const mobile = window.matchMedia('(max-width: 960px)');
  function setNavigation(open) {
    document.body.classList.toggle('nav-open', open);
    toggle?.setAttribute('aria-expanded', String(open));
    if (sidebar) sidebar.inert = mobile.matches && !open;
    if (open) close?.focus();
  }
  toggle?.addEventListener('click', () => setNavigation(!document.body.classList.contains('nav-open')));
  close?.addEventListener('click', () => { setNavigation(false); toggle?.focus(); });
  backdrop?.addEventListener('click', () => { setNavigation(false); toggle?.focus(); });
  document.addEventListener('keydown', event => {
    if (!document.body.classList.contains('nav-open')) return;
    if (event.key === 'Escape') { setNavigation(false); toggle?.focus(); }
    if (event.key === 'Tab') {
      const items = [...sidebar.querySelectorAll('a, button')].filter(el => el.getClientRects().length);
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  });
  mobile.addEventListener('change', () => setNavigation(false));
  setNavigation(false);
  const currentPath = location.pathname.replace(/\/$/, '').replace('/super-admin/dashboard', '/super-admin');
  const navigation = [...(sidebar?.querySelectorAll('.nav-item') || [])];
  navigation.forEach(link => {
    const target = new URL(link.href).pathname.replace(/\/$/, '');
    link.classList.toggle('active', currentPath === target || (target !== '/super-admin' && currentPath.startsWith(target + '/')));
  });
  const active = sidebar?.querySelector('.nav-item.active');
  if (active) { active.setAttribute('aria-current', 'page'); active.scrollIntoView({block: 'nearest'}); }
  document.querySelectorAll('.content-container table').forEach(table => {
    const parent = table.parentElement;
    if (getComputedStyle(parent).overflowX === 'auto' || parent.classList.contains('table-container')) return;
    const wrap = document.createElement('div');
    wrap.className = 'admin-table-scroll';
    wrap.style.overflowX = 'auto';
    table.before(wrap); wrap.append(table);
  });
  document.querySelectorAll('.content-container label, .login-box label').forEach((label, index) => {
    if (label.htmlFor || label.querySelector('input, select, textarea')) return;
    const field = label.parentElement.querySelector('input:not([type=hidden]), select, textarea');
    if (field) { if (!field.id) field.id = `admin-field-${index}`; label.htmlFor = field.id; }
  });
  document.querySelectorAll('a.btn, button').forEach(control => {
    if (!control.textContent.trim() && !control.getAttribute('aria-label')) {
      const icon = control.querySelector('i');
      const names = {'fa-pen-to-square':'Edit', 'fa-pen':'Edit', 'fa-trash':'Delete', 'fa-eye':'View', 'fa-xmark':'Close', 'fa-check':'Confirm'};
      const match = Object.keys(names).find(name => icon?.classList.contains(name));
      if (match) { control.setAttribute('aria-label', names[match]); control.title ||= names[match]; }
    }
  });
});
