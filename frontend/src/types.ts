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
  preparation_method?: string
  speciality?: string
  accompaniments?: string[]
  serving_information?: string
  nutrition_information?: string
  portion_options?: string[]
  description_version?: number
  info_audit_status?: string
  audit_notes?: string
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
  accepted_at?: string | null
  in_progress_at?: string | null
  completed_at?: string | null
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
  delivered_by_waiter_id?: number | null
  delivered_by_waiter?: string | null
  accepted_at?: string | null
  preparing_at?: string | null
  ready_at?: string | null
  completed_at?: string | null
}

export type OnDutyWaiter = {
  id: number
  name: string
  email: string
  is_on_duty: boolean
  is_self: boolean
}

export type StaffTableSession = {
  id: number
  table_number: string
  seating_capacity: number
  has_open_session: boolean
  open_session_id: number | null
  unsettled_orders: number
  open_requests: number
}

export type StaffOrder = {
  id: number
  table_number: string
  status: string
  total_paise: number
  customer_note: string
  created_at: string
  updated_at?: string | null
  accepted_at?: string | null
  preparing_at?: string | null
  ready_at?: string | null
  served_at?: string | null
  completed_at?: string | null
  cancelled_at?: string | null
  items: OrderItem[]
}

export type CustomerOrder = StaffOrder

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

export type PulseReport = {
  range: 'today' | '7d' | '30d' | 'custom'
  period_filter: string
  start_date: string
  end_date: string
  timezone: string
  has_sufficient_data: boolean
  empty_message: string | null
  sales_overview: {
    total_orders: number
    completed_orders_count: number
    cancelled_orders_count: number
    gross_order_value_paise: number
    paid_invoice_revenue_paise: number
    pending_invoice_revenue_paise: number
    average_order_value_paise: number | null
    daily_trend: {
      date: string
      label: string
      orders_count: number
      completed_orders: number
      gross_order_value_paise: number
      paid_revenue_paise: number
    }[]
    veg_vs_non_veg: {
      veg_items: number
      non_veg_items: number
      veg_revenue_paise: number
      non_veg_revenue_paise: number
    }
  }
  food_performance: {
    top_ordered_dishes: {
      menu_item_id: number
      name: string
      food_type: string
      category_name: string
      quantity_sold: number
      revenue_paise: number
      average_rating: number | null
      review_count: number
    }[]
    highest_rated_dishes: {
      menu_item_id: number
      name: string
      food_type: string
      category_name: string
      average_rating: number
      review_count: number
    }[]
    low_rated_feedback_dishes: {
      menu_item_id: number
      name: string
      food_type: string
      category_name: string
      average_rating: number
      review_count: number
    }[]
    frequently_unavailable_dishes: {
      menu_item_id: number
      name: string
      food_type: string
      current_status: string
      unavailable_events: number
    }[]
    category_breakdown: {
      category_name: string
      quantity_sold: number
      revenue_paise: number
    }[]
  }
  operations: {
    avg_kitchen_prep_seconds: number | null
    prep_sample_size: number
    avg_waiter_response_seconds: number | null
    waiter_response_sample_size: number
    service_requests_total: number
    service_requests_pending: number
    service_requests_completed: number
    service_requests_by_type: {
      request_type: string
      label: string
      count: number
    }[]
    order_status_breakdown: Record<string, number>
  }
  customer_experience: {
    verified_reviews_count: number
    average_rating: number | null
    review_participation_percent: number | null
    rating_distribution: {
      stars: number
      count: number
    }[]
    recent_verified_reviews: {
      id: number
      dish_name: string
      food_type: string
      reviewer_name: string
      rating: number
      spice_feedback: number | null
      comment: string
      created_at: string
    }[]
  }
  time_based_insights: {
    periods: {
      period_key: string
      label: string
      start_time: string
      end_time: string
      orders_count: number
      completed_orders_count: number
      gross_revenue_paise: number
      service_requests_count: number
      share_percent: number
    }[]
    busiest_period: {
      period_key: string
      label: string
      orders_count: number
      gross_revenue_paise: number
    } | null
    hourly_distribution: {
      hour: number
      label: string
      orders_count: number
      gross_revenue_paise: number
    }[]
  }
}

export type StandardVoiceProfileId = 'INDIAN_MALE' | 'INDIAN_FEMALE' | 'US_MALE' | 'US_FEMALE'

export type VoiceProfile = {
  id: StandardVoiceProfileId | string
  label: string
  accent_group?: 'INDIAN' | 'US' | string
  gender: string
  available?: boolean
  disabled_reason?: string | null
  provider?: string
  locale?: string
  quality_note?: string
}

export type LanguageCapability = {
  code: string
  ui_code: string
  bcp47: string
  name_en: string
  native_name: string
  is_english?: boolean
  is_constitutional_indian: boolean
  supported_scripts: string[]
  interface_status: 'FULL' | 'PARTIAL' | string
  stt: {
    cloud_provider_active: boolean
    provider: string
    browser_fallback_possible: boolean
    supports_mixed_english: boolean
  }
  tts: {
    cloud_provider_active: boolean
    provider: string
    browser_fallback_possible: boolean
    voices: VoiceProfile[]
  }
  pronunciation_verification_status: string
  support_tier: string
  known_limitations: string[]
  notes: string
}

export type VoiceCapabilitiesResponse = {
  stt_provider_configured: string
  tts_provider_configured: string
  cloud_speech_active: boolean
  standard_voice_profiles?: VoiceProfile[]
  total_languages: number
  constitutional_indian_languages_count: number
  auto_detect_supported: boolean
  languages: LanguageCapability[]
}

export type CustomerVoicePreferences = {
  system_language?: string
  voice_language?: string
  voice_profile?: StandardVoiceProfileId | string
  ui_language: string
  voice_search_language: string
  narration_language: string
  narration_voice: StandardVoiceProfileId | string
  voice_auto_switched?: boolean
  switch_notice?: string | null
  updated_at?: string | null
}

export type MultilingualSearchMatch = {
  item: MenuItem
  category_name: string
  relevance_score: number
  match_reason: string
}

export type MultilingualSearchResponse = {
  query: string
  lang: string
  normalized_tokens: string[]
  total_matches: number
  matches: MultilingualSearchMatch[]
}

export type DishNarrationResponse = {
  restaurant_id?: number
  menu_item_id: number
  variant_id?: number | null
  variant_label?: string
  description_version?: number
  dish_name: string
  language_code: string
  language_name: string
  bcp47: string
  voice_profile: StandardVoiceProfileId | string
  voice_auto_switched?: boolean
  voice_switch_notice?: string | null
  transcript: string
  content_hash: string
  tts_mode: 'cloud_audio' | 'browser_matching_voice' | 'transcript_only'
  tts_provider: string
  audio_url: string | null
  voices: VoiceProfile[]
  pronunciation_verification_status: string
  uses_fallback_framing: boolean
  quality_notice: string | null
}

export type VoicePreviewResponse = {
  language_code: string
  language_name: string
  bcp47: string
  voice_profile: StandardVoiceProfileId | string
  voice_auto_switched: boolean
  voice_switch_notice: string | null
  transcript: string
  tts_mode: 'cloud_audio' | 'transcript_only'
  tts_provider: string
  audio_url: string | null
  quality_notice: string | null
}
