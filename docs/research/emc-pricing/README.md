# EMC pricing (#55, re-based in #59, #68, #72, #81, #85 and #63)

Generates the Pack's EMC values, `pack/config/ProjectE/custom_emc.json` and
`pack/kubejs/data/mcincremental_prestige/fluid_emc/fluids.json`, so that every obtainable item and fluid but water has
EMC, against the Prestige mod v0.6.0's GT recipe mapper (it splits each recipe's cost across its outputs, counts each
recipe's EU and machine time at rates built into the mod, #71, and derives and publishes every unlisted fluid; since
v0.6.0 it re-checks the split in later passes, so a cheaper route sets a big output's price and gaining recipes no
longer inflate it, #83). The
method and its decisions are in `docs/pocs/poc-1.md` ("How EMC values are made").

**The rule (owner decision on #72): pin only what no recipe can make from cheaper things, and let recipes set
everything else.** Pinned: raw materials (ore products, mob drops and other natural items no recipe creates) at their
rarity price, the late-tier floors, ProjectE's vanilla defaults (and the override where a recipe undercuts one: the
nether star), the explicit fluid values (water, lava, steam, milk, raw oil at its rarity price) and the 0-EMC
Transmutation Tablet; plus the plumbing ProjectE needs to see anything at all (ore blocks and processing forms at
their yield, filled buckets, what the game leaves at 0 from valued inputs, values below 1 EMC). ProjectE takes the
cheapest route by itself, so nothing else is capped: `game_caps.json` and #41's hand-set GT fuels are gone, and so are
the hand pins a recipe derives (steel, wrought iron, GT cobblestone forms, dark concrete, magnesite and magnesia). A
pin is the one value no route lowers (the GT recipe mapper never lowers one), so **#63's R1 holds for pins too**: a
rarity-priced material that a GT recipe makes for less, as its guaranteed first output, is pinned at that recipe's cost
instead (`generate.py`'s `recipe_ceilings()`): its inputs at the game's values plus the recipe's built-in time and EU,
minus its byproducts, per unit, worked out once the units are pinned (gypsum from apatite, itself rarity-priced:
8,192 → 58; rutile from bauxite sludge 2,048 → 174) and before the ores that yield it, so they follow. Routes through the material's own products don't count, nor do late-tier floors or ProjectE's defaults. R1 runs again on the finished model, where a route
that only looked circular shows as independent (salt from sodium and chlorine: sodium has cheaper sources than salt,
4,096 → 105); a ceiling found there is kept and the pass re-run, so the ores follow. A kept ceiling is lowered again
once a route is at least 10% cheaper than it (its inputs fell since), never by the few percent it would creep. Re-runs settle through three more such holds: a decomposition or
joint-route ceiling within 3% of the last run's keeps it (`game_zero.json` `fresh_ceilings`), a decomposition floor within
10% (`decomposition_floors`: the game prices redstone's mercury from redstone itself, by amount), and any pin but a filled
bucket within 2% of the pin the last run wrote.

**Decompositions and joint main routes in R1 (#63, #101, #102, ADR-0010).** Breaking a compound down is a real route to
its elements, held as a whole: since the Prestige mod v0.13.0 a decomposition that would gain splits its cost by amount
(1 item = 1000 mB), and R1 caps a rarity-priced element at its decompositions' plain share, (inputs + EU + time) / units
out, recomputed from each dump (never kept: it doesn't depend on the other outputs' prices, so it can't creep). It never
caps an element below what its own decomposition gives (olivine 4,096 → 59, not basalt's 14: olivine electrolysis gives
iron dust, pinned at ProjectE's 256). So potassium (393 → 55), lithium (286 → 24), aluminium, olivine and
asbestos follow their minerals, and the stale ceilings found from first outputs only are gone. `hand_values.json`'s
`joint_main_routes` names recipes that are the Main route of several (chanced) outputs at once: each named raw material
is capped at its share, by expected amount, of the cost less the other outputs (the light rare earth sludge sift:
neodymium 2,048 → 629, so the mod can price cerium from it, 5,871 → 618; the bauxite sludge centrifuge:
gallium 2,021 and rutile 174 → 277).

**Byproducts pinned at what they decompose into (#102).** An item no Main route makes that the game leaves at 0 (so it is
pinned) is pinned at no less than its decomposition gives when every output of that decomposition is pinned:
platinum sludge residue 790 → 1,160 (5 residue break down into 3 gold dust, at the gold ingot's default, and 2 silicon
dioxide), so breaking it down no longer gains 1,846 a run.

**Rock dusts (#99).** A rock dust is worth its rock, or what its separation gives at full cost when that is more (a
centrifuge recipe consuming it alone that is not a decomposition): netherrack dust 1 → 21, once redstone (7%)
was raised, and netherrack, its rock, follows. Stale `game_zero.json` pins that
the game derives below (#63 groups 1, 4 and 5: sodium nitrite, allyl chloride, PBI, ethylbenzene, tiny blaze dust,
iridium, depleted UF6, reinforced epoxy, olivine rod) are listed in `hand_values.json`'s `left_to_recipes`, which
`generate.py` never pins as the game's zeros again. The PGS separation's secondaries (palladium raw, inert metal
mixture and rarest metal mixture dust) are left to recipes too (#102): pinned at 790 as a share of their only route,
they alone were worth more than it (it gained 6,320 a run); the mod splits it by amount once the residue is paid. The
impure naquadah and naquadria solutions (4,284/B) keep their pins. A raw material is pinned on its dust or gem only: its ingot, plate and block derive from it (#81), and
ProjectE's own metal defaults (tin, lead, silver, ... at multiples of iron) are gone, as the Pack replaces ProjectE's
`metals.json` with its vanilla entries (`pack/kubejs/data/projecte/pe_custom_conversions/metals.json`, which
`emcmodel.py` reads too).

**ProjectE defaults a recipe undercuts (#63).** The Pack also replaces ProjectE's `defaults.json`
(`pack/kubejs/data/projecte/pe_custom_conversions/defaults.json`, read by `emcmodel.py` too) without its values for
gunpowder (GT's mixers make it for about 33), the ender pearl (imploded from ender pearl dust, about 590), the name tag
(the assembler, 154) and blaze rods (4 blaze powder compressed, about 1,660; the old 576 hand pin was set before machine
time counted): a ProjectE default is a pin no recipe lowers, so those recipes gained. Since the Prestige mod v0.11.0,
GT's vanilla dusts (blaze powder, gunpowder, sugar) keep their route instead of being walked down through their small
and tiny dusts. ADR-0010 treats ProjectE's defaults as Pins like any other (#99, #101): redstone and glowstone dust
(64 and 384) were below what their own decomposition yields (their centrifuges gained 5,155 and 703 a run), so the
Pack's `defaults.json` drops their tags and they are ordinary units raised to their decomposition floor at full cost
(its EU and machine time paid, an unlisted output fluid such as mercury at the game's value; redstone 533,
glowstone 1,013), pinned on the vanilla item too; a default kept in `defaults.json` is raised the same way
(amethyst shard 32 → 42, as its electrolysis gives iron dust). The clay ball (16) was above its route from mud (12), so
the Pack drops it too, and macerating a clay block is clay dust's main route (Prestige mod v0.13.0): clay dust 16 → 5. String (12) was above GT's wiremill drawing a polycaprolactam ingot into 32 string (about 9 each; it gained 88
a run), so the Pack drops string and, as 4 string craft into wool, the wool tag (48) too: string 12 → 9, wool 48 → 36,
and what is made from them (bows, carpets, dyed wool) follows.

**Turbine rotors and other outputs with data components (#63).** ProjectE values a GT recipe's exact output stack (a
turbine rotor of each material) and, since the Prestige mod v0.11.0, the plain item at its cheapest such stack, so a
worn rotor (the plain value scaled by its durability) is worth no more than a fresh one. `dump.js` logs each such
stack's own EMC (`e`), which `audit.py` uses; `emcmodel.py` values the plain item from those recipes too.

**Gases, main routes and towers (#63, Prestige mod v0.12.0).** The free fluids are no longer anchored at lava (64 ×
2^(tier − 1), no route's cost): the mod maps a recipe consuming no material at its EU and machine time, so air is worth
the gas collector's (6 per 1000 mB), nether air 12, ender air 22, and the gases made from them (hydrogen, oxygen,
nitrogen, carbon monoxide and dioxide, helium, argon) are unlisted and derived on their real routes; `emcmodel.py`, which
has no share split, takes the game's values for them from the dump (`generate.py`'s `game_fluids`). The main route owns
a price (design call 1A): an output some recipe makes as its first output is priced only by such routes, elsewhere a
byproduct credited at its value, never a remainder; a main route's byproduct with no main route of its own (oxygen) takes
its part of the cost by amount (air separation: oxygen and nitrogen 59 per 1000 mB); and decomposing a compound never
lowers what has a main route, so hydrochloric acid and chloroform electrolysis no longer gain (since v0.13.0 a
decomposition that would gain splits by amount instead, below). Distillation towers split
their cost by amount (design call 2A): every fraction costs the same per unit unless another route makes it for less
(the cracked-fuel towers' fractions at about 200-260 per 1000 mB instead of each at the whole feed: octane 12,596 →
262); sulfuric gas's stale 1,339 pin is left to recipes. Decomposing a raw material (biotite, potassium feldspar,
basalt, salt, clay) into elements priced on their own main routes gained until v0.13.0: the mod now splits such a
decomposition by amount (sodium 354 → 29, silicon 127 → 16, oxygen 59 → 16), and a tower's chanced output that has
a main route is credited, not priced by the tower (ender pearl dust from liquid ender air). Such a decomposition credits
an output (never lowers it) only when the recipe pricing its input consumes it (Prestige mod v0.13.1): ammonia is
priced from fermented biomass (109 per 1000 mB), far below its synthesis from nitrogen and hydrogen, so electrolysing
it is a real cheaper route to them and splits by amount (it gained 19 a run while that synthesis locked them):
nitrogen 59 → 46, hydrogen 25 → 23. Distilled water and ice are
no longer listed (ADR-0010: only water is free): the game derives distilled water from the steam turbine's condensate
(about 160 per 1000 mB) and ice from the vacuum freezer (about 19).

**Sub-unit pins (#63).** `sub_unit()` pins only an item a dump taken without those pins showed at 0 (`GEN_NO_SUB_UNIT=1
python3 generate.py --write`, then a smoke dump), never one the game derives itself: calcium hydroxide, pinned at 1 while
the game derives it from quicklime and water (now 67), made its electrolysis gain 218. Re-checked against such a dump:
287 low pins (4 EMC or less) are gone, as the game derives those items (ash 1 → 183, silicon 3 → 127, saltpeter 2 →
139). Tiny dark ash's 139 pin (a share of the primitive blast furnace's
steel) is gone too: once that recipe's steel took its cost less its byproducts, the pin priced steel below iron.

**Recipes with only chanced outputs (#63).** Since v0.11.0 the GT mapper lets such a recipe set the price of an output it
makes for far less than other routes value it (ash's magnesia: 20,441 to about 320, then R1 lowers magnesite, made from
magnesia, 8,192 to 143, and its ores follow). R1's test for a route through the material's own products uses a model that
maps those recipes too (each chanced output at the whole cost), so it sees magnesia doesn't come from magnesite.

**Unvalued fluids in the audit (#63).** `audit.py` skips a recipe consuming a fluid with no value (natural gas and light
oil, which only bedrock fluid deposits hold), as it skips one consuming an unvalued item; only a fluid listed at 0 (water)
is free.

**Small and tiny dusts (#63).** Since the Prestige mod v0.10.0, crafting 4 small or 9 tiny dusts back into a dust
no longer sets the dust's price (ProjectE rounded each down and walked dusts to a multiple of 36 below their route,
soda ash from 34 to 8): a dust keeps its route and its small and tiny dusts are a quarter and a ninth of it, rounded
down. Crafting them back gains under 9 EMC per dust, accepted as rounding. `generate.py` no longer pins a small or
tiny dust the game values through its dust, nor keeps a sub-unit pin only because the last dump showed it at that pin.

The balancing metric (owner decision, #59) is **Prestiges per tier: about 5-10 per tier**, counting the Runs spent
discovering the tier's materials. `prestiges_per_tier.py` reports it from a dump; its output is committed as
`prestiges_per_tier.txt`, and the audit's as `audit.txt`.

## Files

| File | What |
|---|---|
| `generate.py` | Writes both files (`--write`); without it, prints the report only. |
| `emcmodel.py` | Offline replay of ProjectE's mapping and the GT recipe mapper's first-output conversions (#52), from a dump. It steers the pins; the game (a dump) is what the reports read. |
| `hand_values.json` | Hand-set values (with reasons): natural items no recipe makes, ProjectE defaults and the overrides they need, the explicit fluids, the late-tier `floors`, tag pins, `left_to_recipes` (stale zero pins the game derives below, never re-pinned), `joint_main_routes` (recipes that are the Main route of several outputs, for R1) and `accepted_exploits` (outputs the smoke test exempts, and recipes `audit.py` lists apart as accepted loops, each with its reason). Edit this, then re-run. |
| `rarity.py` → `rarity.json` | Rarity prices: material units per Run in the dimension that yields the most, and their EMC value. `EXPONENT` and `MAX_VALUE` are the dials. |
| `extract_ores.py` → `ore_counts.json` | Mean blocks per Run area per dimension (ores and every other block), from the research dumps (`../emc-economy.md`, `../dimensions.md`). End areas with too little land are left out. |
| `extract_yields.py` → `ore_yields.json` | What crushing and processing each ore yields (ore washer and chemical bath routes), and what crushing each rock yields, from a recipe dump. |
| `prestiges_per_tier.py` → `prestiges_per_tier.txt` | Prestiges per tier: kit cost, net EMC per Run by dimension, discovery Runs (a Monte Carlo over Candidate areas). |
| `audit.py` → `audit.txt` | GT recipes whose outputs are worth more than 1.1x their inputs at machine speed, including those ProjectE's scan can't see; the loops' total gain per run, and the accepted loops (`hand_values.json` `accepted_exploits` recipes) apart. |
| `dump.js` | KubeJS dump (items, fluids, tags, recipes with their duration and voltage tier) for a smoke-test server. |
| `dump.txt.xz` | The dump the committed values were generated from (Pack with the values it generated running). |
| `dump_eu.js` | KubeJS dump of every GT recipe's EU (input and output EU/t, amperage, duration, fusion start energy) for the energy-in-EMC research (#64, `../energy-in-emc.md`). |
| `eu.txt.xz` | Its output, from a smoke-test server running the v0.6.0 Pack (#85; take it with the dump, below). |
| `eu_price.py` → `eu_price.txt` | EU price from generation cost (fuel plus generator EMC amortised over H hours), cheapest per tier, and the pump check (#64). With `--rate` and the mod's time schedule, the EU price the mod builds in (re-taken for v0.13.0, #63; a fuel with no value, such as natural gas, is skipped). |
| `energy_sweep.py` → `energy_sweep.txt` | Audit and Prestiges per tier at several EU prices, with and without floors (#64). `EMC_EU_PRICE` (EMC per EU, or JSON per tier) overrides the mod's EU price in `emcmodel.py` and `audit.py` (`0`: off). Research output, not re-run since #68. |
| `time_sweep.py` → `time_sweep.txt` | Time in EMC (#64, `../time-in-emc.md`): per schedule of R (EMC per machine-second), the EU price per tier from the cheapest generator (`eu_price.py --rate`), the in-game loops left, the model's audit and Prestiges per tier with full, half and no floors, base earnings per hour, and pump checks. `EMC_TIME_RATE` (a number, or JSON per tier) overrides the mod's time rate in `emcmodel.py` and `audit.py` (`0`: off). Research output, not re-run since #68. |
| `game_zero.json` | Generated: items and fluids a dump showed at 0 although a recipe makes them from inputs the game valued (a recipe ProjectE can't map, such as a smithing upgrade or an output with data components; a share split that gives a byproduct nothing; a tiny dust floored to 0), pinned at the model's value; and (`materials`, #81) rarity-priced materials a dump showed the game making for less through another form (U-238), left to recipes; and (`ceilings`, #63) the R1 ceilings `recipe_ceilings()` found, kept at their first value (the game prices some of those recipes' byproducts at what is left once the ceiling is paid, so recomputing them from each new dump creeps) until a route is at least 10% cheaper; R1's decomposition and joint-route ceilings are recomputed from each dump, not kept; kept so re-runs are stable. |
| `projecte_defaults/` | ProjectE PE1.1.0's own default values (`data/projecte/pe_custom_conversions`, MIT). |

## Reproduce

```sh
python3 rarity.py > rarity.json                 # from ore_counts.json and ore_yields.json
python3 generate.py --write                      # from dump.txt.xz and projecte_defaults/: gives the committed files
python3 prestiges_per_tier.py > prestiges_per_tier.txt
python3 audit.py > audit.txt
```

**Time and EU (#68, #71).** Since v0.5.0 the rates are built into the Prestige mod (4 EMC per machine-second at LV,
doubling every tier; the EU price per tier from `eu_price.py`), with no config. `emcmodel.py` mirrors them
(`BUILTIN_TIME_RATE`, `BUILTIN_EU_PRICE`), so every committed output counts them as the game does; `EMC_TIME_RATE` and
`EMC_EU_PRICE` (a number, or JSON per tier; `0` turns it off) override them for sweeps. The model maps neither GT tool
crafts nor the mapper's share split (it gives a recipe's whole cost to its first output), so `generate.py` only keeps
its values for what the game can't derive (step 4 of its docstring) and `audit.py --model` overstates loops; the in-game
`audit.txt` is the reference.

`RARITY_EXPONENT`, `RARITY_MAX` (rarity.py) and `EMC_FLOORS` (a JSON `{material: floor}`, generate.py) override the
dials for sweeps; `generate.py --model`-style checks are `GEN_OUT=gen.json python3 generate.py` followed by
`prestiges_per_tier.py --model gen.json` or `audit.py --model gen.json`.

## Update after a Pack change

The model only steers the pins; the game is checked, so a new dump is needed whenever recipes or values change:

1. Run `SMOKE_EMC_DUMP=1 SMOKE_WORK_DIR=<dir> scripts/smoke-test.sh`: it appends `dump.js` and `dump_eu.js` to the
   installed smoke test, calls `emcPricingDump(server)` and `emcEuDump(server)` first thing in its `runAssertions`, and
   writes the stripped dumps to `<dir>/dump.txt.xz` and `<dir>/eu.txt.xz`. Where the Pack's downloads are blocked, run
   the `Smoke test` workflow on the branch with `emc_dump` ticked instead: it uploads both files and also prints them
   base64 between `EMCDUMP-B64-BEGIN <file>` and `EMCDUMP-B64-END <file>` lines in the job log (readable through the
   job-logs API when artifact storage is blocked).
2. Copy both files here.
3. `python3 generate.py --write`, `packwiz refresh` in `pack/`, and run the smoke test. Values settle within a few
   runs: the generator reads from the dump what the game leaves at 0 although its inputs have values (one layer per
   run: what is 0 only because an input was is left to the next) and what the game derives for each unlisted fluid (its
   bucket's pin), and the last dump should come from a server running the values it generated. Filled buckets lag one
   run behind the fluids they hold, so the smoke test's bucket check passes once the fluids stop moving.
4. If recipes changed, also `python3 extract_yields.py <console.log> > ore_yields.json` and re-run `rarity.py`; if the
   world generation changed, re-run the research dumps and `extract_ores.py`.
5. Re-run `prestiges_per_tier.py` and `audit.py` and commit their output.
