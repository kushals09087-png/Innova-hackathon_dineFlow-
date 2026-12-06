-- DineFlow PostgreSQL schema generated cleanly from SQLAlchemy models.
-- Run against a new PostgreSQL database. Existing deployments should use numbered migrations in database/migrations/.

CREATE TABLE customers (
	id SERIAL NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(255), 
	phone VARCHAR(32), 
	preferred_ui_language VARCHAR(16) NOT NULL DEFAULT 'en-IN', 
	preferred_voice_search_language VARCHAR(16) NOT NULL DEFAULT 'auto', 
	preferred_narration_language VARCHAR(16) NOT NULL DEFAULT 'en-IN', 
	preferred_narration_voice VARCHAR(80) NOT NULL DEFAULT 'INDIAN_FEMALE', 
	preferences_updated_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_customer_contact_required CHECK (email IS NOT NULL OR phone IS NOT NULL)
);
CREATE UNIQUE INDEX ix_customers_email ON customers (email);
CREATE UNIQUE INDEX ix_customers_phone ON customers (phone);

CREATE TABLE guest_preferences (
	id SERIAL NOT NULL, 
	guest_token VARCHAR(64) NOT NULL, 
	restaurant_slug VARCHAR(100) NOT NULL DEFAULT '', 
	preferred_ui_language VARCHAR(16) NOT NULL DEFAULT 'en-IN', 
	preferred_voice_search_language VARCHAR(16) NOT NULL DEFAULT 'auto', 
	preferred_narration_language VARCHAR(16) NOT NULL DEFAULT 'en-IN', 
	preferred_narration_voice VARCHAR(80) NOT NULL DEFAULT 'INDIAN_FEMALE', 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_guest_preferences_guest_token ON guest_preferences (guest_token);

CREATE TABLE otp_challenges (
	id SERIAL NOT NULL, 
	identifier VARCHAR(255) NOT NULL, 
	channel VARCHAR(12) NOT NULL, 
	customer_name VARCHAR(120) NOT NULL, 
	code_hash VARCHAR(128) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	consumed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	attempts INTEGER NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_otp_challenges_identifier ON otp_challenges (identifier);
CREATE INDEX ix_otp_identifier_channel_created ON otp_challenges (identifier, channel, created_at);

CREATE TABLE restaurants (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	display_name VARCHAR(160) NOT NULL, 
	slug VARCHAR(100) NOT NULL, 
	logo_url VARCHAR(500), 
	tagline VARCHAR(240), 
	timezone VARCHAR(64) NOT NULL, 
	hide_unavailable_items BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_restaurants_slug ON restaurants (slug);

CREATE TABLE dining_tables (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	table_number VARCHAR(24) NOT NULL, 
	capacity INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_restaurant_table_number UNIQUE (restaurant_id, table_number), 
	CONSTRAINT ck_table_capacity CHECK (capacity >= 1 AND capacity <= 30), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);
CREATE INDEX ix_dining_tables_restaurant_id ON dining_tables (restaurant_id);

CREATE TABLE meal_period_configs (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	period_key VARCHAR(24) NOT NULL, 
	label VARCHAR(60) NOT NULL, 
	heading VARCHAR(160) NOT NULL, 
	tagline VARCHAR(240) NOT NULL, 
	start_minute INTEGER NOT NULL, 
	end_minute INTEGER NOT NULL, 
	display_order INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_restaurant_meal_period UNIQUE (restaurant_id, period_key), 
	CONSTRAINT ck_meal_period_key CHECK (period_key IN ('BREAKFAST', 'LUNCH', 'EVENING_SNACKS', 'DINNER')), 
	CONSTRAINT ck_meal_period_start CHECK (start_minute >= 0 AND start_minute < 1440), 
	CONSTRAINT ck_meal_period_end CHECK (end_minute >= 1 AND end_minute <= 1440), 
	CONSTRAINT ck_meal_period_distinct_bounds CHECK (start_minute != end_minute), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);
CREATE INDEX ix_meal_period_configs_restaurant_id ON meal_period_configs (restaurant_id);

CREATE TABLE menu_categories (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	food_type VARCHAR(10) NOT NULL, 
	display_order INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_category_food_type CHECK (food_type IN ('VEG', 'NON_VEG', 'BOTH')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);
CREATE INDEX ix_menu_cat_rest_active_order ON menu_categories (restaurant_id, is_active, display_order);
CREATE INDEX ix_menu_categories_restaurant_id ON menu_categories (restaurant_id);
CREATE UNIQUE INDEX uq_menu_cat_rest_lower_name ON menu_categories (restaurant_id, lower(name));

CREATE TABLE restaurant_tax_configs (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	cgst_rate_bps INTEGER NOT NULL, 
	sgst_rate_bps INTEGER NOT NULL, 
	tax_inclusive BOOLEAN NOT NULL, 
	tax_label VARCHAR(80) NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_tax_cgst_range CHECK (cgst_rate_bps >= 0 AND cgst_rate_bps <= 2800), 
	CONSTRAINT ck_tax_sgst_range CHECK (sgst_rate_bps >= 0 AND sgst_rate_bps <= 2800), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_restaurant_tax_configs_restaurant_id ON restaurant_tax_configs (restaurant_id);

CREATE TABLE staff_users (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	role VARCHAR(20) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	is_on_duty BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_staff_role CHECK (role IN ('MANAGER', 'CASHIER', 'WAITER', 'KITCHEN')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_staff_users_email ON staff_users (email);
CREATE INDEX ix_staff_users_restaurant_id ON staff_users (restaurant_id);
CREATE INDEX ix_staff_waiter_duty ON staff_users (restaurant_id, role, is_on_duty, is_active);

CREATE TABLE dining_sessions (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	table_id INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	closed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_dining_session_status CHECK (status IN ('OPEN', 'CLOSED')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(table_id) REFERENCES dining_tables (id) ON DELETE RESTRICT
);
CREATE INDEX ix_dining_sessions_restaurant_id ON dining_sessions (restaurant_id);
CREATE INDEX ix_dining_sessions_status ON dining_sessions (status);
CREATE INDEX ix_dining_sessions_table_id ON dining_sessions (table_id);
CREATE UNIQUE INDEX uq_one_open_session_per_table ON dining_sessions (restaurant_id, table_id) WHERE status = 'OPEN';

CREATE TABLE menu_items (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	category_id INTEGER NOT NULL, 
	slug VARCHAR(160) NOT NULL, 
	name VARCHAR(140) NOT NULL, 
	description TEXT NOT NULL, 
	chef_description TEXT NOT NULL, 
	food_type VARCHAR(16) NOT NULL, 
	price_paise INTEGER, 
	spice_level INTEGER, 
	spice_profile VARCHAR(64) NOT NULL, 
	is_chef_signature BOOLEAN NOT NULL, 
	ingredients TEXT NOT NULL, 
	allergens TEXT NOT NULL, 
	preparation_method TEXT NOT NULL, 
	speciality TEXT NOT NULL, 
	accompaniments TEXT NOT NULL, 
	serving_information TEXT NOT NULL, 
	nutrition_information TEXT NOT NULL, 
	description_version INTEGER NOT NULL, 
	info_audit_status VARCHAR(40) NOT NULL, 
	audit_notes TEXT NOT NULL, 
	image_url VARCHAR(500), 
	average_rating INTEGER NOT NULL, 
	review_count INTEGER NOT NULL, 
	availability_status VARCHAR(20) NOT NULL, 
	is_available BOOLEAN NOT NULL, 
	is_archived BOOLEAN NOT NULL, 
	archived_at TIMESTAMP WITH TIME ZONE, 
	archived_by_staff_id INTEGER, 
	dietary_verified BOOLEAN NOT NULL, 
	ingredients_verified BOOLEAN NOT NULL, 
	meal_periods TEXT NOT NULL, 
	is_all_day BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_menu_price_nonnegative CHECK (price_paise IS NULL OR price_paise >= 0), 
	CONSTRAINT ck_menu_spice_level CHECK (spice_level IS NULL OR (spice_level >= 0 AND spice_level <= 5)), 
	CONSTRAINT ck_menu_food_type CHECK (food_type IN ('VEG', 'NON_VEG', 'UNVERIFIED')), 
	CONSTRAINT ck_menu_availability_status CHECK (availability_status IN ('AVAILABLE', 'OUT_OF_STOCK', 'INACTIVE', 'DRAFT')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES menu_categories (id) ON DELETE RESTRICT, 
	FOREIGN KEY(archived_by_staff_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_menu_items_availability_status ON menu_items (availability_status);
CREATE INDEX ix_menu_items_category_id ON menu_items (category_id);
CREATE INDEX ix_menu_items_is_archived ON menu_items (is_archived);
CREATE INDEX ix_menu_items_restaurant_id ON menu_items (restaurant_id);
CREATE INDEX ix_menu_items_restaurant_status_archived ON menu_items (restaurant_id, availability_status, is_archived);
CREATE INDEX ix_menu_items_slug ON menu_items (slug);
CREATE UNIQUE INDEX uq_menu_item_restaurant_slug ON menu_items (restaurant_id, slug) WHERE slug != '';

CREATE TABLE customer_orders (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	table_id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	customer_id INTEGER NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	total_paise INTEGER NOT NULL, 
	customer_note TEXT NOT NULL, 
	idempotency_key VARCHAR(64), 
	request_fingerprint VARCHAR(64), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	accepted_at TIMESTAMP WITH TIME ZONE, 
	preparing_at TIMESTAMP WITH TIME ZONE, 
	ready_at TIMESTAMP WITH TIME ZONE, 
	served_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	cancelled_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_total_nonnegative CHECK (total_paise >= 0), 
	CONSTRAINT ck_order_status CHECK (status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'SERVED', 'COMPLETED', 'CANCELLED')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(table_id) REFERENCES dining_tables (id) ON DELETE RESTRICT, 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE RESTRICT, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT
);
CREATE INDEX ix_customer_orders_customer_id ON customer_orders (customer_id);
CREATE INDEX ix_customer_orders_restaurant_id ON customer_orders (restaurant_id);
CREATE INDEX ix_customer_orders_session_id ON customer_orders (session_id);
CREATE INDEX ix_customer_orders_status ON customer_orders (status);
CREATE INDEX ix_customer_orders_table_id ON customer_orders (table_id);
CREATE INDEX ix_orders_cust_rest_created ON customer_orders (customer_id, restaurant_id, created_at);
CREATE INDEX ix_orders_restaurant_created ON customer_orders (restaurant_id, created_at);
CREATE INDEX ix_orders_restaurant_status_created ON customer_orders (restaurant_id, status, created_at);
CREATE INDEX ix_orders_session_created ON customer_orders (session_id, created_at);
CREATE UNIQUE INDEX uq_order_customer_idempotency ON customer_orders (customer_id, idempotency_key) WHERE idempotency_key IS NOT NULL;

CREATE TABLE invoices (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	session_id INTEGER, 
	invoice_number VARCHAR(40) NOT NULL, 
	table_number VARCHAR(24) NOT NULL, 
	restaurant_name_snapshot VARCHAR(160) NOT NULL, 
	restaurant_display_name_snapshot VARCHAR(160) NOT NULL, 
	order_ids_json TEXT NOT NULL, 
	subtotal_paise INTEGER NOT NULL, 
	discount_paise INTEGER NOT NULL, 
	discount_label VARCHAR(120) NOT NULL, 
	additional_charge_paise INTEGER NOT NULL, 
	additional_charge_label VARCHAR(120) NOT NULL, 
	cgst_rate_bps INTEGER NOT NULL, 
	sgst_rate_bps INTEGER NOT NULL, 
	cgst_paise INTEGER NOT NULL, 
	sgst_paise INTEGER NOT NULL, 
	tax_label VARCHAR(80) NOT NULL, 
	tax_inclusive_snapshot BOOLEAN NOT NULL, 
	total_paise INTEGER NOT NULL, 
	payment_status VARCHAR(16) NOT NULL, 
	payment_method VARCHAR(24) NOT NULL, 
	split_mode VARCHAR(16) NOT NULL, 
	created_by_staff_id INTEGER, 
	created_by_name VARCHAR(120) NOT NULL, 
	paid_by_staff_id INTEGER, 
	paid_at TIMESTAMP WITH TIME ZONE, 
	notes TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_restaurant_invoice_number UNIQUE (restaurant_id, invoice_number), 
	CONSTRAINT ck_invoice_subtotal_nonneg CHECK (subtotal_paise >= 0), 
	CONSTRAINT ck_invoice_discount_nonneg CHECK (discount_paise >= 0), 
	CONSTRAINT ck_invoice_charge_nonneg CHECK (additional_charge_paise >= 0), 
	CONSTRAINT ck_invoice_total_nonneg CHECK (total_paise >= 0), 
	CONSTRAINT ck_invoice_payment_status CHECK (payment_status IN ('PENDING', 'PARTIAL', 'PAID', 'VOID')), 
	CONSTRAINT ck_invoice_payment_method CHECK (payment_method IN ('UNPAID', 'CASH', 'CARD', 'UPI', 'SPLIT')), 
	CONSTRAINT ck_invoice_split_mode CHECK (split_mode IN ('NONE', 'EQUAL', 'ITEM', 'CUSTOM')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE SET NULL, 
	FOREIGN KEY(created_by_staff_id) REFERENCES staff_users (id) ON DELETE SET NULL, 
	FOREIGN KEY(paid_by_staff_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_invoices_created_at ON invoices (created_at);
CREATE INDEX ix_invoices_payment_status ON invoices (payment_status);
CREATE INDEX ix_invoices_rest_status_created ON invoices (restaurant_id, payment_status, created_at);
CREATE INDEX ix_invoices_restaurant_created ON invoices (restaurant_id, created_at);
CREATE INDEX ix_invoices_restaurant_id ON invoices (restaurant_id);
CREATE INDEX ix_invoices_session_created ON invoices (session_id, created_at);
CREATE INDEX ix_invoices_session_id ON invoices (session_id);
CREATE INDEX ix_invoices_table_number ON invoices (table_number);

CREATE TABLE menu_audit_logs (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	entity_type VARCHAR(24) NOT NULL, 
	menu_item_id INTEGER, 
	item_name VARCHAR(140) NOT NULL, 
	actor_staff_id INTEGER, 
	actor_name VARCHAR(120) NOT NULL, 
	actor_role VARCHAR(20) NOT NULL, 
	action VARCHAR(48) NOT NULL, 
	details TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE SET NULL, 
	FOREIGN KEY(actor_staff_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_menu_audit_logs_action ON menu_audit_logs (action);
CREATE INDEX ix_menu_audit_logs_actor_staff_id ON menu_audit_logs (actor_staff_id);
CREATE INDEX ix_menu_audit_logs_created_at ON menu_audit_logs (created_at);
CREATE INDEX ix_menu_audit_logs_menu_item_id ON menu_audit_logs (menu_item_id);
CREATE INDEX ix_menu_audit_logs_restaurant_created ON menu_audit_logs (restaurant_id, created_at);
CREATE INDEX ix_menu_audit_logs_restaurant_id ON menu_audit_logs (restaurant_id);

CREATE TABLE menu_availability_requests (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	menu_item_id INTEGER NOT NULL, 
	requested_by_staff_id INTEGER NOT NULL, 
	reviewed_by_staff_id INTEGER, 
	kitchen_section VARCHAR(16) NOT NULL, 
	request_type VARCHAR(24) NOT NULL, 
	reason VARCHAR(140) NOT NULL, 
	note TEXT NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	review_note TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_menu_req_type CHECK (request_type IN ('MARK_UNAVAILABLE', 'REQUEST_REMOVAL')), 
	CONSTRAINT ck_menu_req_status CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')), 
	CONSTRAINT ck_menu_req_section CHECK (kitchen_section IN ('VEG', 'NON_VEG', 'ALL')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(requested_by_staff_id) REFERENCES staff_users (id) ON DELETE CASCADE, 
	FOREIGN KEY(reviewed_by_staff_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_menu_availability_requests_created_at ON menu_availability_requests (created_at);
CREATE INDEX ix_menu_availability_requests_menu_item_id ON menu_availability_requests (menu_item_id);
CREATE INDEX ix_menu_availability_requests_requested_by_staff_id ON menu_availability_requests (requested_by_staff_id);
CREATE INDEX ix_menu_availability_requests_restaurant_id ON menu_availability_requests (restaurant_id);
CREATE INDEX ix_menu_availability_requests_status ON menu_availability_requests (status);
CREATE INDEX ix_menu_requests_restaurant_status ON menu_availability_requests (restaurant_id, status, created_at);

CREATE TABLE menu_item_variants (
	id SERIAL NOT NULL, 
	menu_item_id INTEGER NOT NULL, 
	label VARCHAR(80) NOT NULL, 
	price_paise INTEGER, 
	is_default BOOLEAN NOT NULL, 
	is_available BOOLEAN NOT NULL, 
	display_order INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_menu_item_variant_label UNIQUE (menu_item_id, label), 
	CONSTRAINT ck_variant_price_nonnegative CHECK (price_paise IS NULL OR price_paise >= 0), 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE CASCADE
);
CREATE INDEX ix_menu_item_variants_menu_item_id ON menu_item_variants (menu_item_id);

CREATE TABLE service_requests (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	table_id INTEGER NOT NULL, 
	session_id INTEGER NOT NULL, 
	customer_id INTEGER NOT NULL, 
	request_type VARCHAR(30) NOT NULL, 
	note VARCHAR(500) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	assigned_waiter_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	accepted_at TIMESTAMP WITH TIME ZONE, 
	in_progress_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	cancelled_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_service_request_status CHECK (status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')), 
	CONSTRAINT ck_service_request_type CHECK (request_type IN ('CALL_WAITER', 'WATER', 'EXTRA_PLATES', 'CUTLERY', 'BILL', 'ASK_ABOUT_ORDER', 'ASK_ABOUT_FOOD', 'OTHER')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(table_id) REFERENCES dining_tables (id) ON DELETE RESTRICT, 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE RESTRICT, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT, 
	FOREIGN KEY(assigned_waiter_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_requests_restaurant_status ON service_requests (restaurant_id, status);
CREATE INDEX ix_service_req_rest_created ON service_requests (restaurant_id, created_at);
CREATE INDEX ix_service_req_session_cust_created ON service_requests (session_id, customer_id, created_at);
CREATE INDEX ix_service_requests_assigned_waiter_id ON service_requests (assigned_waiter_id);
CREATE INDEX ix_service_requests_customer_id ON service_requests (customer_id);
CREATE INDEX ix_service_requests_restaurant_id ON service_requests (restaurant_id);
CREATE INDEX ix_service_requests_restaurant_status_created ON service_requests (restaurant_id, status, created_at);
CREATE INDEX ix_service_requests_session_id ON service_requests (session_id);
CREATE INDEX ix_service_requests_status ON service_requests (status);
CREATE INDEX ix_service_requests_table_id ON service_requests (table_id);
CREATE UNIQUE INDEX uq_open_service_request ON service_requests (session_id, customer_id, request_type) WHERE status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS');

CREATE TABLE session_participants (
	id SERIAL NOT NULL, 
	session_id INTEGER NOT NULL, 
	customer_id INTEGER NOT NULL, 
	joined_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_session_customer UNIQUE (session_id, customer_id), 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE CASCADE
);
CREATE INDEX ix_session_participants_customer_id ON session_participants (customer_id);
CREATE INDEX ix_session_participants_session_id ON session_participants (session_id);

CREATE TABLE invoice_items (
	id SERIAL NOT NULL, 
	invoice_id INTEGER NOT NULL, 
	order_id INTEGER NOT NULL, 
	order_item_id INTEGER NOT NULL, 
	menu_item_id INTEGER, 
	item_name_snapshot VARCHAR(140) NOT NULL, 
	variant_label_snapshot VARCHAR(80) NOT NULL, 
	food_type VARCHAR(10) NOT NULL, 
	quantity INTEGER NOT NULL, 
	unit_price_paise INTEGER NOT NULL, 
	line_total_paise INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
);
CREATE INDEX ix_invoice_items_invoice_id ON invoice_items (invoice_id);
CREATE INDEX ix_invoice_items_order_id ON invoice_items (order_id);
CREATE INDEX ix_invoice_items_order_item_id ON invoice_items (order_item_id);

CREATE TABLE invoice_splits (
	id SERIAL NOT NULL, 
	invoice_id INTEGER NOT NULL, 
	payer_label VARCHAR(80) NOT NULL, 
	amount_paise INTEGER NOT NULL, 
	allocated_items_json TEXT NOT NULL, 
	payment_status VARCHAR(16) NOT NULL, 
	payment_method VARCHAR(24) NOT NULL, 
	paid_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_invoice_split_nonneg CHECK (amount_paise >= 0), 
	CONSTRAINT ck_invoice_split_status CHECK (payment_status IN ('PENDING', 'PAID')), 
	FOREIGN KEY(invoice_id) REFERENCES invoices (id) ON DELETE CASCADE
);
CREATE INDEX ix_invoice_splits_invoice_id ON invoice_splits (invoice_id);

CREATE TABLE order_items (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	menu_item_id INTEGER NOT NULL, 
	variant_id INTEGER, 
	item_name_snapshot VARCHAR(140) NOT NULL, 
	variant_label_snapshot VARCHAR(80) NOT NULL, 
	food_type VARCHAR(10) NOT NULL, 
	unit_price_paise INTEGER NOT NULL, 
	quantity INTEGER NOT NULL, 
	line_total_paise INTEGER NOT NULL, 
	note VARCHAR(500) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	accepted_at TIMESTAMP WITH TIME ZONE, 
	preparing_at TIMESTAMP WITH TIME ZONE, 
	ready_at TIMESTAMP WITH TIME ZONE, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	cancelled_at TIMESTAMP WITH TIME ZONE, 
	delivered_by_waiter_id INTEGER, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_item_quantity CHECK (quantity >= 1 AND quantity <= 20), 
	CONSTRAINT ck_order_item_prices CHECK (unit_price_paise >= 0 AND line_total_paise >= 0), 
	CONSTRAINT ck_order_item_line_total CHECK (line_total_paise = unit_price_paise * quantity), 
	CONSTRAINT ck_order_item_food_type CHECK (food_type IN ('VEG', 'NON_VEG')), 
	CONSTRAINT ck_order_item_status CHECK (status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'COMPLETED', 'CANCELLED')), 
	FOREIGN KEY(order_id) REFERENCES customer_orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE RESTRICT, 
	FOREIGN KEY(delivered_by_waiter_id) REFERENCES staff_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_order_items_menu_item_id ON order_items (menu_item_id);
CREATE INDEX ix_order_items_order_id ON order_items (order_id);
CREATE INDEX ix_order_items_order_status ON order_items (order_id, status);
CREATE INDEX ix_order_items_status ON order_items (status);

CREATE TABLE food_reviews (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	menu_item_id INTEGER NOT NULL, 
	customer_id INTEGER, 
	order_item_id INTEGER, 
	reviewer_name VARCHAR(120) NOT NULL, 
	rating INTEGER NOT NULL, 
	spice_feedback INTEGER, 
	comment VARCHAR(1200) NOT NULL, 
	is_verified BOOLEAN NOT NULL, 
	is_visible BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_food_review_rating CHECK (rating >= 1 AND rating <= 5), 
	CONSTRAINT ck_food_review_spice CHECK (spice_feedback IS NULL OR (spice_feedback >= 1 AND spice_feedback <= 5)), 
	CONSTRAINT uq_food_review_order_item UNIQUE (order_item_id), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE CASCADE, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE SET NULL, 
	FOREIGN KEY(order_item_id) REFERENCES order_items (id) ON DELETE SET NULL
);
CREATE INDEX ix_food_reviews_customer_id ON food_reviews (customer_id);
CREATE INDEX ix_food_reviews_menu_item_id ON food_reviews (menu_item_id);
CREATE INDEX ix_food_reviews_rest_item_vis_created ON food_reviews (restaurant_id, menu_item_id, is_visible, created_at);
CREATE INDEX ix_food_reviews_restaurant_id ON food_reviews (restaurant_id);

