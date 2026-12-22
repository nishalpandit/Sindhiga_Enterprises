export type Option = {
    value: string;
    label: string;
};
export type Filter = {
    key: string;
    label: string;
    options?: Option[];
    source?: string;
    type?: 'date';
};
export type Column = {
    key: string;
    label: string;
    kind?: 'money' | 'status' | 'date';
};
export type ListSpec = {
    path: string;
    title: string;
    description: string;
    key: string;
    columns: Column[];
    filters?: Filter[];
    create?: string;
    edit?: boolean;
    detail?: boolean;
    actions?: string[];
    notice?: string;
};
export type Field = {
    name: string;
    label: string;
    type?: 'text' | 'number' | 'textarea' | 'checkbox' | 'select' | 'file' | 'date';
    source?: string;
    sourceKey?: string;
    options?: Option[];
    required?: boolean;
    value?: string | boolean;
    step?: string;
    min?: string;
    multiple?: boolean;
    optional?: boolean;
    chips?: boolean;
};
export type FormSpec = {
    path: string;
    title: string;
    record: string;
    back: string;
    fields: Field[];
};
const c = (key: string, label: string, kind?: Column['kind']): Column => ({ key, label, kind });
const options = (...values: string[]): Option[] => values.map(value => ({ value, label: value.replaceAll('_', ' ') }));
const search: Filter = { key: 'q', label: 'Search' };
const status = (...v: string[]): Filter => ({ key: 'status', label: 'Status', options: options(...v) });
const category: Filter = { key: 'category', label: 'Category', source: 'categories' };
const pay: Filter = { key: 'method', label: 'Payment method', options: options('COD', 'ONLINE') };
const orderStatus = status('PENDING', 'CONFIRMED', 'PACKED', 'ASSIGNED', 'PICKED_UP', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED', 'RETURN_REQUESTED', 'RETURNED');
const bookingStatus = status('pending', 'assigned', 'accepted', 'rejected', 'heading', 'in_progress', 'completed', 'cancelled');
export const lists: ListSpec[] = [
    { path: 'customers', title: 'Customers', description: 'Manage customer accounts and access their existing order and booking history.', key: 'customers', columns: [c('name', 'Customer'), c('email', 'Email'), c('phone', 'Phone'), c('is_active', 'Active', 'status'), c('date_joined', 'Joined', 'date')], filters: [search, status('active', 'blocked')], detail: true, edit: true, actions: ['toggle', 'delete'] },
    { path: 'ecom/categories', title: 'Categories & subcategories', description: '', key: 'categories', columns: [c('name', 'Category'), c('product_count', 'Products'), c('status', 'Status', 'status')], filters: [search, status('active', 'inactive')], create: 'ecom/categories/create', edit: true, actions: ['delete'] },
    { path: 'ecom/products', title: 'Products & inventory', description: 'Manage product information, seller product approvals, prices and stock quantities.', key: 'products', columns: [c('title', 'Product'), c('sku', 'SKU'), c('seller_name', 'Seller'), c('category_name', 'Category'), c('sale_price', 'Price', 'money'), c('stock_quantity', 'Stock'), c('status', 'Status', 'status')], filters: [search, category, { key: 'stock', label: 'Stock', options: options('out', 'low', 'in_stock') }, status('active', 'pending_approval', 'rejected', 'draft', 'out_of_stock')], create: 'ecom/products/create', edit: true, actions: ['stock', 'delete'], notice: 'Seller-submitted products remain in Pending Approval until reviewed and approved by Admin.' },
    { path: 'ecom/orders', title: 'Orders', description: 'Review e-commerce orders and their fulfillment status.', key: 'orders', columns: [c('created_at', 'Date', 'date'), c('order_number', 'Order ID'), c('customer_name', 'Customer'), c('delivery_address_text', 'Address'), c('delivery_partner', 'Delivery Partner'), c('total_amount', 'Amount', 'money'), c('order_status', 'Status', 'status'), c('payment_method', 'Payment Mode')], filters: [search, orderStatus], detail: true },
    { path: 'ecom/coupons', title: 'Coupons & offers', description: 'Maintain the existing coupon and discount configurations.', key: 'coupons', columns: [c('code', 'Code'), c('discount_type', 'Type'), c('discount_value', 'Discount'), c('min_order_amount', 'Minimum', 'money'), c('valid_until', 'Valid until', 'date'), c('is_active', 'Active', 'status')], create: 'ecom/coupons/create', edit: true, actions: ['toggle', 'delete'] },
    { path: 'ecom/returns', title: 'Returns & refunds', description: 'Review existing customer return requests.', key: 'returns', columns: [c('order_number', 'Order'), c('customer', 'Customer'), c('status', 'Status', 'status'), c('refund_amount', 'Refund', 'money'), c('created_at', 'Requested', 'date')] },
    { path: 'services/categories', title: 'Service categories', description: 'Maintain categories for approved home services.', key: 'categories', columns: [c('name', 'Category'), c('service_count', 'Services'), c('status', 'Status', 'status')], create: 'services/categories/create', edit: true, actions: ['toggle', 'delete'] },
    { path: 'services/catalog', title: 'Service listings & pricing', description: 'Maintain fixed-price home services and their existing catalogue information.', key: 'services', columns: [c('title', 'Service'), c('category_name', 'Category'), c('provider', 'Provider'), c('base_price', 'Base price', 'money'), c('duration', 'Duration'), c('status', 'Status', 'status')], filters: [search, category], create: 'services/catalog/create', edit: true, actions: ['toggle', 'delete'] },
    { path: 'services/providers', title: 'Service providers', description: 'Review provider accounts, verify KYC documents, and manage activation status.', key: 'providers', columns: [c('name', 'Provider'), c('phone', 'Phone'), c('email', 'Email'), c('kyc_status', 'KYC status', 'status'), c('is_active', 'Active', 'status')], filters: [search, status('pending', 'approved', 'rejected', 'not_submitted', 'active', 'suspended')], actions: ['verify', 'toggle'] },
    { path: 'services/bookings', title: 'Service bookings', description: 'Review customer bookings and provider assignment status.', key: 'bookings', columns: [c('booking_number', 'Booking'), c('service_title', 'Service'), c('customer', 'Customer'), c('provider', 'Provider'), c('scheduled_date', 'Date', 'date'), c('time_slot', 'Slot'), c('total_amount', 'Amount', 'money'), c('status', 'Status', 'status')], filters: [bookingStatus], notice: 'Pending, rejected, or unaccepted assigned bookings can be assigned or reassigned to active providers. Cancellation and additional eligibility rules remain subject to owner confirmation.' },
    { path: 'services/time-slots', title: 'Time slots', description: 'Manage the existing service booking time slots.', key: 'slots', columns: [c('label', 'Label'), c('start_time', 'Start'), c('end_time', 'End'), c('order', 'Order'), c('is_active', 'Active', 'status')], create: 'services/time-slots/create', edit: true, actions: ['toggle', 'delete'] },
    { path: 'delivery/partners', title: 'Delivery partners', description: 'Review rider profiles, verification and account status.', key: 'partners', columns: [c('name', 'Partner'), c('partner_code', 'Code'), c('phone_number', 'Phone'), c('vehicle_type', 'Vehicle'), c('is_verified', 'Verified', 'status'), c('is_active', 'Active', 'status'), c('current_status', 'Availability', 'status')], filters: [search, status('verified', 'pending', 'suspended')], actions: ['verify', 'toggle'] },
    { path: 'delivery/assignments', title: 'Delivery assignments', description: 'Review packed and awaiting-pickup orders.', key: 'orders', columns: [c('order_number', 'Order'), c('customer_name', 'Customer'), c('delivery_city', 'City'), c('delivery_partner', 'Partner'), c('delivery_assignment_status', 'Assignment', 'status')], notice: 'Dispatch, reassignment, and unassignment are available for packed or awaiting-pickup assigned orders and active, verified riders.' },
    { path: 'delivery/tracking', title: 'Delivery tracking', description: 'Review the status of deliveries across the existing fulfillment stages.', key: 'deliveries', columns: [c('order_number', 'Order'), c('customer_name', 'Customer'), c('delivery_partner', 'Partner'), c('delivery_city', 'City'), c('order_status', 'Status', 'status'), c('payment_status', 'Payment', 'status')] },
    { path: 'payouts', title: 'Provider payouts', description: 'Review provider payout requests and settlement status.', key: 'payouts', columns: [c('id', 'Request'), c('provider', 'Provider'), c('amount', 'Amount', 'money'), c('payout_method', 'Method'), c('status', 'Status', 'status'), c('requested_at', 'Requested', 'date')], filters: [search, status('pending', 'processing', 'completed', 'rejected'), { key: 'method', label: 'Method', options: options('bank', 'upi') }], notice: 'Payout approval and rejection are blocked until wallet accounting rules are reconciled (B05). Delivery payout presentation is excluded pending approval.' },
];
const name: Field = { name: 'name', label: 'Name', required: true };
const active: Field = { name: 'is_active', label: 'Active', type: 'checkbox', value: true };
const image: Field = { name: 'image', label: 'Image', type: 'file' };
const cat: Field = { name: 'category', label: 'Category', type: 'select', source: 'categories', sourceKey: 'category_id', required: true };
export const customerForm: FormSpec = {
    path: 'customers',
    title: 'Customer',
    record: 'customer',
    back: 'customers',
    fields: [
        { name: 'first_name', label: 'First name', required: true },
        { name: 'last_name', label: 'Last name' },
        { name: 'email', label: 'Email' },
        { name: 'phone', label: 'Phone number' },
        { name: 'city', label: 'City' },
        { name: 'state', label: 'State' },
        active,
    ],
};
export const forms: FormSpec[] = [
    { path: 'ecom/categories', title: 'Product category', record: 'category', back: 'ecom/categories', fields: [name, active] },
    { path: 'ecom/subcategories', title: 'Product subcategory', record: 'sub', back: 'ecom/categories', fields: [cat, name, active] },
    {
        path: 'ecom/products',
        title: 'Product',
        record: 'product',
        back: 'ecom/products',
        fields: [
            { name: 'title', label: 'Product title', required: true },
            { name: 'brand', label: 'Brand', optional: true },
            { name: 'sku', label: 'SKU', optional: true },
            cat,
            { name: 'subcategory', label: 'Subcategory', type: 'select', source: 'subcategories', sourceKey: 'subcategory_id' },
            { name: 'price', sourceKey: 'sale_price', label: 'Selling price (₹)', type: 'number', required: true, step: '0.01', min: '0' },
            { name: 'mrp', sourceKey: 'mrp_price', label: 'MRP (₹)', type: 'number', step: '0.01', min: '0' },
            { name: 'stock_quantity', label: 'Stock quantity', type: 'number', required: true, step: '1', min: '0' },
            {
                name: 'unit',
                label: 'Unit',
                type: 'select',
                chips: true,
                options: [
                    { value: '1 Unit', label: '1 Unit' },
                    { value: 'Piece', label: 'Piece' },
                    { value: 'Box', label: 'Box' },
                    { value: 'Pack', label: 'Pack' },
                    { value: 'Set', label: 'Set' },
                    { value: 'Meter', label: 'Meter' },
                    { value: 'Coil', label: 'Coil' },
                    { value: 'Roll', label: 'Roll' },
                    { value: 'Pair', label: 'Pair' },
                ],
                value: '1 Unit',
            },
            { name: 'status', label: 'Publication status', type: 'select', chips: true, options: options('active', 'draft', 'out_of_stock'), value: 'active' },
            { name: 'description', label: 'Description', type: 'textarea' },
            { name: 'main_image', label: 'Main product image', type: 'file', sourceKey: 'image' },
            { name: 'gallery_images', label: 'Gallery images (optional multiple)', type: 'file', multiple: true },
            { name: 'is_featured', label: 'Featured product', type: 'checkbox', value: false },
        ],
    },
    { path: 'ecom/coupons', title: 'Coupon', record: 'coupon', back: 'ecom/coupons', fields: [{ name: 'code', label: 'Coupon code', required: true }, { name: 'discount_type', label: 'Discount type', type: 'select', options: options('percentage', 'fixed'), value: 'percentage' }, { name: 'discount_value', label: 'Discount value', type: 'number', required: true, step: '0.01', min: '0.01' }, { name: 'min_order_value', label: 'Minimum order value (₹)', sourceKey: 'min_order_amount', type: 'number', step: '0.01', min: '0' }, { name: 'valid_to', label: 'Valid until', sourceKey: 'valid_until', type: 'date' }, active] },
    { path: 'services/categories', title: 'Service category', record: 'category', back: 'services/categories', fields: [name, active, image] },
    {
        path: 'services/catalog',
        title: 'Service listing',
        record: 'service',
        back: 'services/catalog',
        fields: [
            { name: 'title', label: 'Service title', required: true },
            cat,
            { name: 'base_price', label: 'Base price (₹)', type: 'number', step: '0.01', min: '0', required: true },
            {
                name: 'duration',
                label: 'Duration',
                type: 'select',
                chips: true,
                options: [
                    { value: '30 mins', label: '30 mins' },
                    { value: '45 mins', label: '45 mins' },
                    { value: '60 mins', label: '60 mins' },
                    { value: '90 mins', label: '90 mins' },
                    { value: '120 mins', label: '120 mins' },
                    { value: '2-3 hours', label: '2-3 hours' },
                ],
                value: '45 mins',
            },
            { name: 'vendor', label: 'Provider', sourceKey: 'vendor_id', type: 'select', source: 'providers' },
            { name: 'status', label: 'Status', type: 'select', chips: true, options: options('active', 'paused', 'draft'), value: 'active' },
            { name: 'gallery_images', label: 'Service images (select one or multiple)', type: 'file', multiple: true },
            { name: 'description', label: 'Description', type: 'textarea' },
            { name: 'tags', label: 'Tags / Keywords', optional: true },
            { name: 'inclusions', label: 'Inclusions (comma or line separated)', type: 'textarea', optional: true },
            { name: 'exclusions', label: 'Exclusions (comma or line separated)', type: 'textarea', optional: true },
        ],
    },
    { path: 'services/time-slots', title: 'Time slot', record: 'slot', back: 'services/time-slots', fields: [{ name: 'label', label: 'Label', required: true }, { name: 'start_time', label: 'Start time (e.g. 09:00 AM)', required: true }, { name: 'end_time', label: 'End time (e.g. 11:00 AM)', required: true }, { name: 'order', label: 'Sort order', type: 'number', step: '1', value: '0', min: '0' }, active] },
];
export const groups = [
    { title: 'Overview', items: [['dashboard', 'Dashboard', 'dashboard']] },
    { title: 'Customer management', items: [['customers', 'Customers', 'customers'], ['services/providers', 'Providers & vendors', 'store'], ['support', 'Support & feedback', 'support'], ['reviews', 'Customer reviews', 'reviews']] },
    { title: 'E-commerce management', items: [['ecom/categories', 'Categories & subcategories', 'categories'], ['ecom/products', 'Products & inventory', 'products'], ['ecom/orders', 'Orders', 'orders'], ['ecom/coupons', 'Coupons & offers', 'coupons'], ['ecom/banners', 'Promotional banners', 'banners'], ['ecom/returns', 'Returns & refunds', 'returns']] },
    { title: 'Service management', items: [['services/categories', 'Service categories', 'categories'], ['services/catalog', 'Service listings & pricing', 'services'], ['services/bookings', 'Service bookings', 'calendar'], ['services/time-slots', 'Time slots', 'clock']] },
    { title: 'Delivery management', items: [['delivery/partners', 'Delivery partners', 'truck'], ['delivery/assignments', 'Delivery assignments', 'assign'], ['delivery/tracking', 'Delivery tracking', 'tracking'], ['pincodes', 'Serviceable pincodes', 'tracking']] },
    { title: 'Payment & reports', items: [['payments', 'Payments', 'wallet'], ['commissions', 'Commissions', 'percent'], ['payouts', 'Provider payouts', 'bank'], ['reports', 'Sales & booking reports', 'reports']] },
];
