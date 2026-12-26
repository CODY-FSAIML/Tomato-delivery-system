# Walkthrough

1. [Start the private runner](../frontend/README.md). Launch interactive demo creates disposable customer, kitchen and rider accounts. No login or JWT copying.
2. Add a dish. Use View bag on small screens. Select a drop-off, create the order and simulate payment. No card or funds are involved.
3. Switch to Restaurant, accept the paid order and mark ready. This refreshes both demo riders and queues real dispatch.
4. Follow the indicated rider. Accept before the backend deadline, then confirm pickup. An expired offer may move to another rider. Refresh GPS if riders have gone stale.
5. Move rider in quarter-route steps. Open Customer tracking and wait for an online ETA. Ask support where the order is. Local mode returns grounded deterministic answers.
6. Return to the assigned rider, confirm delivery and show the final timeline. Open Engineering for observed requests and educational explanations.
7. Restart demo for a new order. Complete your bag before changing roles. Unsubmitted selections are local to the customer view.

The route uses synthetic coordinates. A new session shifts the origin to reduce cross-session matches. The city and kitchens are illustrative. Optional streets contact OpenStreetMap. ETA uses distance, not traffic.
