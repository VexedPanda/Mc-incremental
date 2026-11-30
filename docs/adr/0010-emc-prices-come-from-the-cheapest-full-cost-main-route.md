# EMC prices come from the cheapest full-cost Main route

ADR-0005 made EMC prices the Pack's balance surface but left two loose ends: it kept ProjectE's default values wherever ProjectE has one, and it accepted EMC loops under roughly 100 EMC. Both let prices drift from what things really cost to make, and every such gap is an EMC loop somewhere. We decided that an item's EMC price is what its cheapest Main route costs in full, so that no recipe can create EMC, and that Pins are the exception, held to the same rule.

## The rules

- **Nothing obtainable has an EMC price of 0 except water.**
- **Full cost.** A Route costs its inputs plus machine time plus EU. Machine time costs 4 EMC per second at LV and doubles with each tier; EU has a price per tier.
- **Cheapest Main route.** An item's EMC price is the cheapest of its Main routes at full cost.
- **Byproducts.** A recipe with Byproducts is only held as a whole: its outputs together may not be priced above its cost. Each Byproduct is credited at its own Main-route price, and the main product takes the rest.
- **Packing recipes and Byproduct shares never set a price** when the item has a Main route.
- **Pins** are only for what no Route makes from cheaper things, and a Pin is never above a cheaper Route nor below the item's own Route cost. ProjectE's default values are treated as Pins under the same rule.
- **Big price moves are fine** when they come from a real full-cost Route; they correct a wrong price, they are not regressions.
- **Accepted EMC loops** are only (a) whole-number rounding worth under 9 EMC per craft and (b) gains that exist only when a chanced or rare output is counted at its full value. Every other EMC loop is a bug. Its size (100+ EMC per run first) only sets the order in which loops get fixed, not whether they do.
- **Prestiges per tier are not tuned through pricing.** That is done through Run area size and the resources a Run area holds.

This supersedes ADR-0005's acceptance threshold (smaller leaks accepted) and its "ProjectE defaults wherever ProjectE has one" clause. The rest of ADR-0005 stands. Remaining EMC loops are tracked from #63.

## Considered options

- **Price items at their earliest (early-game) cost.** Rejected: any cheaper Route that unlocks later then becomes an EMC loop, and holding the higher price would need Pins above a cheaper Route.
