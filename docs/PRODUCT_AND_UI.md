# DineFlow product and UI decisions

## Confirmed decisions

- Product name: DineFlow.
- Target customers: restaurants and campus cafés.
- Customer order model: full digital ordering; waiter assistance remains available.
- QR model: one QR code per restaurant. The customer enters a table number after opening the link.
- Staff experiences: Manager, Cashier, Waiter and Kitchen.
- Customer access: name plus phone number or email, with OTP verification.
- Kitchen view: separate VEG and NON-VEG order sections.
- Customer menu: VEG and NON-VEG category buttons with category-specific taglines and floating animated food accents.
- Dish details: picture/visual, description, chef note, spice level, aggregate rating, ingredients and allergen note.
- Waiter call: prominent red floating action; notify active on-duty waiters for that restaurant; first waiter to claim owns the request; manager fallback when no waiter is on duty.
- Header: DineFlow logo/name, restaurant name, current role/customer and table context.

## Current UI implementation

The approved DineFlow logo system (`dineflow-logo-icon.png`, `dineflow-banner-light.png`, `dineflow-logo-dark.png`, `dineflow-submark.png`, tagline **`Scan • Explore • Order`**) lives in `frontend/public/`. A Midnight Navy & Champagne Gold splash screen presents the submark, dark wordmark banner, and branding once per session on initial entry, while the customer entry page pairs clean luxury copy with a non-overlapping 3-card culinary photography strip and light brand banner. Real restaurant food photographs are stored locally in `frontend/public/food/` for all 13 initial dishes and can be uploaded/replaced per dish through the Manager/Cashier Food Management studio.

The customer menu organises each active dining period into clean category sections (`BREAKFAST`, `STARTERS`, `MAIN COURSE`, `MEALS`, `BIRYANI`, `BREADS`, `DESSERTS`, `BEVERAGES`) with strict VEG / NON-VEG separation and interactive category filter pills. During testing, the staff login screen provides a show/hide password toggle and a testing credentials box for all four roles (to be tightened before production).

The current visual system is Midnight Navy `#17243B`, Champagne Gold `#D4B779`, Pearl Ivory `#F7F3EB`, Charcoal `#292D35`, and Muted Plum `#765A69`. VEG and NON-VEG cards feature photographic previews and subtle floating food visuals. Button hover/press states, page transitions, skeleton loading states, image hover zoom, a pulsing red waiter-call control, dish/cart/orders/bill modals, and responsive layouts are included. Reduced-motion preferences are respected.

## Smart time-based menus & draft workflow

- Four configurable dining periods default to `Asia/Kolkata`: Breakfast (`06:00–11:00`), Lunch (`11:00–16:00`, meals only), Evening Snacks (`16:00–19:00`), and Dinner (`19:00–23:00`).
- Customer menus refresh automatically across period boundaries without manual reloads, and orders for out-of-stock or out-of-period items are blocked on both frontend and backend.
- The 13 initial dishes seed as `DRAFT` entries without invented prices, ingredients, allergens, or chef descriptions until verified and published by the manager. Missing ingredient/allergen details display `"Information not provided by restaurant."` on the dish detail screen.

The header shows DineFlow branding, the restaurant name, current customer and table context. The category taglines are “Fresh Choices, Full of Flavour.” and “Bold Flavours, Unforgettable Taste.” Selecting a dish displays “Ahh! Good selection 😋”. The final logo and actual menu photographs can be added without changing the API contracts.

## UX behaviour

- Customer signs in via OTP with full name + phone/email first, then enters their table number on the **"Which table are you sitting at?"** screen before browsing VEG/NON-VEG smart menus.
- Customers at one table can join the same active table session and split bills via **Equal**, **By Items**, or **Custom Amounts** calculations, as well as download or print their bill receipt.
- Manager's **Restaurant Profile & Branding** editor updates the Hotel/Restaurant Name and Display Name across all customer screens, staff headers, and future digital invoices while leaving the global **DineFlow** platform identity intact.
- The Call Waiter button remains visible after entry and once a session is active.
- A duplicate pending waiter call from the same customer/table session is reused instead of creating a pile of duplicate requests.
- The waiter cannot claim a request while off duty.
- If all waiters are off duty, manager receives the fallback request.
- Kitchen status updates operate at order-item level, so VEG and NON-VEG items from the same customer order can be prepared independently.

## Implemented customer additions

- Running table bill preview with item lines, subtotal, CGST, SGST and total.
- Equal bill split by a chosen number of diners, with paise-level remainder allocation.
- Dish reviews are displayed in the dish detail panel. A signed-in customer can submit one verified review for an ordered item; the API checks order ownership before accepting it.
- Manager can configure CGST/SGST rates in the manager workspace. Seeded 2.5% + 2.5% rates are explicitly marked as demo values and must be replaced with the restaurant's verified tax treatment before live invoicing.

The user may provide the final logo and detailed screen-by-screen visual references later. Replace the current logo placeholder when supplied.
