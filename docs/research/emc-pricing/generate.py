"""Generate the Pack's EMC values (VexedPanda/Mc-incremental#55, re-based in #59, #68, #72, #81 and #63):
pack/config/ProjectE/custom_emc.json and pack/kubejs/data/mcincremental_prestige/fluid_emc/fluids.json.

Usage:
  python3 generate.py [DUMP [PROJECTE_DEFAULTS]] [--write]

DUMP is a server log with the dump.js lines, or the committed dump.txt.xz (the default); PROJECTE_DEFAULTS is
ProjectE's jar or the committed projecte_defaults/ (the default). Without --write it only prints the report.
README.md says how to take a new dump.

The rule (owner decision on #72): pin only what no recipe can make from cheaper things, and let recipes set everything
else; ProjectE takes the cheapest route by itself, so nothing is capped. emcmodel.py replays ProjectE and the GT recipe
mapper's first-output conversions offline; the game, read back from a dump, corrects it where they differ.
 1. Fixed values: ProjectE's defaults and hand_values.json (natural items no recipe makes, the overrides of ProjectE
    defaults a recipe undercuts, the 0-EMC Transmutation Tablet). ProjectE's defaults for GT items (its metal and gem
    tags) are gone: the Pack replaces its metals.json with the vanilla entries (#81), and emcmodel.py reads that too.
    Listed fluids: the hand-set ones (water, lava, steam, milk),
    the fluids hand_values.json lists at a recipe's cost (none since #63's gas re-pricing) and the floored materials'
    molten fluids. Every other fluid is left to the Prestige mod's GT recipe mapper, which derives it and publishes the
    value: since v0.12.0 it maps a recipe consuming no material at its EU and machine time, so the gases GT makes from
    nothing or water alone (air, nether air, ender air, carbon monoxide, hydrogen, oxygen) cost their real routes (#63).
 2. Material units (#59): every raw material's dust or gem value comes from rarity (rarity.json) or ProjectE's
    defaults: vanilla materials keep ProjectE's value; every other material takes its rarity price, raised to what
    smelting or decomposing it gives and to its late-tier floor (hand_values.json). A material a recipe makes for less
    (from non-ore inputs, or composed from other units; alloys from their mixer recipe) isn't pinned (PINNED_UNITS):
    the game derives it, and this model's estimate of it only values the ores that yield it; so is a rarity-priced
    material a dump shows the game making for less (game_route_units(), #81). Once the units, floors and rocks are
    pinned, a rarity-priced material that a GT recipe makes for less, as its first output, is pinned at that recipe's
    cost instead (recipe_ceilings(), #63's R1: no route lowers a pin; checked again on the finished model). Each pinned unit is pinned on its dust
    or gem and their small and tiny forms; ingots, nuggets, plates and blocks derive from the dust by recipe (#81).
    A raw ore block is worth 9 raw ores (#81).
 3. Rocks are worth their expected yield (rock dust at the rock's own value plus the chanced byproducts: end stone ->
    tungstate, netherrack -> gold), and every ore-processing form (ore blocks, raw ores, crushed, purified and refined
    ores, impure and pure dusts) is worth what its best route yields, so mining and banking equals processing.
 4. What the game leaves at 0 although a recipe makes it from inputs it values (game_roots(): a recipe it can't map,
    or a share split that gives an output nothing) is pinned at this model's value; game_zero.json keeps those, so
    re-runs are stable, except the stale ones hand_values.json lists as left_to_recipes (#63). Items whose cheapest recipe costs below 1 EMC (which ProjectE floors to 0) are pinned at 1.
 5. A filled bucket is pinned at the empty bucket plus its fluid (listed, or the value the game derives for it).
"""
import json, math, os, re, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from emcmodel import Model, load_dump, load_eu, eu_prices, recipe_energy, recipe_time, time_rates  # noqa: E402
from extract_yields import unit as item_unit  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
CUSTOM_EMC = os.path.join(REPO, 'pack', 'config', 'ProjectE', 'custom_emc.json')


def _previous_pins():
    """The item values the last run wrote (custom_emc.json), before this run overwrites them."""
    try:
        with open(CUSTOM_EMC) as f:
            return {e['id']: e['emc'] for e in json.load(f).get('entries', [])}
    except (OSError, ValueError, KeyError):
        return {}


PREVIOUS_PINS = _previous_pins()
FLUIDS = os.path.join(REPO, 'pack', 'kubejs', 'data', 'mcincremental_prestige', 'fluid_emc', 'fluids.json')
VANILLA_UNITS = {'redstone': 'minecraft:redstone', 'diamond': 'minecraft:diamond', 'emerald': 'minecraft:emerald',
                 'coal': 'minecraft:coal', 'lapis': 'minecraft:lapis_lazuli', 'nether_quartz': 'minecraft:quartz',
                 'amethyst': 'minecraft:amethyst_shard', 'flint': 'minecraft:flint',
                 'glowstone': 'minecraft:glowstone_dust'}
BUCKET = 'minecraft:bucket'
# Materials that keep ProjectE's default value (vanilla items; trades and the Philosopher's Stone rely on them): the
# item that carries it.
# Redstone, glowstone and the clay ball no longer do (ADR-0010, #99, #101): the Pack's defaults.json drops them, as
# redstone and glowstone were pinned below what their own decomposition yields and clay above its route from mud.
PE_KEPT = {'iron': 'minecraft:iron_ingot', 'gold': 'minecraft:gold_ingot', 'copper': 'minecraft:copper_ingot',
           'diamond': 'minecraft:diamond', 'emerald': 'minecraft:emerald',
           'coal': 'minecraft:coal', 'lapis': 'minecraft:lapis_lazuli', 'nether_quartz': 'minecraft:quartz',
           'amethyst': 'minecraft:amethyst_shard', 'flint': 'minecraft:flint', 'nether_star': 'minecraft:nether_star'}
# Rock dusts (never priced by rarity: worth their rock) and the block whose ProjectE value they take.
ROCK_DUSTS = {'stone': 'minecraft:cobblestone', 'deepslate': 'minecraft:cobbled_deepslate',
              'netherrack': 'minecraft:netherrack', 'endstone': 'minecraft:end_stone', 'andesite': 'minecraft:andesite',
              'diorite': 'minecraft:diorite', 'granite': 'minecraft:granite', 'red_granite': 'gtceu:red_granite',
              'marble': 'gtceu:marble', 'basalt': 'minecraft:basalt', 'blackstone': 'minecraft:blackstone',
              'tuff': 'minecraft:tuff', 'calcite': 'minecraft:calcite'}
ROCKS = set(ROCK_DUSTS)
ROCK_BASE = {'minecraft:deepslate': 'minecraft:cobbled_deepslate'}
# Free fluids (#59, #63): what GT makes from nothing or from water alone (gas collectors, the air scrubber, water
# electrolysis) is left to the game, which maps those recipes at their EU and machine time (Prestige mod v0.12.0): air
# about 6 EMC per 1000 mB, nether air 12, ender air 22. The anchor at lava (64 x 2^(tier - 1)) is gone: it was no
# route's cost. Water stays free and steam nominal (boilers, which no recipe maps, make it for under 1 EMC per 1000 mB);
# distilled water and ice are left to their routes (WATER_FORMS).
# What a material unit may be pinned at (owner decision on #72: pin only what no recipe can make from cheaper things):
# its rarity price (or the cap), raised to what smelting or decomposing it gives, its late-tier floor, or ProjectE's
# default. A unit a recipe makes for less ('recipe cost', 'composition cost', 'alloy': lead from galena, sodium from
# salt, an alloy from its mixer recipe) isn't pinned: the game takes the cheapest route itself. Its unit is still
# this model's estimate of that route, for the ores and rocks that yield it.
PINNED_UNITS = ('rarity', 'rarity cap', 'recipe ceiling', 'smelting floor', 'decomposition floor', 'late-tier floor', 'ProjectE default')
VANILLA_NUGGETS_UNITS = {'minecraft:gold_nugget': ('gold', 1 / 9), 'minecraft:iron_nugget': ('iron', 1 / 9)}
# Water in another form (distilled water, ice) is no longer listed (ADR-0010: only water is free, and a Pin is never
# below the item's own Route cost): the game derives distilled water from the steam turbine's condensate and ice from
# the vacuum freezer.
WATER_FORMS = {}
# Gases made from the free fluids that the Pack listed at a recipe's cost before #63: left to the game too, and this
# model takes the game's value for them (free_fluids()).
GAME_VALUED_FLUIDS = ['gtceu:nitrogen', 'gtceu:carbon_dioxide', 'gtceu:helium', 'gtceu:argon']
NOMINAL = 1  # EMC per 1000 mB of a fluid made from water and air alone


FORM_SCALE = [(re.compile(r'^gtceu:hot_(.+)_ingot$'), 1), (re.compile(r'^gtceu:(.+)_ingot$'), 1),
              (re.compile(r'^gtceu:(.+)_nugget$'), 1 / 9), (re.compile(r'^gtceu:(.+)_block$'), 9),
              (re.compile(r'^gtceu:(.+)_plate$'), 1)]


def mat_unit(item):
    """(material, units) for a material's dust or gem forms, ingot, hot ingot, nugget, block or plate; else None."""
    u = item_unit(item)
    if u:
        return u
    for rx, k in FORM_SCALE:
        m = rx.match(item)
        if m and not m.group(1).startswith(('raw_', 'double_', 'dense_')):
            return m.group(1), k
    return None


def unit_items(m):
    return ['gtceu:%s_dust' % m, 'gtceu:%s_gem' % m] + ([VANILLA_UNITS[m]] if m in VANILLA_UNITS else [])


class Generator:
    def __init__(self, log, jar):
        self.dump = load_dump(log)
        self.items, self.fluids, self.tags, self.recipes = self.dump
        self.jar = jar
        self.hand = json.load(open(os.path.join(HERE, 'hand_values.json')))
        self.hand['items'] = {k: v for g in self.hand['groups'] for k, v in g['items'].items()}
        self.rarity = {m: v['emc'] for m, v in json.load(open(os.path.join(HERE, 'rarity.json')))['materials'].items()}
        y = json.load(open(os.path.join(HERE, 'ore_yields.json')))
        self.ores, self.crushed, self.rocks = y['ores'], y['crushed'], y.get('rocks', {})
        self.floors = self.hand.get('floors', {}).get('materials', {})
        if os.environ.get('EMC_FLOORS'):  # for sweeps (prestiges_per_tier.py tuning): a JSON {material: floor}
            self.floors = json.loads(os.environ['EMC_FLOORS'])
        self.rock_dust_values = {}
        zf = os.path.join(HERE, 'game_zero.json')
        gz = json.load(open(zf)) if os.path.exists(zf) else {}
        # stale game_zero pins the game derives below (#63 groups 1, 4 and 5): never pinned as roots again
        lr = self.hand.get('left_to_recipes', {})
        self.unpinned_items, self.unpinned_fluids = set(lr.get('items', [])), set(lr.get('fluids', []))
        self.game_zero = set(gz.get('items', [])) - self.unpinned_items  # game_roots() adds this dump's
        self.game_zero_fluids = set(gz.get('fluids', [])) - self.unpinned_fluids
        # sub_unit() pins a dump with its pins removed showed at 0 (#63), kept while later dumps show only the pin
        self.sub_unit_kept = set(gz.get('sub_unit', []))
        self.route_units = dict(gz.get('materials', {}))  # game_route_units() adds this dump's
        self.ceilings = dict(gz.get('ceilings', {}))  # recipe_ceilings() adds this dump's
        self.kept_ceilings = set(self.ceilings)  # found by earlier runs: never recomputed (recipe_ceilings())
        # the last run's decomposition and joint-route ceilings: a new one within 3% of it keeps it, so re-runs settle
        self.fresh_ceilings, self.last_fresh = {}, dict(gz.get('fresh_ceilings', {}))
        self.last_floors = dict(gz.get('decomposition_floors', {}))
        self.listed = dict(self.hand['fluids'])
        # items and fluids ('i:'/'f:' nodes) the model can't derive but the game can (the Prestige mod's GT mapper
        # splits a recipe's cost by shares and maps crafting with GT tools; the model gives a recipe's cost to its
        # first output and skips tool crafts): valued here at a recipe's ingredient cost, never written, so the game
        # derives them (#72). game_roots() pins the ones a dump shows the game can't.
        self.model_values = {}
        self.pins = {}  # item -> (value, reason)
        self.fluid_reasons = {}
        self.log = []

    # ---- helpers ----
    def models(self):
        self.game = Model(self.dump, self.listed, 'game', self.jar)
        self.cost = Model(self.dump, self.listed, 'cost', self.jar)
        # R1's test for routes through a material's own products also sees recipes with only chanced outputs (#63)
        self.chanced = Model(self.dump, self.listed, 'game', self.jar, chanced=True)
        # ProjectE's defaults for GT items (its metal and gem tags) are gone: the Pack's own metals.json replaces
        # ProjectE's (#81), and emcmodel.py reads it, so GT materials are priced by rarity and recipes only.
        leftover = sorted(k for k in self.game.fixed if k.startswith('i:gtceu:') and re.search(r'_(ingot|gem)$', k))
        if leftover:
            self.log.append('WARNING: ProjectE defaults still fix GT items: %s' % ' '.join(leftover))
        self.cost_groups = defaultdict(list)
        for out, _, ing, src in self.cost.conv:
            if src == 'group':
                self.cost_groups[out].append(next(iter(ing)))

    def fixed(self):
        f = dict(self.game.fixed)
        f.update({'i:' + k: v for k, v in self.hand['items'].items()})
        f.update({'i:' + k: v for k, (v, _) in self.pins.items()})
        f.update(self.model_values)
        f.update({'f:' + k: v for k, v in getattr(self, 'game_fluids', {}).items()})
        f.update({'f:' + k: v for k, v in self.listed.items() if v > 0})
        return f

    def solve(self):
        return self.game.solve(self.fixed())

    def unit_value(self, val, m):
        vs = [val.get('i:' + i, 0) for i in unit_items(m)]
        return max(vs) if vs else 0

    def pin(self, item, value, reason):
        if item in self.hand['items']:
            return False
        prev = PREVIOUS_PINS.get(item)
        if prev and not reason.startswith('empty bucket') and abs(value - prev) <= 0.02 * prev:
            value = prev  # within 2% of the last run's pin: kept, so re-runs from each new dump settle (#63)
        self.pins[item] = (int(value), reason)
        return True

    # ---- steps ----
    def smelt_floor(self, val, item):
        best = 0
        for r in self.recipes:
            if r['type'] in ('minecraft:smelting', 'minecraft:blasting') and r['o'] and any(item in x['ids'] for x in r['i']):
                o = r['o'][0]
                best = max(best, val.get('i:' + o['ids'][0], 0) * o['n'])
        return best

    def material_units(self, val):
        """Every raw material's unit value (its dust or gem), from rarity or ProjectE's defaults only (#59), so ore
        values never feed back into each other: vanilla materials keep ProjectE's value (iron 256, gold 2,048,
        diamond 8,192, ...); every other material (GT-mined metals included) takes its rarity price, lowered to what
        recipes make it for from non-ore inputs (carbon from coal), raised to what smelting it gives (goethite dust
        smelts to an iron ingot) and to its late-tier floor. A material no Run turns up gets the rarity cap. Rock
        dusts are worth their rock. `val` is the first pass's solve: ProjectE's and the hand values, no pins."""
        cap = max(self.rarity.values())
        mats = set(self.rarity)
        for (unit, _), routes in self.crushed.values():
            mats.add(unit)
            for byp in routes.values():
                mats.update(byp)
        for _, _, byp in self.ores.values():
            mats.update(byp)
        for _, byp in self.rocks.values():
            mats.update(byp)
        mats.update(m for m in PE_KEPT if val.get('i:' + PE_KEPT[m]))  # the nether star's dust follows the star
        units, why = {}, defaultdict(int)
        for m in sorted(mats):
            if m in ROCKS:
                continue
            if m in PE_KEPT:
                v = val.get('i:' + PE_KEPT[m])
                if v:
                    units[m] = (v, 'ProjectE default')
                    continue
            item = next((i for i in unit_items(m) if i in self.items), None)
            v, w = self.rarity.get(m, cap), 'rarity' if m in self.rarity else 'rarity cap'
            derived = [val['i:' + i] for i in unit_items(m) if val.get('i:' + i, 0) >= 1]
            if derived and min(derived) < v:
                v, w = min(derived), 'recipe cost'
            floor = self.smelt_floor(val, item) if item else 0
            if floor > v:
                v, w = floor, 'smelting floor'
            if self.floors.get(m, 0) > v:
                v, w = self.floors[m], 'late-tier floor'
            units[m] = (max(1, math.floor(v)), w)
        self.units = units
        self.recipe_consistency()
        self.alloy_units(val)
        self.game_route_units()
        for v, w in self.units.values():
            why[w] += 1
        self.log.append('material units: %s' % dict(why))

    def game_route_units(self):
        """A material still priced by rarity that the dumped game makes for less (#81) isn't pinned either: its unit
        becomes what the game makes it for (U-238, which the fusion reactor and depleted uranium hexafluoride make
        below its rarity price). The model can't see those routes, as they run through pinned ores; the game, read back
        from a dump, can. Only a dump in which the material's dust is still pinned shows one: its ingot, block (per
        unit) or molten fluid (per 144 mB) below the dust, at 1 EMC or more (each is the dust plus a conversion when made
        from the dust). Once unpinned, the game's own dust can fall further through a byproduct share or a tiny dust it
        floors to 0, so a material found once is kept (game_zero.json 'materials'), and only the materials found so are
        unpinned: a re-run from a dump in which they are unpinned gives the same pins."""
        moved = []
        for m, (v, w) in sorted(self.units.items()):
            if w not in ('rarity', 'rarity cap') or self.floors.get(m):
                continue
            dust = max([self.items.get(i) or 0 for i in unit_items(m)])
            vs = [self.items.get('gtceu:%s_ingot' % m) or 0,
                  (self.items.get('gtceu:%s_block' % m) or 0) / self.block_size(m)]
            f = self.fluids.get('gtceu:' + m)
            if f and f[0] == 'gtceu:' + m:
                vs.append((f[1] or 0) * 144 / 1000)
            vs = [x for x in vs if x >= 1]
            if m not in self.route_units and dust >= v * 0.99 and vs and min(vs) < v * 0.99:
                self.route_units[m] = max(1, math.floor(min(vs)))
            if m in self.route_units:
                self.units[m] = (self.route_units[m], 'recipe cost')
                moved.append('%s %d' % (m, self.units[m][0]))
        self.log.append('rarity-priced materials the game makes for less, left to recipes: %s' % ', '.join(moved))

    def block_size(self, m):
        """Units in material m's block: what its compressor recipe packs into it (9, or 4 for a quartz-like gem)."""
        if not hasattr(self, '_block_sizes'):
            self._block_sizes = {}
            for r in self.recipes:
                if r['type'] == 'gtceu:compressor' and len(r['i']) == 1 and len(r['o']) == 1 and len(r['o'][0]['ids']) == 1:
                    u = mat_unit(r['i'][0]['ids'][0]) if len(r['i'][0]['ids']) == 1 else None
                    b = re.match(r'^gtceu:(.+)_block$', r['o'][0]['ids'][0])
                    if u and b and u[0] == b.group(1) and u[1] == 1:
                        self._block_sizes[u[0]] = r['i'][0]['n'] / r['o'][0]['n']
        return self._block_sizes.get(m, 9)

    def alloy_units(self, val, rounds=8):
        """Alloys (and other mixed materials) are worth what the mixer makes them from (#59, "metals and dusts are
        consistent with their recipes"): the cheapest mixer recipe making a material's dust from material units and
        fixed values, per dust. Without this, v0.3.0's mapper drags an alloy below its components (a gaining
        decomposition lowers what it splits off), and its parts melt into a fluid listed above them."""
        fixed = self.fixed()

        def value(i):
            u = mat_unit(i)
            if u and u[0] in self.units:
                return self.units[u[0]][0] * u[1]
            return fixed.get('i:' + i)

        n = 0
        for _ in range(rounds):
            changed = False
            for r in self.recipes:
                if r['type'] != 'gtceu:mixer' or len(r['o']) != 1 or len(r['o'][0]['ids']) != 1 or r['fo']:
                    continue
                out = r['o'][0]['ids'][0]
                u = item_unit(out)
                if not u or u[1] != 1 or u[0] in ROCKS or (u[0] in self.units and self.units[u[0]][1] != 'alloy'):
                    continue
                cost = 0.0
                for x in r['i']:
                    if x['ch'] == 0:
                        continue
                    vs = [v for v in (value(i) for i in x['ids']) if v]
                    if not vs:
                        break
                    cost += min(vs) * x['n'] * x['ch'] / x['mx']
                else:
                    for x in r['fi']:
                        if x['ch'] > 0 and x['ids']:
                            f = self.fluids.get(x['ids'][0], (x['ids'][0],))[0]
                            cost += self.listed.get(f, self.base_val.get('f:' + f, 0)) * x['n'] / 1000
                    v = max(1, math.floor(cost / r['o'][0]['n']))
                    if u[0] not in self.units or v < self.units[u[0]][0]:
                        if u[0] not in self.units:
                            n += 1
                        self.units[u[0]] = (v, 'alloy')
                        changed = True
            if not changed:
                break
        self.log.append('alloys priced at their mixer recipe: %d' % n)

    def recipe_consistency(self, rounds=20):
        """Keep material units consistent with GT's recipes between materials (#59, "metals and dusts are consistent
        with their recipes"): a material's unit is at least what decomposing it gives (galena electrolysed into lead
        and sulfur) and at most what composing it from other materials costs (a mixer), counting only other units,
        listed fluids and items with fixed values. Rarity-priced and recipe-cost units can move; ProjectE's defaults
        can't."""
        fixed = self.fixed()

        def side_value(xs, fluids, out):
            tot = 0.0
            for x in xs:
                x = dict({'ch': 1, 'mx': 1}, **x)
                if x['ch'] == 0:
                    continue
                if len(x['ids']) != 1 and not out:
                    vs = [item_value(i) for i in x['ids']]
                    vs = [v for v in vs if v is not None]
                    if not vs:
                        return None
                    tot += min(vs) * x['n'] * (x['ch'] / x['mx'] if out else 1)
                    continue
                if len(x['ids']) != 1:
                    return None
                v = item_value(x['ids'][0], strict=out)
                if v is None and out:
                    v = 0
                if v is None:
                    return None
                tot += v * x['n'] * (x['ch'] / x['mx'] if out else 1)
            for x in fluids:
                if x['ch'] == 0:
                    continue
                f = self.fluids.get(x['ids'][0], (x['ids'][0],))[0] if x['ids'] else None
                if f == 'minecraft:water':
                    continue
                # an input fluid nothing lists is costed at what recipes make it for; an output one at what the game
                # derives for it (the dump), else 0 (#99: mercury from redstone)
                fv = self.listed.get(f, self.fluids.get(f, (None, None))[1] or None) if out else self.listed.get(
                    f, self.base_val.get('f:%s' % f))
                if fv is None:
                    if out:
                        continue
                    return None
                tot += fv * x['n'] / 1000 * (x['ch'] / x['mx'] if out else 1)
            return tot

        def item_value(i, strict=False):
            """strict (a decomposition's outputs): only units and fixed values, never a floored material (making
            one gains by design) nor a derived or dumped value."""
            u = mat_unit(i)
            if strict and u and u[0] in self.floors:
                return 0
            if u and u[0] in self.units:
                return self.units[u[0]][0] * u[1]
            if u and u[0] in ROCKS:
                return 0
            v = fixed.get('i:' + i)
            if strict:
                return v
            if v is None and self.base_val.get('i:' + i, 0) >= 1:
                v = self.base_val['i:' + i]  # what recipes make it for from non-ore inputs
            return v

        movable = lambda m, kinds: m in self.units and self.units[m][1] in kinds

        def decompose(r, ins, apply):
            """A recipe consuming one material unit (plus fluids): its unit is at least what the outputs are worth."""
            if len(ins) != 1 or len(ins[0]['ids']) != 1 or not r['o'] + r['fo']:
                return False
            u = mat_unit(ins[0]['ids'][0])
            # a ProjectE default is a Pin like any other (ADR-0010): never below what its own decomposition gives
            # (amethyst shard 32, while its electrolysis gives silicon dioxide and iron dust worth 48 a shard)
            if not u or not movable(u[0], ('rarity', 'rarity cap', 'recipe cost', 'decomposition floor', 'ProjectE default')):
                return False
            if any(mat_unit(i) and mat_unit(i)[0] == u[0] for x in r['o'] for i in x['ids']):
                return False  # a form change (gem -> dust, gem -> lens + dust): not a decomposition
            out_v, in_other = side_value(r['o'], r['fo'], True), side_value([], r['fi'], False)
            if out_v is None or in_other is None:
                return False
            # at full cost (ADR-0010): the recipe's EU and machine time are paid too
            in_other += sum(c[2] for c in (recipe_energy(r, self.game.eu, self.game.eu_price),
                                           recipe_time(r, self.game.time_rate)) if c)
            floor = (out_v - in_other) / (ins[0]['n'] * u[1])
            # kept at the last run's value within 10%: the game prices some outputs from the floored material itself
            # (redstone's mercury, by amount), so a floor recomputed from each dump would creep
            last = self.last_floors.get(u[0])
            if last and abs(floor - last) <= 0.1 * last:
                floor = last
            if floor > self.units[u[0]][0] * 1.0001 + 1:
                if apply:
                    self.units[u[0]] = (math.ceil(floor), 'decomposition floor')
                return True
            return False

        def compose(r, ins, apply):
            """A recipe making one material unit only: the unit is at most what its inputs cost."""
            main = [x for x in r['o'] if x['ch'] >= x['mx'] and len(x['ids']) == 1 and mat_unit(x['ids'][0])
                    and movable(mat_unit(x['ids'][0])[0], ('rarity', 'rarity cap', 'recipe cost', 'composition cost',
                                                            'decomposition floor'))]
            if not main or main[0] is not next((x for x in r['o'] if x['ch'] >= x['mx']), None):
                return False  # the recipe's first output must be the material it makes
            main = main[:1]
            u = mat_unit(main[0]['ids'][0])
            if any(mat_unit(i) and mat_unit(i)[0] == u[0] for x in ins for i in x['ids']):
                return False
            cost = side_value(ins, r['fi'], False)
            if not cost or cost <= 0:
                return False
            others = [x for x in r['o'] if x is not main[0]]
            net = cost - (side_value(others, r['fo'], True) or 0)
            # byproducts worth more than the inputs (free gases split off): the main output still costs no more
            # than the inputs
            cost = net if net > 0 else cost
            capv = cost / (main[0]['n'] * u[1])
            if capv < self.units[u[0]][0] * 0.9999 - 1:
                if apply:
                    if self.units[u[0]][1] == 'decomposition floor':
                        conflicts.add('%s (%s)' % (u[0], r['id']))
                    else:
                        self.units[u[0]] = (max(1, math.floor(capv)), 'composition cost')
                return True
            return False

        gt = [r for r in self.recipes if r.get('gt') and not (r.get('cat') or '').endswith('_recycling')]
        smelt = [dict(r, i=[dict(x, ch=1, mx=1) for x in r['i']], o=[dict(x, ch=1, mx=1) for x in r['o']], fi=[], fo=[])
                 for r in self.recipes if r['type'] in ('minecraft:smelting', 'minecraft:blasting') and r['o']]
        conflicts = set()
        # Lower first (compositions), then raise (decompositions), so a byproduct priced above what its own
        # synthesis costs is lowered before it can raise its ingredients.
        for step in (compose, decompose, compose):
            for _ in range(rounds):
                changed = False
                for r in gt + (smelt if step is decompose else []):
                    ins = [x for x in r['i'] if x['ch'] > 0]
                    changed |= step(r, ins, True)
                if not changed:
                    break
        if conflicts:
            self.log.append('materials both decomposed into more and composed for less: %s' % ', '.join(sorted(conflicts)))

    def unit_of(self, m):
        if m in self.units:
            return self.units[m][0]
        return self.rock_dust_values.get(m, 0)

    def best_route(self, routes):
        worth = lambda r: sum(n * self.unit_of(m) for m, n in routes[r].items())
        return routes[max(sorted(routes), key=worth)]

    def unit_pins(self):
        """Pin each raw material's dust and gem (and its small and tiny dusts) at its unit value. Its ingot, nugget,
        plate and block aren't pinned (#81): recipes make them from the dust (smelting, the blast furnace, a bender),
        so they derive from it."""
        n, derived = 0, []
        for m, (v, w) in sorted(self.units.items()):
            if w not in PINNED_UNITS:
                derived.append(m)
                continue
            n += self.pin_unit(m, v, w)
        self.log.append('material dusts and gems pinned at their unit value: %d' % n)
        self.log.append('materials a recipe makes for less, left to recipes: %s' % ' '.join(derived))

    def pin_unit(self, m, v, w):
        """Pin material m's dust and gem (and its small and tiny dusts) at unit value v; returns how many."""
        n = 0
        if m in PE_KEPT and w == 'ProjectE default':
            # vanilla materials: GT's dusts follow the vanilla item
            if m not in ('iron', 'gold', 'copper'):
                for form, k in (('gtceu:%s_dust' % m, 1), ('gtceu:small_%s_dust' % m, 1 / 4),
                                ('gtceu:tiny_%s_dust' % m, 1 / 9)):
                    if form in self.items and v * k >= 2 and self.pin(form, math.floor(v * k), 'form of %s' % PE_KEPT[m]):
                        n += 1
                return n
            if 'gtceu:%s_dust' % m in self.items and self.pin('gtceu:%s_dust' % m, v, 'form of %s (ProjectE default)' % PE_KEPT[m]):
                n += 1
            return n
        for form in ('gtceu:%s_dust' % m, 'gtceu:%s_gem' % m, VANILLA_UNITS.get(m)):
            if form in self.items and self.pin(form, v, '%s: %s' % (w, m)):
                n += 1
        # the small and tiny dusts follow (one made from a cheap fluid would otherwise pack into a full-price dust)
        for form, k in (('gtceu:tiny_%s_dust' % m, 1 / 9), ('gtceu:small_%s_dust' % m, 1 / 4)):
            if form in self.items and v * k >= 2 and self.pin(form, math.floor(v * k), '%s form of %s' % (w, m)):
                n += 1
        return n

    def recipe_ceilings(self, rounds=10, dep=1000):
        """R1 (#63): a rarity-priced material that a GT recipe makes for less than its pin, as the recipe's guaranteed
        first output, is lowered to that recipe's cost: its inputs plus its machine time and EU (at the rates built
        into the Prestige mod), minus its byproducts (every other output, chanced ones at their expected amount), per
        unit; when the byproducts are worth more than all that (andesite into asbestos and saltpeter), its inputs
        alone. material_units() can't see these routes, as it costs them before the units have values (gypsum from
        apatite, itself rarity-priced), and the Prestige mod's GT mapper never lowers a pin. Inputs and byproducts are
        valued as the game will have them: the pins made so far, else the dump's value (the model, which gives a
        recipe's whole cost to its first output, prices the split outputs of the chemistry chains far from the game),
        else this model's. A route through the material's own products doesn't count (salt from sodium and chlorine,
        which come from salt): re-solved with the material's pins raised (in both this model and its cost model, which
        splits recipes by equal shares), one of its inputs costs more, so it is skipped; so is a route from the
        material's ores and their processing forms, priced at its yield. An input neither model values (decalcified
        bauxite sludge) is taken at the dump's value. A byproduct whose value moves with the material counts 0. Repeated
        until nothing moves, as a lowered material can make another's route cheaper. The game prices some of these
        recipes' byproducts at what is left once the lowered material is paid (phosphoric acid beside gypsum), so a
        ceiling found once is kept (game_zero.json 'ceilings'): recomputed from each new dump it would creep towards
        the model's value, a few percent per run, and never settle. Floored materials and ProjectE's
        defaults are exempt; the lowered unit stays pinned ('recipe ceiling'), and the rocks and ores that yield it
        follow (rock_pins(), ore_pins() and processing_pins() run after this)."""
        eu_price, eu, rates = self.game.eu_price, self.game.eu, self.game.time_rate
        dumped = {'i:' + k: v for k, v in self.items.items() if v}
        dumped.update({'f:' + src: v for src, v, _ in self.fluids.values() if v})
        by_out = defaultdict(list)
        # Routes priced afresh from each dump (never kept in game_zero.json 'ceilings'): a decomposition's plain share by
        # amount, and a declared joint main route's share (hand_values.json joint_main_routes). Neither depends on what
        # the game makes of the recipe's other outputs, so neither creeps.
        fresh = set()
        own_decomp = defaultdict(list)  # material -> its own decompositions (outputs, units in, EU and time)
        joint = self.hand.get('joint_main_routes', {}).get('recipes', {})
        unit_of_item = lambda k: (mat_unit(k[2:]) if k.startswith('i:') else None)
        for r in self.recipes:
            if not r.get('gt') or (r.get('cat') or '').endswith('_recycling'):
                continue
            sides = self.chanced.gt_sides(r)  # (the game model's, but a recipe making only chanced outputs too)
            if isinstance(sides, str) or not sides[0]:
                continue
            inp, out = sides
            chanced = [('i:' + x['ids'][0], x['n'] * 1000 * x['ch'] / x['mx']) for x in r['o']
                       if 0 < x['ch'] < x['mx'] and len(x['ids']) == 1]
            extra = sum(c[2] for c in (recipe_energy(r, eu, eu_price), recipe_time(r, rates)) if c)
            every = list(out.items()) + chanced
            if r['id'] in joint:
                # a declared main route of several (chanced) outputs: they share, by expected amount, the cost less
                # the recipe's other outputs at their own prices (#102)
                named = {'i:' + i for i in joint[r['id']]}
                n = sum(a for k, a in every if k in named)
                for k in named:
                    u = unit_of_item(k)
                    if u and u[1] == 1 and k[2:] in unit_items(u[0]) and n > 0:
                        by_out[u[0]].append((r['id'], inp, [(k2, a) for k2, a in every if k2 not in named], n, extra))
                        fresh.add(r['id'])
                continue
            if 'decomposition_' in r['id'] and len(inp) == 1:
                k = next(iter(inp))
                u = unit_of_item(k)
                if u and u[1] == 1 and k[2:] in unit_items(u[0]):
                    own_decomp[u[0]].append((every, inp[k], extra))
            if 'decomposition_' in r['id'] and every:
                # breaking a compound down is a real route to each of its elements, held as a whole (ADR-0010): a
                # pinned element is never above the decomposition's cost per unit of output (1 item = 1000 mB), the
                # share the Prestige mod's GT mapper gives a gaining decomposition's outputs (v0.13.0)
                n = sum(a for _, a in every)
                for k, _ in every:
                    u = unit_of_item(k)
                    if u and u[1] == 1 and k[2:] in unit_items(u[0]):
                        by_out[u[0]].append((r['id'], inp, [], n, extra))
                        fresh.add(r['id'])
                continue
            if not out:
                continue
            prim = next(iter(out))
            u = mat_unit(prim[2:]) if prim.startswith('i:') else None
            if not u or u[1] != 1 or prim[2:] not in unit_items(u[0]):
                continue
            by_out[u[0]].append((r['id'], inp, [(k, a) for k, a in out.items() if k != prim] + chanced, out[prim], extra))

        def own_floor(game, m):
            """What breaking material m down gives, per unit, at full cost: a decomposition's share by amount never
            lowers m below it (the decomposition it is broken down by would gain; olivine at 14 from basalt, while its
            electrolysis gives pinned iron worth 256; ADR-0010's Byproducts rule: the parent is still held as a whole)."""
            best = 0
            for every, n_in, extra in own_decomp.get(m, ()):
                tot = sum(game.get(k, 0) * a / 1000 for k, a in every) - extra
                best = max(best, tot / (n_in / 1000))
            return best

        def route(game, inp, byp, n, extra, moves=lambda k: False):
            try:
                cost = extra + sum(game[k] * a / 1000 for k, a in inp.items())
            except KeyError:
                return None
            net = cost - sum(game.get(k, 0) * a / 1000 for k, a in byp if not moves(k))
            return (net if net >= 1 else cost) / (n / 1000)

        # ore blocks and processing forms: pinned at their yield later (ore_pins(), processing_pins()), from the units
        ores = {i for i in self.items if i in self.ores or self.PROCESSING.match(i) or re.match(r'^gtceu:raw_.+$', i)}
        moved, was, skipped, fresh_moved = {}, {}, {}, set()
        kept = self.kept_ceilings & set(self.ceilings)
        for m, c in sorted(self.ceilings.items()):
            v, w = self.units.get(m, (None, None))
            # (also over a unit this model now prices from other materials for more: gypsum, made from calcium, stays
            # at its ceiling from apatite, so the phosphoric acid it is made beside keeps a price, #63)
            if w in ('rarity', 'rarity cap', 'composition cost', 'recipe cost') and not self.floors.get(m) and c < v:
                for k in [k for k in self.pins if mat_unit(k) and mat_unit(k)[0] == m]:
                    del self.pins[k]
                self.units[m] = (c, 'recipe ceiling')
                self.pin_unit(m, c, 'recipe ceiling')
                was[m], moved[m] = v, '%s %d -> %d (kept)' % (m, v, c)
        for _ in range(rounds):
            val = self.solve()
            game = dict(val)
            game.update(dumped)
            game.update({'i:' + k: v for k, (v, _) in self.pins.items()})
            changed = False
            for m, (v, w) in sorted(self.units.items()):
                # (a unit this model prices from other materials stays a target when the last run capped it from a
                # decomposition: which of the two this model finds first varies between dumps, #63)
                if (w not in ('rarity', 'rarity cap', 'recipe ceiling') and not (
                        m in self.last_fresh and w in ('composition cost', 'recipe cost'))) \
                        or self.floors.get(m) or m not in by_out:
                    continue
                # a kept ceiling is lowered further by a route priced afresh, or by any route once it is at least 10%
                # cheaper (its inputs fell since: salt once sodium fell, #63), never by the few percent it creeps
                cands = sorted((c, rid, inp, byp, n, extra) for rid, inp, byp, n, extra in by_out[m]
                               for c in [route(game, inp, byp, n, extra)] if c is not None
                               and c < v * (0.99 if m not in kept or rid in fresh else 0.9) - 1)
                if not cands:
                    continue
                pinned = {k: p for k, p in self.pins.items() if mat_unit(k) and mat_unit(k)[0] == m}
                for k, (p, why) in pinned.items():
                    self.pins[k] = (p * dep, why)
                hi, cost_hi = self.chanced.solve(self.fixed()), self.cost.solve(self.fixed())
                self.pins.update(pinned)
                cost_val, lo = self.cost.solve(self.fixed()), self.chanced.solve(self.fixed())
                # (the game model with recipes making only chanced outputs too: ash makes magnesia without magnesite)
                moves = lambda k: any(k in v0 and abs(v1.get(k, 0) - v0[k]) > 1e-6 * max(1, v0[k])
                                      for v0, v1 in ((lo, hi), (cost_val, cost_hi)))
                for c, rid, inp, byp, n, extra in cands:
                    # (a kept ceiling was found independent of its route's inputs once already: a cycle through it
                    # adds EU and time each way round, so it can't walk the material down)
                    bad = [k for k in inp if k[:2] not in ('e:', 's:') and (moves(k) or k[2:] in ores)] \
                        if m not in kept or rid in fresh else []
                    if bad:  # the route runs through m's own products (or can't be tested)
                        skipped.setdefault(m, '%s (%s: %s)' % (m, rid, ' '.join(bad)))
                        continue
                    c = route(game, inp, byp, n, extra, moves)
                    if c is not None and rid in fresh:
                        c = max(c, own_floor(game, m))
                    if c is None or c >= v * 0.99 - 1:
                        continue
                    if rid in fresh and m in self.last_fresh and abs(c - self.last_fresh[m]) <= 0.03 * self.last_fresh[m]:
                        c = self.last_fresh[m]
                    if c >= v * 0.99 - 1:
                        continue
                    for k in pinned:
                        del self.pins[k]
                    self.units[m] = (max(1, math.floor(c)), 'recipe ceiling')
                    self.pin_unit(m, *self.units[m])
                    was.setdefault(m, v)
                    moved[m] = '%s %d -> %d (%s)' % (m, was[m], self.units[m][0], rid)
                    self.ceilings_moved = True
                    if rid in fresh:
                        fresh_moved.add(m)
                        self.fresh_ceilings[m] = self.units[m][0]
                        self.ceilings.pop(m, None)
                        kept.discard(m)
                    else:
                        fresh_moved.discard(m)
                        self.fresh_ceilings.pop(m, None)
                    changed = True
                    break
            if not changed:
                break
        self.ceilings.update({m: self.units[m][0] for m in moved if m not in fresh_moved})
        self.log.append('rarity-priced materials a GT recipe makes for less, lowered to its cost (R1): %s' % (
            '; '.join(moved[m] for m in sorted(moved)) or 'none'))
        self.log.append('cheaper routes through the material\'s own products, skipped: %s' % (
            '; '.join(skipped[m] for m in sorted(skipped) if m not in moved) or 'none'))

    def rock_pins(self, val):
        """Rock dusts are worth their rock (ProjectE's value for the block); a rock whose crushing has valuable
        byproducts (end stone -> tungstate, netherrack -> gold, deepslate -> thorium) is worth its expected yield,
        like an ore, when that is more."""
        self.rock_dust_values = {}
        n = 0
        separation = self.rock_separations()
        for m, b in ROCK_DUSTS.items():
            v = self.base_val.get('i:' + b, 0)
            why = 'rock dust: worth its rock %s' % b
            if separation.get(m, (0,))[0] > v + 1:
                # its separation's expected outputs at full cost (#99: netherrack dust 1 -> 44), so it makes no EMC
                v, why = separation[m][0], 'rock dust: what %s gives' % separation[m][1]
            if v:
                self.rock_dust_values[m] = v
                if 'gtceu:%s_dust' % m in self.items and self.pin('gtceu:%s_dust' % m, max(1, math.ceil(v - 1e-9)), why):
                    n += 1
        for rock, (dust, byp) in sorted(self.rocks.items()):
            base = self.base_val.get('i:' + rock) or self.base_val.get('i:' + ROCK_BASE.get(rock, rock), 0)
            dm = dust[len('gtceu:'):-len('_dust')]
            base = max(base, self.rock_dust_values.get(dm, 0) if dm in separation else 0)
            value = base + sum(k * self.unit_of(m) for m, k in byp.items())
            if value >= base + 1 and self.pin(rock, math.floor(value), 'rock yield: %s dust + byproducts' % rock):
                n += 1
        self.log.append('rock blocks and rock dusts pinned: %d' % n)

    def rock_separations(self):
        """{rock: (value per dust, recipe)}: what separating a rock's dust gives (a centrifuge recipe consuming that dust
        alone that is not a decomposition: netherrack, end stone), its expected outputs at the game's values (pins made
        so far, else the dump) less its EU and machine time, per dust."""
        eu_price, eu, rates = self.game.eu_price, self.game.eu, self.game.time_rate
        out = {}
        for r in self.recipes:
            if not r.get('gt') or 'decomposition_' in r['id'] or r['type'] != 'gtceu:centrifuge' or r['fi'] or r['fo']:
                continue
            ins = [x for x in r['i'] if x['ch'] > 0]
            if len(ins) != 1 or len(ins[0]['ids']) != 1:
                continue
            m = re.match(r'^gtceu:(.+)_dust$', ins[0]['ids'][0])
            if not m or m.group(1) not in ROCK_DUSTS:
                continue
            tot = 0.0
            for x in r['o']:
                i = x['ids'][0] if len(x['ids']) == 1 else None
                v = (self.pins[i][0] if i in self.pins else self.hand['items'].get(i) or self.items.get(i)) if i else 0
                tot += (v or 0) * x['n'] * x['ch'] / x['mx']
            tot -= sum(c[2] for c in (recipe_energy(r, eu, eu_price), recipe_time(r, rates)) if c)
            v = tot / ins[0]['n']
            if v > out.get(m.group(1), (0,))[0]:
                out[m.group(1)] = (v, r['id'])
        return out

    def ore_pins(self, val):
        n = 0
        for block, (mat, count, byp) in sorted(self.ores.items()):
            (unit, amount), routes = self.crushed[mat]
            if not self.unit_of(unit):
                self.log.append('ore without a unit value: %s (%s)' % (block, unit))
                continue
            route = self.best_route(routes)
            value = count * (self.unit_of(unit) * amount + sum(n_ * self.unit_of(m) for m, n_ in route.items()))
            value += sum(n_ * self.unit_of(m) for m, n_ in byp.items())
            if self.pin(block, math.ceil(value), 'ore yield: %g crushed %s' % (count, mat)):
                n += 1
        self.log.append('ore blocks and raw ores pinned: %d' % n)

    PROCESSING = re.compile(r'^gtceu:((crushed|purified|refined)_.+_ore|(impure|pure)_.+_dust|raw_.+_block)$')

    def processing_pins(self, val):
        """Every ore-processing form (ore blocks, raw ores, crushed, purified and refined ores, impure and pure dusts)
        is worth what its best route yields (#59, "ore yields use the best route"): a value iteration over the
        recipes that consume one of them alone (macerator, ore washer, chemical bath, thermal centrifuge, sifter,
        centrifuge, smelting, ...), outputs at their material units (or fixed values, or a processing form's own
        value), consumed fluids at their listed value. So no processing step gains, and mining and banking is as good
        as processing."""
        fixed = self.fixed()

        def out_value(i, V):
            if i in V:
                return V[i]
            u = item_unit(i)
            if u and u[0] in self.units and self.units[u[0]][1] in ('composition cost', 'alloy') and self.items.get(i) \
                    and i.endswith('_gem'):
                # a gem of a material made from other materials, not from its own ores: what the game makes it for
                # (#63: pyrope gems cost more than its dust; a dust, or a material made from its ores, would feed back)
                return self.items[i]
            if u and self.unit_of(u[0]):
                return self.unit_of(u[0]) * u[1]
            if i in VANILLA_NUGGETS_UNITS:
                m, k = VANILLA_NUGGETS_UNITS[i]
                return self.unit_of(m) * k
            return fixed.get('i:' + i, 0)

        def fluid(f):  # listed, else what the recipes derive for it
            return self.listed.get(f, val.get('f:' + f, 0))

        steps = defaultdict(list)
        for r in self.recipes:
            ins = [dict({'ch': 1, 'mx': 1}, **x) for x in r['i']]
            ins = [x for x in ins if x['ch'] > 0]
            if len(ins) != 1 or not r['o'] or (r.get('cat') or '').endswith('_recycling'):
                continue
            if r['type'] not in ('minecraft:smelting', 'minecraft:blasting') and not r.get('gt'):
                continue
            for i in ins[0]['ids']:
                if i in self.ores or self.PROCESSING.match(i):
                    steps[i].append((r, ins[0]['n']))
        V = {}
        for _ in range(60):
            changed = False
            for item, rs in steps.items():
                best = V.get(item, 0)
                for r, n in rs:
                    tot = 0.0
                    for x in r['o']:
                        x = dict({'ch': 1, 'mx': 1}, **x)
                        if len(x['ids']) == 1:
                            tot += out_value(x['ids'][0], V) * x['n'] * x['ch'] / x['mx']
                    for x in r.get('fo', []):
                        if len(x['ids']) == 1:
                            f = self.fluids.get(x['ids'][0], (x['ids'][0],))[0]
                            tot += fluid(f) * x['n'] / 1000 * x['ch'] / x['mx']
                    for x in r.get('fi', []):
                        if x['ch'] > 0 and x['ids']:
                            f = self.fluids.get(x['ids'][0], (x['ids'][0],))[0]
                            tot -= fluid(f) * x['n'] / 1000
                    if tot / n > best * 1.0001:
                        best = tot / n
                if best > V.get(item, 0) * 1.0001:
                    V[item] = best
                    changed = True
            if not changed:
                break
        n = 0
        for item, v in sorted(V.items()):
            cur = self.pins.get(item, (0, ''))[0]
            if v >= 1 and math.ceil(v) > cur and self.pin(item, math.ceil(v), 'best processing route yields this'):
                n += 1
        self.log.append('ore-processing forms pinned at their best route: %d' % n)

    RAW_BLOCK = re.compile(r'^(gtceu|minecraft):raw_(.+)_block$')

    def raw_block_pins(self):
        """A raw ore block is worth the 9 raw ores it is compressed from and the forge hammer breaks it back into
        (#81), so neither gains."""
        n = 0
        for item in sorted(self.items):
            m = self.RAW_BLOCK.match(item)
            raw = m and '%s:raw_%s' % (m.group(1), m.group(2))
            v = raw and (self.pins.get(raw, (None,))[0] or self.hand['items'].get(raw))
            if v and self.pin(item, 9 * v, 'raw ore block: 9 x %s' % raw):
                n += 1
        self.log.append('raw ore blocks pinned at 9 raw ores: %d' % n)

    FLOOR_FORMS = {'dust': 1, 'ingot': 1, 'gem': 1, 'hot_ingot': 1, 'plate': 1, 'nugget': 1 / 9, 'tiny_dust': 1 / 9,
                   'small_dust': 1 / 4, 'block': 9}

    def floor_pins(self, val):
        """Late-tier floors (owner decision 3, #59): each listed material's dust and ingot is worth at least its
        floor, so the tiers that need it take 5-10 Prestiges (prestiges_per_tier.py). Products derive upward."""
        n = []
        for m, f in sorted(self.floors.items()):
            # one unit for every form (dust = ingot, so macerating or smelting one into the other gains nothing): the
            # floor, or what the recipes make the dust or ingot for when that is more
            f = max([f] + [val.get('i:gtceu:%s_%s' % (m, s), 0) for s in ('dust', 'ingot')])
            for suffix, k in self.FLOOR_FORMS.items():
                prefix = suffix.split('_')[0] + '_' if suffix in ('hot_ingot', 'tiny_dust', 'small_dust') else ''
                form = 'gtceu:%s%s_%s' % (prefix, m, suffix.split('_')[-1])
                if form in self.items and self.pin(form, math.ceil(max(f * k, val.get('i:' + form, 0) if suffix == 'hot_ingot' else 0)),
                                                   'late-tier floor: %s' % m):
                    n.append(form)
        self.log.append('late-tier floors pinned: %d' % len(n))

    def game_roots(self):
        """Items and fluids the dumped game left at 0 although a recipe makes them from inputs it valued: the game can't
        map that recipe (an output carrying data components, a smithing upgrade, a dyed GT tool) or its GT mapper's
        share split gives that output nothing (some byproducts of distillation and separation). Only those roots are
        pinned (at this model's value; frontier(), game_zero_pins()): what is 0 only because an input was 0 is left to
        recipes, and is pinned on a later re-run only if it is still 0 once its inputs have values. game_zero.json keeps
        them, so a re-run from a dump in which they are pinned (and so valued) gives the same pins."""
        zero = lambda n: (n.startswith('i:') and self.items.get(n[2:], 1) == 0) or (
            n.startswith('f:') and n[2:] != 'minecraft:water' and self.fluids.get(n[2:], (None, 1))[1] == 0)
        members = defaultdict(list)
        for out, _, ing, src in self.cost.conv:
            if out.startswith('g:'):
                members[out].append(next(iter(ing)))
        node_zero = lambda n: all(zero(m) for m in members[n]) if n.startswith('g:') else zero(n)
        roots = set()
        for out, _, ing, src in self.cost.conv:
            if zero(out) and ing and not any(node_zero(k) for k in ing):
                roots.add(out)
        self.game_zero |= {n[2:] for n in roots if n.startswith('i:') and n != 'i:minecraft:air'}
        self.game_zero_fluids |= {n[2:] for n in roots if n.startswith('f:')}
        self.game_zero -= self.unpinned_items
        self.game_zero_fluids -= self.unpinned_fluids
        self.log.append('items and fluids the game leaves at 0 from valued inputs (roots): %d this dump, %d kept' % (
            len(roots), len(self.game_zero) + len(self.game_zero_fluids)))

    def game_zero_pins(self, val):
        """The game's roots (game_roots(): items and fluids it leaves at 0 although a recipe makes them from valued
        inputs, and tiny dusts it floors to 0) that frontier() hasn't pinned yet, at the model's value (at least 1)."""
        # a tiny or small form is worth its share of what it packs into (9 tiny dusts -> 1 dust)
        packs = {}
        for r in self.recipes:
            ids = {i for x in r['i'] for i in x['ids']}
            if len(ids) == 1 and r['o'] and len(r['o'][0]['ids']) == 1 and r['type'] == 'minecraft:crafting':
                packs[next(iter(ids))] = (r['o'][0]['ids'][0], r['o'][0]['n'] / sum(x['n'] for x in r['i']))
        n = 0
        for item in sorted(self.game_zero):
            if item in self.pins or item in self.hand['items']:
                continue
            v = val.get('i:' + item)
            sub = re.match(r'^([^:]+):(small|tiny)_(.+_dust)$', item)
            if sub and (self.items.get(sub.group(1) + ':' + sub.group(3)) or 0) >= (4 if sub.group(2) == 'small' else 9) \
                    and sub.group(1) + ':' + sub.group(3) not in self.pins:
                # the game values a small or tiny dust at its share of its dust (Prestige mod v0.10.0), so it is not at
                # 0 and a kept pin would only lag behind its dust (#63: tiny sodium dust at 39 once sodium fell to 65)
                continue
            if item in packs:
                big, k = packs[item]
                # the big form's pin, else what the game makes it for (the dump), else the model's value
                bv = self.pins.get(big, (None,))[0] or self.items.get(big) or val.get('i:' + big)
                if bv:
                    v = bv * k
            if v and self.pin(item, max(1, math.floor(v)), 'the game leaves it at 0: pinned at its model value'):
                n += 1
        for f in sorted(self.game_zero_fluids):
            v = val.get('f:' + f)
            if f not in self.listed and v:
                self.listed[f] = max(1, math.floor(v))
                self.fluid_reasons[f] = 'the game leaves it at 0: its model value'
                n += 1
        self.log.append('items and fluids the game leaves at 0, pinned: %d' % n)

    def decomposition_floor_pins(self):
        """An item no Main route makes (only ever a Byproduct, such as platinum sludge residue) and that the game leaves
        at 0, so it is pinned, is pinned at no less than what its decomposition gives when every output of that
        decomposition is pinned: (outputs - EU - machine time) per item, rounded up (#102). Below that, breaking it
        down gains, and nothing may lower the pinned outputs."""
        eu_price, eu, rates = self.game.eu_price, self.game.eu, self.game.time_rate
        main = set()
        for r in self.recipes:
            if not r.get('gt') or 'decomposition_' in r['id'] or (r.get('cat') or '').endswith('_recycling'):
                continue
            g = [x for x in r['o'] if x['ch'] >= x['mx']]
            if g and len(g[0]['ids']) == 1:
                u = mat_unit(g[0]['ids'][0])
                if u and any(mat_unit(i) and mat_unit(i)[0] == u[0] for x in r['i'] for i in x['ids']):
                    continue  # packing or another form of the same material: not a Main route
                main.add(g[0]['ids'][0])
        fixed = self.fixed()
        n = []
        for r in self.recipes:
            if not r.get('gt') or 'decomposition_' not in r['id'] or [x for x in r['fi'] if x['ch'] > 0] or r['fo']:
                continue
            ins = [x for x in r['i'] if x['ch'] > 0]
            if len(ins) != 1 or len(ins[0]['ids']) != 1:
                continue
            item = ins[0]['ids'][0]
            u = mat_unit(item)
            if item in main or not self.pins.get(item, (0, ''))[1].startswith('the game leaves it at 0') or not r['o']:
                continue
            tot = 0.0
            for x in r['o']:
                v = None
                if len(x['ids']) == 1:
                    i = x['ids'][0]
                    v = self.pins[i][0] if i in self.pins else self.hand['items'].get(i, fixed.get('i:' + i))
                if v is None:
                    break
                tot += v * x['n'] * x['ch'] / x['mx']
            else:
                tot -= sum(c[2] for c in (recipe_energy(r, eu, eu_price), recipe_time(r, rates)) if c)
                floor = math.ceil(tot / ins[0]['n'] - 1e-9)
                if floor > self.pins[item][0] and self.pin(item, floor, 'the game leaves it at 0, and %s gives this' % r['id']):
                    n.append('%s %d' % (item, floor))
        self.log.append('byproducts pinned at what their decomposition gives: %s' % (', '.join(n) or 'none'))

    def frontier(self, max_rounds=3000):
        """Value items and fluids still at 0 in the model at the ingredient cost of a recipe its game mode can't map,
        one step at a time, so that everything made from them is valued too (model_values: not written)."""
        total = 0
        for rnd in range(max_rounds):
            val = self.solve()
            new = {}
            for out, cnt, ing, src in self.cost.conv:
                if out in val or not ing or out.startswith('g:') or out[2:] in self.hand['items']:
                    continue
                tot = 0.0
                for k, a in ing.items():
                    x = val.get(k)
                    if k.startswith('g:'):
                        x = self._group_value(val, k)  # the cost model's groups: worth the cheapest valued member
                    if x is None:
                        break
                    tot += a * x
                else:
                    if tot <= 0:
                        continue
                    cost = tot / cnt
                    if out not in new or cost < new[out][0]:
                        new[out] = (cost, src)
            if not new:
                break
            for out, (cost, src) in new.items():
                v = max(1, math.floor(cost + 1e-9))
                if out.startswith('f:') and out[2:] in self.game_zero_fluids:
                    self.listed[out[2:]] = v
                    self.fluid_reasons[out[2:]] = 'the game leaves it at 0: ingredient cost of %s' % src
                elif out.startswith('i:') and out[2:] in self.game_zero:
                    self.pin(out[2:], v, 'the game leaves it at 0: ingredient cost of %s%s' % (
                        src, ' (below 1 EMC, rounded up)' if cost < 1 else ''))
                else:
                    self.model_values[out] = v
            total += len(new)
        self.log.append('items and fluids the game derives but the model can\'t, valued at a recipe\'s ingredient cost: '
                        '%d in %d rounds' % (total, rnd + 1))

    def _group_value(self, val, g):
        vs = [val[m] for m in self.cost_groups.get(g, ()) if m in val]
        return min(vs) if vs else None

    def source_fluids(self):
        return sorted({v[0] for v in self.fluids.values()} - {'minecraft:empty'})

    def bucket_pins(self, val):
        """A filled bucket is worth the empty bucket plus its fluid: the listed value, else what the game derives for
        it (the dump's FLUIDDUMP value: the Prestige mod publishes the value its GT recipe mapper derives for an
        unlisted fluid), else this model's. ProjectE can't map a filled bucket, so each is pinned."""
        empty = val.get('i:' + BUCKET)
        n, unvalued = 0, []
        for f, (src, dumped, bucket) in sorted(self.fluids.items()):
            if f != src or f == 'minecraft:empty':
                continue
            v = self.listed.get(f)
            if v is None:
                v = dumped or math.floor(val.get('f:' + f, 0) + 1e-9)
            if not v and f not in self.listed:
                unvalued.append(f)
                continue
            if bucket and bucket not in (BUCKET, 'minecraft:air') and self.pin(bucket, empty + v, 'empty bucket + %s' % f):
                n += 1
        self.unvalued_fluids = unvalued
        self.log.append('filled buckets pinned: %d' % n)

    def floor_fluids(self):
        """A floored material's molten fluid and plasma are listed at its floor, 144 mB per ingot, so parts cast from
        them don't undercut the floored ingot (hand_values.json floors)."""
        n = []
        sources = set(self.source_fluids())
        for m, floor in sorted(self.floors.items()):
            for f in ('gtceu:' + m, 'gtceu:%s_plasma' % m):
                if f in sources:
                    self.listed[f] = math.ceil(floor * 1000 / 144)
                    self.fluid_reasons[f] = 'late-tier floor (144 mB per ingot)'
                    n.append(f)
        self.log.append('floored molten fluids and plasmas listed: %d' % len(n))

    def free_fluids(self):
        """Fluids GT makes from nothing or from water alone (gas collectors, the air scrubber, water electrolysis):
        none is listed (WATER_FORMS is empty since ADR-0010); the game prices them from their recipes' EU and machine
        time (see the comment on WATER_FORMS)."""
        tiers = {}
        src = lambda i: self.fluids.get(i, (i,))[0]
        for r in self.recipes:
            if not r.get('gt') or any(x['ch'] > 0 and x.get('cu') != 'IntCircuitIngredient'
                                      and not (x.get('cu') or '').endswith('IntCircuitIngredient') for x in r['i']):
                continue
            if not all(any(src(i) == 'minecraft:water' for i in x['ids']) for x in r['fi'] if x['ch'] > 0):
                continue
            for x in r['fo']:
                if x['ch'] >= x['mx'] and len(x['ids']) == 1:
                    f = src(x['ids'][0])
                    if f != 'minecraft:water':
                        tiers[f] = min(tiers.get(f, 99), max(1, r.get('t') or 1))
        self.free_tiers = tiers
        n = []
        for f, t in sorted(tiers.items()):
            if f in self.hand['fluids'] or f not in WATER_FORMS:
                continue
            self.listed[f] = WATER_FORMS[f]
            self.fluid_reasons[f] = 'water in another form'
            n.append('%s %d' % (f, WATER_FORMS[f]))
        left = sorted(f for f in tiers if f not in WATER_FORMS and f not in self.hand['fluids'])
        # This model has no share split, so it can't price these gases as the game does (it would give oxygen a plasma
        # generator's whole cost): it takes the value the game derives for them, and for the gases made from them that
        # the Pack used to list (GAME_VALUED_FLUIDS), from the dump. Not written: the game derives them.
        self.game_fluids = {f: self.fluids[f][1] for f in left + GAME_VALUED_FLUIDS
                            if f in self.fluids and self.fluids[f][1] > 0}
        self.log.append('water in another form, listed: %s; free fluids left to the game: %s; game values this model '
                        'uses for gases: %s' % (', '.join(n), ', '.join(left), ', '.join(
                            '%s %d' % kv for kv in sorted(self.game_fluids.items()))))

    def recipe_cost_fluids(self):
        """Fluids hand_values.json lists at a recipe's cost (fluids_at_recipe_cost: the gases from air, #81, #63): each
        recipe named makes some of them, and its cost (the consumed fluids at their listed value, else what the game
        derives for them, from the dump, plus the machine time and EU, less the other listed fluids and the items it
        also gives) is split across the ones it makes by amount, so each gets the same price per 1000 mB and none
        carries the others for nothing. A fluid takes the cheapest of its recipes. Runs after free_fluids(), which lists
        the free inputs."""
        src = lambda i: self.fluids.get(i, (i,))[0]
        fluid = lambda i: self.listed.get(src(i), self.fluids.get(src(i), (None, 0))[1] or 0)
        rates, prices, eu = time_rates(), eu_prices(), load_eu()
        by_id = {r['id']: r for r in self.recipes}
        listed = self.hand.get('fluids_at_recipe_cost', {}).get('fluids', {})
        per_bucket = {}
        for rid in sorted({rid for rids in listed.values() for rid in rids}):
            r = by_id[rid]
            assert not [x for x in r['i'] if x['ch'] > 0], 'item inputs are not costed: %s' % rid
            cost = sum(fluid(x['ids'][0]) * x['n'] / 1000 for x in r['fi'] if x['ch'] > 0)
            cost += sum((c or (0, 0, 0))[2] for c in (recipe_time(r, rates), recipe_energy(r, eu, prices)))
            amount = 0
            for x in r['fo']:
                k = x['n'] * x['ch'] / x['mx'] / 1000
                f = src(x['ids'][0])
                if f in listed and rid in listed[f]:
                    amount += k
                else:
                    cost -= self.listed.get(f, 0) * k
            cost -= sum((self.items.get(x['ids'][0]) or 0) * x['n'] * x['ch'] / x['mx'] for x in r['o'])
            per_bucket[rid] = cost / amount
        n = []
        for f, rids in sorted(listed.items()):
            cost, rid = min((per_bucket[rid], rid) for rid in rids)
            self.listed[f] = max(1, math.floor(cost))
            self.fluid_reasons[f] = 'recipe cost of %s' % rid
            n.append('%s %d (%s)' % (f, self.listed[f], ', '.join('%s %.0f' % (r, per_bucket[r]) for r in rids)))
        self.log.append('fluids listed at a recipe\'s cost: %s' % '; '.join(n))

    def unobtainable_materials(self, val):
        """A material dust still at 0 after everything above has no recipe that makes it from anything valued (GT
        registers materials this Pack never generates, such as damascus steel). Its dust gets its rarity price, or the
        rarity cap when no Run ever turns it up, so everything made from it is derived; it is never obtained, so the
        value is never used."""
        cap = max(self.rarity.values())
        n = []
        for item in sorted(self.items):
            if not (item.startswith('gtceu:') and item.endswith('_dust')) or val.get('i:' + item):
                continue
            m = item[6:-5]
            if m.startswith(('small_', 'tiny_', 'impure_', 'pure_')):
                continue
            if self.pin(item, self.rarity.get(m, cap), 'unobtainable material %s: rarity price or cap' % m):
                n.append(m)
        self.log.append('dusts of materials nothing makes, at their rarity price or the cap: %s' % ' '.join(n))

    def smelted_ores(self, val):
        """Ores GT has no macerator recipe for (vanilla nether quartz ore, ancient debris) are worth what smelting
        them gives."""
        n = []
        for item in self.tags.get('c:ores', []):
            if val.get('i:' + item):
                continue
            v = self.smelt_floor(val, item)
            if v and self.pin(item, v, 'ore without a macerator recipe: what smelting it gives'):
                n.append(item)
        self.log.append('ores valued at their smelting product: %s' % ' '.join(n))

    def sub_unit(self):
        """ProjectE floors values at the end, so an item whose cheapest recipe costs less than 1 EMC (a slab cut
        from 1-EMC stone, glass from sand and a whiff of oxygen) ends up at 0. Pin those at 1: an item this model costs
        below 5 that the game shows at 0. Never one the game derives at 1 or more by itself (#63: calcium hydroxide,
        which this model costs at 1 from a byproduct's remainder, was pinned at 1 while the game derives 42 from
        quicklime and water, and its electrolysis gained 218): a pin below the game's own value is a loop.

        The evidence is a dump taken without these pins (GEN_NO_SUB_UNIT=1 python3 generate.py --write, then a smoke
        dump): a pinned item's later dumps only show its pin, so the items such a dump showed at 0 are kept in
        game_zero.json ('sub_unit') and stay pinned until a dump without the pin shows the game deriving them. An item
        new since then is pinned only when the dump in hand shows it at 0."""
        n = 0
        if os.environ.get('GEN_NO_SUB_UNIT'):
            self.log.append('items whose cheapest recipe costs less than 1 EMC: not pinned (GEN_NO_SUB_UNIT)')
            return
        for _ in range(20):
            val = self.solve()

            def from_dust(k):
                # A small or tiny dust is a quarter or a ninth of its dust in the game (#63: crafting them back no longer
                # sets the dust's price), so it needs no pin while the game values its dust at 4 or 9 or more.
                m = re.match(r'i:([^:]+):(small|tiny)_(.+_dust)$', k)
                if not m:
                    return False
                dust = self.items.get(m.group(1) + ':' + m.group(3))
                return dust is not None and dust >= (4 if m.group(2) == 'small' else 9)

            def is_low(k, v):
                if from_dust(k) or v >= 5:
                    return False
                item = k[2:]
                g = self.items.get(item)
                if g is not None and PREVIOUS_PINS.get(item) == g:
                    # The dump shows only last run's pin: kept if a dump without it showed the item at 0.
                    return item in self.sub_unit_kept
                return g is None or g < 1
            low = [k for k, v in val.items() if k.startswith('i:') and is_low(k, v)
                   and k[2:] not in self.hand['items'] and k[2:] not in self.pins]
            if not low:
                break
            for k in low:
                if self.pin(k[2:], max(1, math.floor(val[k])), 'cheapest recipe costs %.3g EMC' % val[k]):
                    n += 1
        self.log.append('items whose cheapest recipe costs less than 1 EMC (the game shows them at 0), pinned at 1: %d' % n)

    def cycle_pins(self, val):
        """Items in a recipe cycle whose byproduct fluid is subtracted on every pass (magnesite -> magnesia + CO2 ->
        magnesite): ProjectE floors on each pass, so the game drives their value down to 1 or 2 EMC. hand_values.json
        lists them; they are pinned at what this model derives for them."""
        for item in self.hand.get('pin_at_derived_value', {}).get('items', []):
            v = val.get('i:' + item)
            if v and v >= 1:
                self.pin(item, math.floor(v), 'recipe cycle the game floors to nothing: pinned at its derived value')
        self.log.append('recipe-cycle items pinned at their derived value: %s' % ' '.join(
            self.hand.get('pin_at_derived_value', {}).get('items', [])))

    PRUNABLE = ('unobtainable', 'cheapest recipe')

    def prune(self):
        """Drop the pins of items the game can now derive by itself (at 2 EMC or more): a pin is only for what
        nothing else values, and a stale pin above a cheaper route is an exploit."""
        prunable = {k for k, (_, why) in self.pins.items() if why.startswith(self.PRUNABLE)}
        fixed = {k: v for k, v in self.fixed().items() if not (k.startswith('i:') and k[2:] in prunable)}
        val = self.game.solve(fixed)
        dropped = [k for k in prunable if val.get('i:' + k, 0) >= 2]
        for k in dropped:
            del self.pins[k]
        self.log.append('pins dropped because the game derives the item: %d' % len(dropped))

    def one_pass(self):
        self.pins = {}
        self.models()
        if not hasattr(self, 'units'):
            # Material units are fixed on the first pass, from ProjectE's and the hand values only (no pins, no
            # derived fluids), so an ore's value never feeds back into a unit.
            self.base_val = self.solve()
            self.material_units(self.base_val)
        self.unit_pins()
        self.floor_pins(self.solve())  # before anything is pinned at an ingredient cost, so those follow the floors
        self.rock_pins(self.solve())
        self.recipe_ceilings()  # once the units, floors and rocks are pinned; before the ores that yield the units
        self.rock_pins(self.solve())  # again: a rock's byproducts may have been lowered
        self.ore_pins(self.solve())
        self.frontier()
        self.unobtainable_materials(self.solve())
        self.frontier()
        self.smelted_ores(self.solve())
        self.frontier()
        self.prune()
        self.processing_pins(self.solve())
        self.raw_block_pins()
        self.cycle_pins(self.solve())
        self.game_zero_pins(self.solve())
        self.decomposition_floor_pins()
        self.sub_unit()

    def run(self):
        """One pass: the listed fluids are the hand-set ones, the free fluids and the floored molten fluids; every
        other fluid is left to the Prestige mod's GT recipe mapper, which derives it from its recipes (#72)."""
        self.free_fluids()
        self.recipe_cost_fluids()
        self.floor_fluids()
        self.models()
        self.game_roots()
        self.game_zero = {k for k in self.game_zero if k in self.items and k != 'minecraft:air'}
        self.one_pass()
        # R1 again on the finished model (#63): a route through another material's product only shows as
        # independent of the material once everything else is pinned (salt from sodium and chlorine: sodium has
        # cheaper sources than salt). A new ceiling is kept and the pass re-run, so the ores that yield it follow.
        before = dict(self.ceilings)
        self.ceilings_moved = False
        self.recipe_ceilings()
        if self.ceilings != before or self.ceilings_moved:
            self.one_pass()
        self.models()
        self.bucket_pins(self.solve())
        self.log.append('fluids nothing values (allow-listed): %s' % ' '.join(self.unvalued_fluids))
        return self.solve()

CUSTOM_EMC_COMMENT = (
    "Mc-incremental EMC values (#41, #47, #55, #59, #68, #72, #81). GENERATED by docs/research/emc-pricing/generate.py "
    "from hand_values.json, rarity.json and ore_yields.json there: do not edit by hand, edit those and re-run it. "
    "ProjectE applies this file after its datapack defaults, so these values win. It pins only what no recipe can make "
    "from cheaper things (#72): hand values, every raw material's unit on its dust or gem (rarity or ProjectE's "
    "defaults, or a GT recipe's cost when one makes it for less, #63; ingots, plates and blocks derive from it, #81), the late-tier floors, rocks and every ore-processing form "
    "at their expected yield (a raw ore block at 9 raw ores), what the game can't derive (pinned at a recipe's "
    "ingredient cost), filled buckets (empty bucket + fluid), and the ProjectE tag defaults the Pack overrides (nether "
    "star). ProjectE and the Prestige mod's GT recipe mapper derive everything else. The Transmutation "
    "Tablet is 0: the Prestige mod hands it out. See docs/pocs/poc-1.md.")
FLUIDS_COMMENT = (
    "EMC per 1000 mB of the fluids the Pack lists, for the Prestige mod (ProjectE can't hold fluid values) and its GT "
    "recipe mapper. GENERATED by docs/research/emc-pricing/generate.py: edit hand_values.json there and re-run it. Water "
    "is the one free fluid. Lava and milk are ProjectE's bucket values minus the empty bucket, steam is nominal "
    "(distilled water and ice derive from their routes); a floored material's molten fluid is its floor per 144 mB. Every other fluid is unlisted: "
    "the GT recipe mapper derives it from its recipes (#72), the gases GT makes from nothing or water alone from their "
    "recipes' EU and machine time (#63). A filled bucket is worth the empty bucket plus its fluid (custom_emc.json).")


def write(g):
    entries = dict(g.hand['items'])
    entries.update({k: v for k, (v, _) in g.pins.items()})
    lines = ['  {"id": %s, "emc": %d}' % (json.dumps(k), v) for k, v in sorted(entries.items())]
    # Tags ProjectE's own defaults pin that must follow an item's new value (owner decision 5: c:nether_stars).
    tags = dict(g.hand.get('tags', {}).get('tags', {}))
    lines += ['  {"tag": %s, "emc": %d}' % (json.dumps(k), v) for k, v in sorted(tags.items())]
    with open(CUSTOM_EMC, 'w') as f:
        f.write('{\n "comment": %s,\n "entries": [\n%s\n ]\n}\n' % (json.dumps(CUSTOM_EMC_COMMENT), ',\n'.join(lines)))
    fl = ['  %s: %d' % (json.dumps(k), v) for k, v in sorted(g.listed.items())]
    with open(FLUIDS, 'w') as f:
        f.write('{\n "comment": %s,\n "emc_per_1000_mb": {\n%s\n }\n}\n' % (json.dumps(FLUIDS_COMMENT), ',\n'.join(fl)))
    zero = sorted(k for k, (_, why) in g.pins.items() if why.startswith('the game leaves it at 0'))
    with open(os.path.join(HERE, 'game_zero.json'), 'w') as f:
        json.dump({'comment': 'Generated by generate.py: items and fluids a dump showed at 0 EMC although a recipe makes '
                              'them from inputs the game valued (the game can\'t map that recipe, its share split gives '
                              'them nothing, or it floors a tiny dust), pinned at their model value. Kept so re-runs '
                              'are stable.',
                   'items': zero, 'fluids': sorted(f for f in g.game_zero_fluids if f in g.listed),
                   'materials_comment': 'Rarity-priced materials a dump showed the game making for less through '
                                        'another form (#81), left to recipes, at the unit value first found.',
                   'materials': dict(sorted(g.route_units.items())),
                   'ceilings_comment': 'Rarity-priced materials a GT recipe makes for less (#63 R1, recipe_ceilings()), '
                                       'pinned at that recipe\'s cost as first found.',
                   'ceilings': dict(sorted(g.ceilings.items())),
                   'fresh_ceilings_comment': 'R1 ceilings from decompositions and joint main routes (#63), recomputed '
                                             'from each dump; a new value within 3% of the last keeps it.',
                   'fresh_ceilings': dict(sorted(g.fresh_ceilings.items())),
                   'decomposition_floors_comment': 'Units raised to what decomposing them gives (#99, recipe_consistency()); '
                                                   'a new floor within 10% of the last keeps it.',
                   'decomposition_floors': {m: v for m, (v, w) in sorted(g.units.items()) if w == 'decomposition floor'},
                   'sub_unit_comment': 'Items a dump taken without sub_unit() pins showed at 0 (#63), pinned at 1; '
                                       'kept while later dumps show only the pin.',
                   'sub_unit': sorted(k for k, (_, why) in g.pins.items() if why.startswith('cheapest recipe costs'))},
                  f, indent=1)
        f.write('\n')
    print('wrote %d item values to %s and %d fluid values to %s' % (len(lines), CUSTOM_EMC, len(fl), FLUIDS))


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    if len(args) > 2:
        sys.exit(__doc__)
    g = Generator(args[0] if args else os.path.join(HERE, 'dump.txt.xz'),
                  args[1] if len(args) > 1 else os.path.join(HERE, 'projecte_defaults'))
    val = g.run()
    for l in g.log:
        print(l)
    zero = sorted(k for k in g.items if k != 'minecraft:air' and val.get('i:' + k, 0) < 1)
    print('items the model leaves at 0 (the smoke test allow-lists the unobtainable ones): %d' % len(zero))
    if '--write' in argv:
        write(g)
    if os.environ.get('GEN_OUT'):
        json.dump({'zero': zero, 'pins': g.pins, 'units': g.units, 'listed': g.listed,
                   'val': {k: v for k, v in val.items() if not k.startswith('g:')}}, open(os.environ['GEN_OUT'], 'w'))


if __name__ == '__main__':
    main(sys.argv[1:])
