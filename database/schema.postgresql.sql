-- DineFlow PostgreSQL schema generated from SQLAlchemy models. Review before production deployment.

-- Run against a new PostgreSQL database. Existing deployments should use numbered migrations.

CREATE TABLE customers (
	id SERIAL NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	email VARCHAR(255), 
	phone VARCHAR(32), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_customer_contact_required CHECK (email IS NOT NULL OR phone IS NOT NULL)
);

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

CREATE TABLE restaurants (
	id SERIAL NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	slug VARCHAR(100) NOT NULL, 
	logo_url VARCHAR(500), 
	tagline VARCHAR(240), 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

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

CREATE TABLE restaurant_tax_configs (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	cgst_rate_bps INTEGER NOT NULL, 
	sgst_rate_bps INTEGER NOT NULL, 
	tax_label VARCHAR(80) NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_tax_cgst_range CHECK (cgst_rate_bps >= 0 AND cgst_rate_bps <= 2800), 
	CONSTRAINT ck_tax_sgst_range CHECK (sgst_rate_bps >= 0 AND sgst_rate_bps <= 2800), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);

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
	CONSTRAINT ck_staff_role CHECK (role IN ('MANAGER', 'WAITER', 'KITCHEN')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE
);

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

CREATE TABLE menu_items (
	id SERIAL NOT NULL, 
	restaurant_id INTEGER NOT NULL, 
	category_id INTEGER NOT NULL, 
	name VARCHAR(140) NOT NULL, 
	description TEXT NOT NULL, 
	chef_description TEXT NOT NULL, 
	food_type VARCHAR(10) NOT NULL, 
	price_paise INTEGER NOT NULL, 
	spice_level INTEGER NOT NULL, 
	ingredients TEXT NOT NULL, 
	allergens TEXT NOT NULL, 
	image_url VARCHAR(500), 
	average_rating INTEGER NOT NULL, 
	review_count INTEGER NOT NULL, 
	is_available BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_menu_price_nonnegative CHECK (price_paise >= 0), 
	CONSTRAINT ck_menu_spice_level CHECK (spice_level >= 0 AND spice_level <= 5), 
	CONSTRAINT ck_menu_food_type CHECK (food_type IN ('VEG', 'NON_VEG')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES menu_categories (id) ON DELETE RESTRICT
);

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
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_total_nonnegative CHECK (total_paise >= 0), 
	CONSTRAINT ck_order_status CHECK (status IN ('PLACED', 'PREPARING', 'READY', 'SERVED', 'CANCELLED')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(table_id) REFERENCES dining_tables (id) ON DELETE RESTRICT, 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE RESTRICT, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT
);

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
	completed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_service_request_status CHECK (status IN ('PENDING', 'ACCEPTED', 'COMPLETED', 'CANCELLED')), 
	CONSTRAINT ck_service_request_type CHECK (request_type IN ('CALL_WAITER', 'WATER', 'CUTLERY', 'BILL', 'OTHER')), 
	FOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE, 
	FOREIGN KEY(table_id) REFERENCES dining_tables (id) ON DELETE RESTRICT, 
	FOREIGN KEY(session_id) REFERENCES dining_sessions (id) ON DELETE RESTRICT, 
	FOREIGN KEY(customer_id) REFERENCES customers (id) ON DELETE RESTRICT, 
	FOREIGN KEY(assigned_waiter_id) REFERENCES staff_users (id) ON DELETE SET NULL
);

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

CREATE TABLE order_items (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	menu_item_id INTEGER NOT NULL, 
	item_name_snapshot VARCHAR(140) NOT NULL, 
	food_type VARCHAR(10) NOT NULL, 
	unit_price_paise INTEGER NOT NULL, 
	quantity INTEGER NOT NULL, 
	line_total_paise INTEGER NOT NULL, 
	note VARCHAR(500) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_item_quantity CHECK (quantity >= 1 AND quantity <= 20), 
	CONSTRAINT ck_order_item_prices CHECK (unit_price_paise >= 0 AND line_total_paise >= 0), 
	CONSTRAINT ck_order_item_line_total CHECK (line_total_paise = unit_price_paise * quantity), 
	CONSTRAINT ck_order_item_food_type CHECK (food_type IN ('VEG', 'NON_VEG')), 
	CONSTRAINT ck_order_item_status CHECK (status IN ('PLACED', 'PREPARING', 'READY', 'CANCELLED')), 
	FOREIGN KEY(order_id) REFERENCES customer_orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_item_id) REFERENCES menu_items (id) ON DELETE RESTRICT
);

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

CREATE UNIQUE INDEX ix_customers_email ON customers (email);

CREATE UNIQUE INDEX ix_customers_phone ON customers (phone);

CREATE INDEX ix_otp_challenges_identifier ON otp_challenges (identifier);

CREATE UNIQUE INDEX ix_restaurants_slug ON restaurants (slug);

CREATE INDEX ix_dining_tables_restaurant_id ON dining_tables (restaurant_id);

CREATE INDEX ix_menu_categories_restaurant_id ON menu_categories (restaurant_id);

CREATE UNIQUE INDEX ix_restaurant_tax_configs_restaurant_id ON restaurant_tax_configs (restaurant_id);

CREATE INDEX ix_staff_users_restaurant_id ON staff_users (restaurant_id);

CREATE INDEX ix_staff_waiter_duty ON staff_users (restaurant_id, role, is_on_duty, is_active);

CREATE UNIQUE INDEX ix_staff_users_email ON staff_users (email);

CREATE INDEX ix_dining_sessions_table_id ON dining_sessions (table_id);

CREATE UNIQUE INDEX uq_one_open_session_per_table ON dining_sessions (restaurant_id, table_id) WHERE status = 'OPEN';

CREATE INDEX ix_dining_sessions_status ON dining_sessions (status);

CREATE INDEX ix_dining_sessions_restaurant_id ON dining_sessions (restaurant_id);

CREATE INDEX ix_menu_items_category_id ON menu_items (category_id);

CREATE INDEX ix_menu_items_restaurant_id ON menu_items (restaurant_id);

CREATE INDEX ix_customer_orders_session_id ON customer_orders (session_id);

CREATE UNIQUE INDEX uq_order_customer_idempotency ON customer_orders (customer_id, idempotency_key) WHERE idempotency_key IS NOT NULL;

CREATE INDEX ix_customer_orders_restaurant_id ON customer_orders (restaurant_id);

CREATE INDEX ix_customer_orders_status ON customer_orders (status);

CREATE INDEX ix_customer_orders_customer_id ON customer_orders (customer_id);

CREATE INDEX ix_customer_orders_table_id ON customer_orders (table_id);

CREATE INDEX ix_orders_restaurant_status_created ON customer_orders (restaurant_id, status, created_at);

CREATE INDEX ix_orders_restaurant_created ON customer_orders (restaurant_id, created_at);

CREATE INDEX ix_service_requests_table_id ON service_requests (table_id);

CREATE INDEX ix_service_requests_restaurant_status_created ON service_requests (restaurant_id, status, created_at);

CREATE INDEX ix_service_requests_status ON service_requests (status);

CREATE INDEX ix_service_requests_customer_id ON service_requests (customer_id);

CREATE INDEX ix_service_requests_session_id ON service_requests (session_id);

CREATE INDEX ix_requests_restaurant_status ON service_requests (restaurant_id, status);

CREATE UNIQUE INDEX uq_open_service_request ON service_requests (session_id, customer_id, request_type) WHERE status IN ('PENDING', 'ACCEPTED');

CREATE INDEX ix_service_requests_restaurant_id ON service_requests (restaurant_id);

CREATE INDEX ix_service_requests_assigned_waiter_id ON service_requests (assigned_waiter_id);

CREATE INDEX ix_session_participants_customer_id ON session_participants (customer_id);

CREATE INDEX ix_session_participants_session_id ON session_participants (session_id);

CREATE INDEX ix_order_items_order_status ON order_items (order_id, status);

CREATE INDEX ix_order_items_menu_item_id ON order_items (menu_item_id);

CREATE INDEX ix_order_items_status ON order_items (status);

CREATE INDEX ix_order_items_order_id ON order_items (order_id);

CREATE INDEX ix_food_reviews_restaurant_id ON food_reviews (restaurant_id);

CREATE INDEX ix_food_reviews_menu_item_id ON food_reviews (menu_item_id);

CREATE INDEX ix_food_reviews_customer_id ON food_reviews (customer_id);
