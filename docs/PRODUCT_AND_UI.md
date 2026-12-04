# DineFlow product and UI decisions

## Confirmed decisions

- Product name: DineFlow.
- Target customers: restaurants and campus cafés.
- Customer order model: full digital ordering; waiter assistance remains available.
- QR model: one QR code per restaurant. The customer enters a table number after opening the link.
- Staff experiences: Manager, Waiter and Kitchen.
- Customer access: name plus phone number or email, with OTP verification.
- Kitchen view: separate VEG and NON-VEG order sections.
- Customer menu: VEG and NON-VEG category buttons with category-specific taglines and floating animated food accents.
- Dish details: picture/visual, description, chef note, spice level, aggregate rating, ingredients and allergen note.
- Waiter call: prominent red floating action; notify active on-duty waiters for that restaurant; first waiter to claim owns the request; manager fallback when no waiter is on duty.
- Header: DineFlow logo/name, restaurant name, current role/customer and table context.

## Current UI implementation

The logo is a replaceable placeholder asset at `frontend/public/dineflow-logo.svg`. Replace this file with the final DineFlow logo when supplied. Food photos are supported through each menu item's `image_url`; the seeded demo menu uses a local visual fallback until real restaurant photographs are configured.

The current visual system is Midnight Navy `#17243B`, Champagne Gold `#D4B779`, Pearl Ivory `#F7F3EB`, Charcoal `#292D35`, and Muted Plum `#765A69`. VEG and NON-VEG cards have distinct restrained accents and animated floating food elements. Button hover/press states, page transitions, a pulsing red waiter-call control, dish/cart modals and responsive layouts are included. Reduced-motion preferences are respected.

The header shows DineFlow branding, the restaurant name, current customer and table context. The category taglines are “Fresh Choices, Full of Flavour.” and “Bold Flavours, Unforgettable Taste.” Selecting a dish displays “Ahh! Good selection 😋”. The final logo and actual menu photographs can be added without changing the API contracts.

## UX behaviour

- Customer must validate table number before OTP is requested.
- OTP verification is required before a customer dining session is opened or joined.
- Customers at one table can join the same active table session.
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
