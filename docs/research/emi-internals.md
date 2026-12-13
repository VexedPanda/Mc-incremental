# EMI internals the Prestige mod depends on

The Prestige mod's EMI integration (`client/emi` in `mc-incremental-prestige`, PR
[#47](https://github.com/VexedPanda/mc-incremental-prestige/pull/47)) makes EMI's recipe tree and craftables sidebar
count learned resources while ProjectE's transmutation screen is open. It works by registering an `EmiRecipeHandler`
for `PEContainerTypes.TRANSMUTATION_CONTAINER`. That relies on how EMI resolves handlers and inventories, and part of
it is internal, not EMI API. Re-check this note whenever the Pack bumps EMI.

- **Source:** https://github.com/emilyploszaj/emi
- **Pinned version:** EMI `1.1.24+1.21.1` for NeoForge (`pack/mods/emi.pw.toml`, jar
  `emi-1.1.24+1.21.1+neoforge.jar`). Matching tag: [`1.1.24+1.21.1`](https://github.com/emilyploszaj/emi/tree/1.1.24%2B1.21.1)
  (commit `322171e`); the 1.21 line is developed on branch `1.21`. Common code lives in `xplat/`.

Line numbers below are at that tag.

## Handler lookup: `handlers` versus `extraHandlers`

[`EmiRecipeFiller`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/registry/EmiRecipeFiller.java) (internal, `dev.emi.emi.registry`) keeps two sources:

- `handlers` (line 42): a `Map<MenuType, List<EmiRecipeHandler>>` filled by `EmiRegistry.addRecipeHandler`, in
  registration order. This is where the Prestige mod's handler goes, and it is the only entry for the transmutation
  menu.
- `extraHandlers` (line 43): one `BiFunction<menu, recipe, handler>` fallback. EMI's JEI compatibility layer (JEMI)
  sets it to `JemiPlugin::getRecipeHandler` ([`JemiPlugin`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/jemi/JemiPlugin.java) line 206, lookup at line 409),
  which wraps the JEI recipe-transfer handler for the menu and the recipe's category in a fresh `JemiRecipeHandler`.
  Crafting Transmutation Tablet only registered a JEI transfer handler (`CraftingTabletRecipeTransferHandler`), so it
  was reachable only here, and the Prestige mod's handler used to read `extraHandlers` directly to find it and pass
  fills to it. **The Pack no longer ships Crafting Transmutation Tablet or JEI** (so JEMI is inactive), and the
  Prestige mod no longer reads `extraHandlers`; the notes on delegating to it are history, kept in case a JEI-only
  integration returns.

`JemiRecipeHandler.getInventory` returns an empty inventory, which doesn't matter: JEMI handlers are never consulted for
inventory, only for filling.

## Which handlers cover which screens now

- **ProjectE's own transmutation table and Tablet** (`PEContainerTypes.TRANSMUTATION_CONTAINER`): the Prestige mod's
  handler only. It covers ProjectE's screen and nothing else.
- **TransTable Overhaul's Transmutation Crafting Table and Portable Transmutation Crafting Table**
  (`com.transtableoverhaul.crafting.TransmutationCraftingMenu`): TTO Tweaks registers its own native EMI handler
  (`com.berke.projectettotweaks.emi.TransmutationCraftingEmiHandler`, from `TtoTweaksEmiPlugin`) for the Overhaul's
  crafting menu, so recipe fill there goes through `handlers`, not JEMI. The Overhaul also ships a JEI transfer handler
  (`integration/jei`), unused without JEI. The Prestige mod doesn't register a handler for this menu.

## `getAllHandlers` falls back to `CoercedRecipeHandler`

`getAllHandlers(screen)` (line 74) returns `handlers.get(menuType)` if the menu type has an entry. Otherwise it looks
for a vanilla `ResultSlot` (Yarn: `CraftingResultSlot`) with a non-empty crafting grid and returns a single
`CoercedRecipeHandler` around it (line 90), or an empty list. Before the Prestige mod's handler existed, the tablet's
3×3 grid got a coerced handler this way: inventory came from the player's slots, and craftables were judged on those.

`getFirstValidHandler` (line 99) takes the first handler from `getAllHandlers` that `supportsRecipe`. If there is
none, or it is a `CoercedRecipeHandler` outside the player inventory screen, it uses `extraHandlers` instead. That is
why filling went through Crafting Transmutation Tablet's JEI handler, and why the Prestige mod's handler had to
delegate `craft` to it while the Pack shipped that mod. `performFill` (line 116) then calls `getInventory`, `canCraft` and
`craft` on the chosen handler.

## The first handler decides inventory and craftables

In [`EmiPlayerInventory`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/api/recipe/EmiPlayerInventory.java):

- `of(player)` (line 80) returns `getAllHandlers(screen).get(0).getInventory(screen)` when the list isn't empty;
  only with no handler does it build the plain player inventory. Only the first handler counts.
- `getPredicate()` (line 105), behind `getCraftables()` (line 123): for each recipe it asks the first handler that
  `supportsRecipe` for `canCraft`. Unsupported recipes are never craftable, and `extraHandlers` isn't consulted.
  That's why a handler that supported nothing emptied the craftables sidebar.
- `getCraftables()` gathers candidate recipes with `getRecipesByInput` for **every key in the inventory**, so with
  learned resources in the inventory its work grows with the Knowledge.
- The constructors add the handled screen's carried stack themselves, so a handler shouldn't add it again.
- `isEqual` (line 196) compares whole inventories. [`EmiScreenManager.updateCraftables`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/screen/EmiScreenManager.java)
  (line 231) re-polls `EmiPlayerInventory.of` every 400 ms, or every 50 ms while the craftables sidebar is visible, and
  recomputes craftables when the inventory changed.

## `EmiApi.getHandledScreen()` sees through EMI's own screens

[`EmiApi.getHandledScreen()`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/api/EmiApi.java) (line 106) returns the current screen if it is a container screen,
else the `old` container screen under a `RecipeScreen` or `BoMScreen` (the recipe tree), else null. So the recipe
tree and recipe screen opened from the transmutation screen still resolve to its handlers. Opened from anywhere else,
they don't, and learned resources don't count.

## The recipe tree copies the whole inventory

[`BoMScreen`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/screen/BoMScreen.java) takes `EmiPlayerInventory.of(player)` (line 114) and
[`TreeCost.calculateProgress`](https://github.com/emilyploszaj/emi/blob/1.1.24%2B1.21.1/xplat/src/main/java/dev/emi/emi/bom/TreeCost.java) (line 28) copies **every** inventory entry into its `remainders`
map (line 33) before walking the tree. Lookups during the walk are by key, but the setup is O(inventory size). The
tree works from this copy, not the inventory map, which is why a lazy inventory that works out learned counts on
demand wouldn't work without patching `TreeCost`. With a large Knowledge, every tree recalculation pays per learned
resource.

## Open questions for later research

- Is the per-poll and per-recalculation cost noticeable with a late-game Knowledge (thousands of resources)? Not
  measured. The handler caches its learned list (rebuilt at most once a second, and only when the balance or
  Knowledge size changes) but can't avoid EMI's own whole-inventory passes above.
- Does a newer EMI expose a public way to reach wrapped JEI handlers, or a per-stack inventory query? Either would
  remove the `extraHandlers` dependency or the whole-inventory build.
- Does TTO Tweaks' handler count learned resources for EMI's recipe tree and craftables in the Overhaul's crafting
  screen, as the Prestige mod's does in ProjectE's? Not checked.
