# Visual review

| View | Desktop | Mobile | Review |
|---|---|---|---|
| home | [1440](screens/home-1440.jpg) | [390](screens/home-390.jpg) | Kept hero type clear of the photo. Darkened accent and reduced mobile image transfer. |
| customer | [1440](screens/customer-1440.jpg) | [390](screens/customer-390.jpg) | Dish grid and checkout fit narrow screens. Bag moves above the menu. |
| restaurant | [1440](screens/restaurant-1440.jpg) | [390](screens/restaurant-390.jpg) | Cancellation now visually secondary to preparation. |
| rider | [1440](screens/rider-1440.jpg) | [390](screens/rider-390.jpg) | Removed pre-accept order details. Countdown starts at first observation. |
| tracking | [1440](screens/tracking-1440.jpg) | [390](screens/tracking-390.jpg) | Initial capture preceded GPS snapshot. Test now waits for an estimated ETA. Rider label moved below marker. |
| engineering | [1440](screens/engineering-1440.jpg) | [390](screens/engineering-390.jpg) | Log was not keyboard scrollable. Added named focusable region. |

Chrome screenshots at 900px height inspected in successive passes. Initial axe runs flagged contrast and log focus. Repeated scans across the six views in both sizes passed configured WCAG A/AA tags. No page or error-level console events during completed journeys. Width assertions and loaded image checks passed at 360, 390, 768, 1024, 1440 and 1920. These checks do not establish full WCAG conformance.

Review weights used for each view were visual 20, correctness 25, usability 15, responsiveness 10, accessibility 10, performance 10, consistency 5 and demo clarity 5. No composite score assigned without independent usability evidence. Narrow views require scrolling between support and tracking. No route-specific Lighthouse score beyond home.
