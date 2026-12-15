# Mc-incremental

A Minecraft modpack played as an incremental game: each Run is starved of resources, and players Prestige to start a fresh Run while the world keeps its Knowledge.

## Language

### The Pack

**Pack**:
The curated set of mods, configs, scripts and quests this repo produces and players install.
_Avoid_: Modpack (fine in prose), instance, profile

**PoC**:
One trial combination of Content mod, carry-over mechanism and rules, built to test whether the loop is fun. Several PoCs may exist side by side.
_Avoid_: Prototype, variant, edition

**Content mod**:
The mod whose own progression is the primary gameplay within a Run; it must be fun and rewarding without the Prestige loop.
_Avoid_: Centrepiece mod (earlier name), core mod (means something else in Minecraft modding), main mod

**Support mod**:
Any mod in the Pack that isn't the Content mod, included either to feed its progression or for quality of life.
_Avoid_: Addon (reserved for mods that extend a specific other mod)

**Progression layer**:
The Pack's own additions on top of its mods (questbook, recipe changes, staged unlocks) that tie them into one Progression.
_Avoid_: Integration, glue

### The loop

**Run**:
The span of play between two Prestiges, confined to one Run area and limited by the resources it holds.
_Avoid_: Cycle, life, loop, playthrough

**Run area**:
The small, fixed patch of one ordinarily generated dimension that a Run is confined to.
_Avoid_: Plot, island, claim, chunk (a Run area is made of chunks)

**Run dimension**:
The dimension (Overworld, Nether or End) a Run's area lies in, chosen at Prestige.
_Avoid_: Expedition, realm

**Candidate area**:
One of the Run areas offered at a Prestige, previewed so the players can pick where the next Run goes.
_Avoid_: Option, roll

**Dimension gate**:
The Knowledge a world must hold before its players can pick a Run dimension; it mirrors the progression normally needed to reach that dimension. A gate *opens* the first time the world's Knowledge holds everything it needs, and then stays open for good, even if Knowledge later loses something.
_Avoid_: Unlock, key, tier lock

**Prestige**:
Deliberately ending the current Run and starting a new one in a fresh, never-visited Run area, keeping Knowledge, the EMC balance and the players' inventories.
_Avoid_: Reset, rebirth, ascension, new game+

**Prestige sweep**:
The step of a Prestige that converts everything the player added to the Run area (anything not matching the original worldgen) into EMC and removes it, so nothing valuable stays behind.
_Avoid_: Cleanup, refund, salvage

**Knowledge**:
The set of resources learned in this world, shared by every player, that can be recreated from EMC; it survives Prestige.
_Avoid_: Unlocks, research, memory

**Learning**:
A resource entering the world's Knowledge, which happens automatically as soon as anything in the world produces it or a player holds it, as well as through a transmutation table. A resource in Knowledge is **learned**; one not yet in it is **unlearned**.
_Avoid_: Discovery, discovered, research, unlocking

**EMC barrel**:
A placed block linked to the world's EMC balance that hands out one configured learned resource (item or fluid), paid for from the balance; it only outputs.
_Avoid_: EMC tank (one block covers items and fluids), condenser (ProjectE's condenser works the other way), drawer

**EMC intake**:
A placed block that converts anything piped or put into it (items or fluids) into EMC for the world's balance; the only automated way into EMC.
_Avoid_: Importer, sink, EMC barrel (which only outputs), collector (ProjectE's generates EMC)

**Progression**:
The path a player takes through the Content mod within a Run, gated by effort, complexity and the resources available rather than by waiting.
_Avoid_: Grind

**Meta progression**:
Progress that survives Prestige and makes each later Run faster or deeper.
_Avoid_: Permanent upgrades, account progress

### Pricing

**EMC price**:
What an item or fluid is worth in EMC.
_Avoid_: Value, cost (cost is what a recipe consumes)

**Route**:
One recipe, or chain of recipes, that makes an item, costed at its inputs plus machine time plus EU.
_Avoid_: Path, source

**Main route**:
A Route where the item is the intended product, not a leftover or the result of breaking something down.
_Avoid_: Primary recipe, first output

**Byproduct**:
Any output of a Route other than the item it is a Main route for.
_Avoid_: Secondary, remainder, side output

**Pin**:
An EMC price set by hand instead of derived from Routes.
_Avoid_: Override, hand value, ceiling, floor

**EMC loop**:
A recipe whose outputs are priced above its full cost, so running it creates EMC.
_Avoid_: Exploit, dupe

**Packing recipe**:
A 1-to-1 conversion whose exact reverse also exists, such as a dust into 9 tiny dusts.
_Avoid_: Compression, unpacking (one direction of it)
