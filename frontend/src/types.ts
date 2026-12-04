export type AuthUser = {
  name: string
  role: string
  restaurant_id?: number | null
}

export type Restaurant = {
  id: number
  name: string
  slug: string
  logo_url?: string | null
  tagline?: string | null
}

export type MenuItem = {
  id: number
  category_id: number
  name: string
  description: string
  chef_description: string
  food_type: 'VEG' | 'NON_VEG'
  price_paise: number
  spice_level: number
  ingredients: string[]
  allergens: string[]
  image_url?: string | null
  average_rating: number
  review_count: number
  is_available: boolean
}

export type MenuCategory = {
  id: number
  name: string
  food_type: string
  display_order: number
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
  item_name: string
  quantity: number
  unit_price_paise: number
  line_total_paise: number
  status: string
}

export type BillSummary = {
  session_id: number
  restaurant_id: number
  table_number: string
  currency: string
  items: BillLine[]
  subtotal_paise: number
  cgst_rate_bps: number
  sgst_rate_bps: number
  cgst_paise: number
  sgst_paise: number
  total_paise: number
  tax_label: string
  is_demo_tax_config: boolean
  orders_count: number
}

export type StaffMe = {
  id: number
  name: string
  email: string
  role: 'MANAGER' | 'WAITER' | 'KITCHEN'
  restaurant_id: number
  is_on_duty: boolean
}

export type ManagerOverview = {
  active_tables: number
  open_orders: number
  pending_service_requests: number
  on_duty_waiters: number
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
  role: 'MANAGER' | 'WAITER' | 'KITCHEN'
  is_active: boolean
  is_on_duty: boolean
}

export type ManagerMenuCategory = MenuCategory & {
  is_active: boolean
}

export type ManagerMenuItem = {
  id: number
  category_id: number
  name: string
  food_type: 'VEG' | 'NON_VEG'
  price_paise: number
  spice_level: number
  is_available: boolean
  description: string
  image_url?: string | null
}

export type ManagerMenuResponse = {
  categories: ManagerMenuCategory[]
  items: ManagerMenuItem[]
}

export type TaxConfig = {
  cgst_rate_bps: number
  sgst_rate_bps: number
  tax_label: string
  is_demo: boolean
  cgst_rate_percent?: string
  sgst_rate_percent?: string
}
