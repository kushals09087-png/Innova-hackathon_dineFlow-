export type AuthUser = {
  name: string
  role: string
  restaurant_id?: number | null
}

export type Restaurant = {
  id: number
  name: string
  display_name?: string
  slug: string
  logo_url?: string | null
  tagline?: string | null
  timezone: string
  hide_unavailable_items?: boolean
}

export type MealPeriodKey = 'BREAKFAST' | 'LUNCH' | 'EVENING_SNACKS' | 'DINNER'

export type MealPeriodConfig = {
  id: number
  period_key: MealPeriodKey
  label: string
  heading: string
  tagline: string
  start_time: string
  end_time: string
  start_minute: number
  end_minute: number
  display_order: number
  is_active: boolean
}

export type MenuAvailabilityStatus = 'AVAILABLE' | 'OUT_OF_STOCK' | 'INACTIVE' | 'DRAFT'
export type MenuFoodType = 'VEG' | 'NON_VEG' | 'UNVERIFIED'

export type MenuItemVariant = {
  id: number
  label: string
  price_paise: number | null
  is_default: boolean
  is_available: boolean
  display_order: number
}

export type MenuItem = {
  id: number
  category_id: number
  slug?: string
  name: string
  description: string
  chef_description: string
  food_type: MenuFoodType
  price_paise: number | null
  spice_level: number | null
  spice_profile?: string
  is_chef_signature?: boolean
  ingredients: string[]
  allergens: string[]
  image_url?: string | null
  average_rating: number
  review_count: number
  availability_status: MenuAvailabilityStatus
  is_available: boolean
  dietary_verified: boolean
  ingredients_verified: boolean
  meal_periods: MealPeriodKey[]
  is_all_day: boolean
  variants?: MenuItemVariant[]
}

export type MenuCategory = {
  id: number
  name: string
  food_type: string
  display_order: number
}

export type MenuResponse = {
  timezone: string
  current_time_iso: string
  active_period: MealPeriodConfig | null
  next_period: MealPeriodConfig | null
  seconds_until_change: number
  is_transition?: boolean
  transition_message?: string | null
  hide_unavailable_items?: boolean
  allergy_note?: string
  periods: MealPeriodConfig[]
  categories: MenuCategory[]
  items: MenuItem[]
}

export type DiningSession = {
  id: number
  restaurant_id: number
  table_id: number
  table_number: string
  status: string
  created_at: string
}

export type ServiceRequest = {
  id: number
  table_number: string
  request_type: string
  note: string
  status: string
  assigned_waiter?: string | null
  created_at: string
}

export type OrderItem = {
  id: number
  menu_item_id: number
  variant_id?: number | null
  variant_label?: string
  item_name: string
  food_type: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
  note: string
  status: string
}

export type StaffOrder = {
  id: number
  table_number: string
  status: string
  total_paise: number
  customer_note: string
  created_at: string
  items: OrderItem[]
}

export type CustomerOrder = StaffOrder & {
  updated_at?: string
}

export type DishReview = {
  id: number
  reviewer_name: string
  rating: number
  spice_feedback: number | null
  comment: string
  is_verified: boolean
  created_at: string
}

export type BillLine = {
  order_id: number
  item_id?: number
  menu_item_id?: number
  variant_id?: number | null
  variant_label?: string
  item_name: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
  status: string
}

export type BillSummary = {
  session_id: number
  restaurant_id: number
  restaurant_name?: string
  restaurant_display_name?: string
  table_number: string
  currency: string
  items: BillLine[]
  subtotal_paise: number
  discount_paise?: number
  additional_charge_paise?: number
  cgst_rate_bps: number
  sgst_rate_bps: number
  cgst_paise: number
  sgst_paise: number
  tax_inclusive?: boolean
  total_paise: number
  tax_label: string
  is_demo_tax_config: boolean
  orders_count: number
  invoices?: {
    id: number
    invoice_number: string
    payment_status: string
    total_paise: number
  }[]
}

export type StaffMe = {
  id: number
  name: string
  email: string
  role: 'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN'
  restaurant_id: number
  restaurant_name?: string
  restaurant_display_name?: string
  hide_unavailable_items?: boolean
  is_on_duty: boolean
}

export type ManagerOverview = {
  active_tables: number
  open_orders: number
  pending_service_requests: number
  on_duty_waiters: number
  pending_menu_requests?: number
}

export type ManagerTable = {
  id: number
  table_number: string
  capacity: number
  is_active: boolean
  has_open_session: boolean
}

export type ManagerStaffMember = {
  id: number
  name: string
  email: string
  role: 'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN'
  is_active: boolean
  is_on_duty: boolean
}

export type ManagerMenuCategory = MenuCategory & {
  is_active: boolean
}

export type ManagerMenuItem = MenuItem & {
  is_archived: boolean
  archived_at?: string | null
  updated_at?: string | null
}

export type StaffKitchenMenuItem = {
  id: number
  category_name: string
  name: string
  food_type: MenuFoodType
  availability_status: MenuAvailabilityStatus
  is_available: boolean
  image_url: string | null
  meal_periods: MealPeriodKey[]
}

export type MenuAvailabilityAlert = {
  id: number
  menu_item_id: number
  item_name: string
  item_food_type: MenuFoodType
  item_availability_status: string
  requested_by_name: string
  requested_by_role: string
  kitchen_section: 'VEG' | 'NON_VEG' | 'ALL'
  request_type: 'MARK_UNAVAILABLE' | 'REQUEST_REMOVAL'
  reason: string
  note: string
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  reviewed_by_name?: string | null
  review_note: string
  created_at: string
  reviewed_at?: string | null
}

export type MenuAuditLogEntry = {
  id: number
  entity_type?: string
  menu_item_id?: number | null
  item_name: string
  actor_name: string
  actor_role: string
  action: string
  details: string
  created_at: string
}

export type RestaurantProfile = {
  id: number
  name: string
  display_name: string
  slug: string
  tagline?: string | null
  timezone: string
  hide_unavailable_items?: boolean
  message?: string
}

export type BillableOrder = {
  id: number
  session_id: number
  table_number: string
  status: string
  total_paise: number
  customer_note: string
  created_at: string
  is_billed: boolean
  invoice_id: number | null
  invoice_number: string | null
  invoice_payment_status: string | null
  items: OrderItem[]
}

export type InvoiceItem = {
  id: number
  order_id: number
  order_item_id: number
  menu_item_id?: number | null
  variant_label?: string
  item_name: string
  food_type: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
}

export type InvoiceSplit = {
  id: number
  payer_label: string
  amount_paise: number
  allocated_item_ids: number[]
  payment_status: 'PENDING' | 'PAID'
  payment_method: string
  paid_at?: string | null
}

export type Invoice = {
  id: number
  invoice_number: string
  session_id?: number | null
  table_number: string
  restaurant_name: string
  restaurant_display_name: string
  order_ids: number[]
  subtotal_paise: number
  discount_paise: number
  discount_label: string
  additional_charge_paise: number
  additional_charge_label: string
  cgst_rate_bps: number
  sgst_rate_bps: number
  cgst_paise: number
  sgst_paise: number
  tax_label: string
  tax_inclusive?: boolean
  total_paise: number
  payment_status: 'PENDING' | 'PARTIAL' | 'PAID' | 'VOID'
  payment_method: string
  split_mode: 'NONE' | 'EQUAL' | 'ITEM' | 'CUSTOM'
  created_by_name: string
  paid_at?: string | null
  created_at: string
  notes: string
  items: InvoiceItem[]
  splits: InvoiceSplit[]
}

export type ManagerReport = {
  total_orders: number
  open_orders: number
  completed_orders: number
  cancelled_orders: number
  gross_order_value_paise: number
  invoices_count: number
  paid_revenue_paise: number
  pending_revenue_paise: number
  total_tax_collected_paise: number
  completed_service_calls: number
  top_dishes: {
    name: string
    food_type: string
    quantity_sold: number
    revenue_paise: number
  }[]
}

export type CustomerReviewFeedItem = {
  id: number
  menu_item_id: number
  dish_name: string
  food_type: string
  reviewer_name: string
  rating: number
  spice_feedback: number | null
  comment: string
  is_verified: boolean
  created_at: string
}

export type ManagerMenuResponse = {
  timezone: string
  current_time_iso: string
  active_period: MealPeriodConfig | null
  periods: MealPeriodConfig[]
  categories: ManagerMenuCategory[]
  items: ManagerMenuItem[]
}

export type MealScheduleResponse = {
  timezone: string
  current_time_iso: string
  active_period: MealPeriodConfig | null
  periods: MealPeriodConfig[]
}

export type TaxConfig = {
  cgst_rate_bps: number
  sgst_rate_bps: number
  tax_inclusive?: boolean
  tax_label: string
  is_demo: boolean
  cgst_rate_percent?: string
  sgst_rate_percent?: string
}
