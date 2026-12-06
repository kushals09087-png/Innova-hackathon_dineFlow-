export type SupportedLanguage =
  | 'en'
  | 'hi'
  | 'kn'
  | 'ta'
  | 'te'
  | 'ml'
  | 'mr'
  | 'bn'
  | 'gu'
  | 'ur'

export type TranslationDictionary = {
  languageName: string
  nav: {
    youAreDiningAt: string
    currentlyUsing: string
    orders: string
    bill: string
    cart: string
    liveTrack: string
    quickAssist: string
    switchTable: string
    signOut: string
    language: string
    backToCategories: string
    allDishes: string
    searchPlaceholder: string
    staffAccess: string
  }
  categories: {
    vegTitle: string
    vegTagline: string
    vegCta: string
    nonVegTitle: string
    nonVegTagline: string
    nonVegCta: string
    beveragesTitle: string
    beveragesSubtitle: string
    dessertsTitle: string
    dessertsSubtitle: string
    cravingHeading: string
    cravingAccent: string
  }
  dishPassport: {
    badge: string
    subtitle: string
    vegetarian: string
    nonVegetarian: string
    chefSignature: string
    currentlyUnavailable: string
    chooseOption: string
    spiceTitle: string
    spiceLevels: readonly [string, string, string, string, string]
    spiceNotSpecified: string
    chefSays: string
    whatsInside: string
    allergenInfo: string
    noAllergensListed: string
    verifiedReviews: string
    reviewsSubtitle: string
    verifiedOrderBadge: string
    noReviewsYet: string
    rateDish: string
    submitReview: string
    ahhGoodSelection: string
    addToCart: string
    priceTbc: string
    infoNotProvided: string
    preparationMethod?: string
    speciality?: string
    accompanimentsLabel?: string
    servingInfo?: string
    nutritionInfo?: string
    staffConfirm?: string
  }
  liveTrack: {
    eyebrow: string
    title: string
    subtitle: string
    liveConnected: string
    pollingFallback: string
    noOrdersTitle: string
    noOrdersBody: string
    stages: {
      PLACED: string
      ACCEPTED: string
      PREPARING: string
      READY: string
      SERVED: string
      COMPLETED: string
      CANCELLED: string
    }
    orderTotal: string
    dishProgress: string
    stagePending: string
  }
  quickAssist: {
    fabLabel: string
    fabActiveLabel: string
    title: string
    subtitle: string
    notePlaceholder: string
    sendRequest: string
    sending: string
    alreadyActiveNote: string
    activeRequestsTitle: string
    emptyRequests: string
    actions: {
      CALL_WAITER: { label: string; hint: string }
      WATER: { label: string; hint: string }
      EXTRA_PLATES: { label: string; hint: string }
      CUTLERY: { label: string; hint: string }
      BILL: { label: string; hint: string }
      ASK_ABOUT_ORDER: { label: string; hint: string }
      ASK_ABOUT_FOOD: { label: string; hint: string }
    }
    statuses: {
      PENDING: string
      ACCEPTED: string
      IN_PROGRESS: string
      COMPLETED: string
      CANCELLED: string
    }
  }
  voice: {
    settingsButton: string
    settingsTitle: string
    settingsSubtitle: string
    systemLangLabel: string
    systemLangDesc: string
    voiceLangLabel: string
    voiceLangDesc: string
    interfaceLangLabel: string
    voiceSearchLangLabel: string
    narrationLangLabel: string
    preferredVoiceLabel: string
    autoDetect: string
    voiceSearchBtnTitle: string
    listeningLabel: string
    stopListening: string
    micUnsupported: string
    micDenied: string
    listenToDish: string
    play: string
    pause: string
    resume: string
    stop: string
    replay: string
    speed: string
    transcriptToggle: string
    noMatchingVoice: string
    matrixToggle: string
    previewVoice: string
    previewingVoice: string
    savePreferences: string
    savedFeedback: string
  }
  ui: {
    vegShort: string
    nonVegShort: string
    beveragesShort: string
    dessertsShort: string
    tapForDetails: string
    reviewsWord: string
    addToCart: string
    addMore: string
    inCart: string
    cartTitle: string
    cartEmptyTitle: string
    cartEmptySub: string
    placeOrder: string
    placingOrder: string
    billTitle: string
    subtotal: string
    totalPayable: string
    tableLabel: string
    loading: string
    cancel: string
    close: string
    backToMenu: string
  }
}
