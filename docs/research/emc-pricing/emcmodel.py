"""Offline model of ProjectE's EMC mapping plus the Prestige mod's GT recipe mapper (VexedPanda/Mc-incremental#52).

Reads a server log with the dump.js lines (items with their EMC, fluids, item tags, every recipe) and solves the
value of every item and fluid from a set of fixed values the way ProjectE does: a node's value is its fixed value if
it has one, else the cheapest conversion whose ingredients all have values (kept as a fraction; the game floors it).

Two modes:
- 'game' reproduces what the running Pack does (checked against the dumped in-game values): ProjectE doesn't map
  crafting recipes that use a GT tool (hammer, file, wrench, ...), nor recipes whose output carries data components
  (it values that stack, not the plain item).
- 'cost' adds the fallback routes generate.py uses for what 'game' leaves unvalued: a GT tool used in crafting comes
  back (it only loses durability), so it isn't counted, and crafting recipes that make tools count; GT's
  decomposition and recycling recipes (electrolysis, centrifuging, macerating or arc-smelting a part) and the
  byproducts and chanced outputs of every GT recipe split their inputs' cost equally per output unit (an item, or
  1000 mB; chanced outputs at their expected amount). These are fallbacks, never cheaper routes: an equal split isn't a
  real cost, and splitting what another recipe composes would loop values down to nothing.
"""
import json, math, os, re, zipfile
from collections import defaultdict

PACK_CONVERSIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'pack', 'kubejs', 'data',
                                'projecte', 'pe_custom_conversions')
TOOL_TAG_PREFIX = 'gtceu:crafting_tools/'
BASIC_FORM = re.compile(r'(_ingot|_gem|_dust)$|^minecraft:(iron|gold|copper|netherite)_ingot$'
                        r'|^minecraft:(diamond|emerald|lapis_lazuli|quartz|amethyst_shard|coal|charcoal|redstone)$')
VANILLA_TYPES = ('minecraft:crafting', 'minecraft:smelting', 'minecraft:blasting', 'minecraft:smoking',
                 'minecraft:campfire_cooking', 'minecraft:stonecutting', 'minecraft:smithing')


def _lines(path):
    """A server log, or the committed dump.txt.xz."""
    if path.endswith('.xz'):
        import lzma
        return lzma.open(path, 'rt', encoding='utf-8', errors='replace')
    return open(path, encoding='utf-8', errors='replace')


TIER_NAMES = ['ULV', 'LV', 'MV', 'HV', 'EV', 'IV', 'LuV', 'ZPM', 'UV', 'UHV', 'UEV', 'UIV', 'UXV', 'OpV', 'MAX']


# The Prestige mod's built-in rates (v0.5.0, #71: always on, no config): GtRecipeEmcMapper.timeRate and euPrice.
# Time: 4 EMC per machine-second at LV, doubling every tier (ULV 2 ... MAX 32,768). EU price: the cheapest generator
# available by the tier (eu_price.py, rounded down to 4 significant figures), ULV to LuV; a tier past the end takes
# the last price.
BUILTIN_TIME_RATE = [2.0 * 2 ** t for t in range(len(TIER_NAMES))]
BUILTIN_EU_PRICE = [0.006317, 0.006317, 0.003192, 0.001235, 0.0004671, 0.0004584, 9.765625e-05]


def _per_tier(env, builtin):
    """{tier index: value} for one of the Prestige mod's per-tier EMC rates (#67, #71), or None when off (all 0). The
    environment variable wins, for sweeps: a number (every tier) or a JSON {tier name: value} (a tier left out takes
    its next lower listed tier's value; tiers below the first listed take 0), and 0 turns it off. Unset, the mod's
    built-in rates are used (BUILTIN_*: a list from ULV, a tier past its end taking the last value), so the committed
    outputs follow the game."""
    spec = os.environ.get(env)
    if spec:
        spec = json.loads(spec)
        if not isinstance(spec, dict):
            spec = {'ULV': spec}
        out, last = {}, 0.0
        for i, t in enumerate(TIER_NAMES):
            last = float(spec.get(t, last))
            out[i] = last
    else:
        out = {i: builtin[min(i, len(builtin) - 1)] for i in range(len(TIER_NAMES))}
    return out if any(out.values()) else None


def eu_prices():
    """Energy in EMC (#64, docs/research/energy-in-emc.md; built into the Prestige mod in #71): EMC per EU per tier, from
    EMC_EU_PRICE or the mod's built-in price (see _per_tier). Returns {tier index: price}, or None when off."""
    return _per_tier('EMC_EU_PRICE', BUILTIN_EU_PRICE)


def time_rates():
    """Time in EMC (#64, docs/research/time-in-emc.md; built into the Prestige mod in #71): R, the EMC per machine-second per tier,
    from EMC_TIME_RATE or the mod's built-in rate (see _per_tier). Returns {tier index: R}, or None when off."""
    return _per_tier('EMC_TIME_RATE', BUILTIN_TIME_RATE)


def recipe_time(r, rates):
    """(tier name, seconds per run, EMC of that time) for a GT recipe, or None when time isn't counted. The tier is the
    recipe's own (the dump's t, its EU/t voltage tier; ULV for recipes using no EU) and the duration its listed one:
    what the mapper would read, with no overclocking."""
    if not rates or not r.get('gt') or not r.get('d'):
        return None
    t = r['t'] if isinstance(r.get('t'), int) and 0 <= r['t'] < len(TIER_NAMES) else 0
    if not rates[t]:
        return None
    secs = r['d'] / 20
    return TIER_NAMES[t], secs, secs * rates[t]


def load_eu(path=None):
    """{recipe id: (EU consumed per run, EU produced per run, fusion start EU or None)} from dump_eu.js's EUDUMP lines
    (EMC_EU_DUMP, by default the committed eu.txt.xz)."""
    path = path or os.environ.get('EMC_EU_DUMP') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'eu.txt.xz')
    out = {}
    for line in _lines(path):
        i = line.find('EUDUMP {')
        if i >= 0:
            o = json.loads(line[i + 7:])
            out[o['id']] = (o.get('iv', 0) * o.get('ia', 0) * o['d'], o.get('ov', 0) * o.get('oa', 0) * o['d'], o.get('start'))
    return out


def recipe_energy(r, eu, prices):
    """(tier name, EU per run, EMC of that EU) for a GT recipe, or None when energy isn't counted or it uses none."""
    if not prices or not r.get('gt') or r['id'] not in eu or not eu[r['id']][0]:
        return None
    t = r['t'] if isinstance(r.get('t'), int) and 0 <= r['t'] < len(TIER_NAMES) else 0
    if not prices[t]:
        return None
    return TIER_NAMES[t], eu[r['id']][0], eu[r['id']][0] * prices[t]


def load_dump(path):
    """(items {id: in-game EMC}, fluids {id: (source id, listed value, bucket item)}, tags {tag: [ids]}, recipes [dict])."""
    items, fluids, tags, recipes = {}, {}, {}, []
    for line in _lines(path):
        i = line.find('EMCDUMP ')
        if i >= 0 and 'EMCDUMP-' not in line:
            _, k, v = line[i:].split()
            items[k] = int(v)
            continue
        i = line.find('FLUIDDUMP ')
        if i >= 0:
            p = line[i:].split()
            fluids[p[1]] = (p[2][4:], int(p[3]), p[4][7:] if len(p) > 4 else None)
            continue
        i = line.find('TAGDUMP ')
        if i >= 0 and 'TAGDUMP-' not in line:
            p = line[i:].rstrip('\n').split(' ', 2)
            tags[p[1]] = p[2].split(',') if len(p) > 2 and p[2] else []
            continue
        i = line.find('RDUMP {')
        if i >= 0:
            recipes.append(json.loads(line[i + 6:]))
    return items, fluids, tags, recipes


class Model:
    """Conversions (output node, output count, {ingredient node: amount}, recipe id) over nodes 'i:<item>',
    'f:<source fluid>' (1000 mB) and 'g:<n>' (an ingredient that accepts several items: worth its cheapest)."""

    def __init__(self, dump, listed, mode='game', pe_jar=None, chanced=False):
        self.items, self.fluids, self.tags, recipes = dump
        self.mode = mode
        # game mode only: also map a recipe with only chanced outputs (neither recycling nor decomposition), giving
        # each chanced output the whole cost over its expected amount. The Prestige mod (v0.11.0, #63) lets such a
        # recipe set the price of an output it makes for less than other routes value it (ash's magnesia), and never
        # values an output above that, so this is a route at most as cheap as the game's. Only generate.py's R1 uses
        # it, to see that a route doesn't run through the material's own products (magnesia from ash, not magnesite).
        self.chanced = chanced and mode == 'game'
        self.listed = listed  # fluid id -> EMC per 1000 mB, from fluid_emc files
        self.conv = []
        self.groups = {}
        self.tools = {i for t, ids in self.tags.items() if t.startswith(TOOL_TAG_PREFIX) for i in ids}
        self.skipped = defaultdict(int)
        self.fixed = {}
        # #64: a GT recipe's EU as an ingredient node 'e:<tier>' worth its EU price (the built-in rate, or EMC_EU_PRICE)
        self.eu_price = eu_prices()
        self.eu = load_eu() if self.eu_price else {}
        # #64: a GT recipe's machine time as an ingredient node 's:<tier>' worth its time rate (the built-in rate, or EMC_TIME_RATE)
        self.time_rate = time_rates()
        if pe_jar:
            self._load_pe_defaults(pe_jar)
        for r in recipes:
            why = self._add_gt(r) if r.get('gt') else self._add_vanilla(r)
            if why:
                self.skipped[why] += 1

    # ---- nodes ----
    def group(self, ids, kind='i'):
        ids = frozenset(ids)
        if len(ids) == 1:
            return kind + ':' + next(iter(ids))
        g = self.groups.get((kind, ids))
        if g is None:
            g = 'g:%d' % len(self.groups)
            self.groups[(kind, ids)] = g
            for m in ids:
                self.conv.append((g, 1, {kind + ':' + m: 1}, 'group'))
        return g

    def fluid_node(self, f):
        """1000 mB of a fluid's source; None when it is free (listed at 0, or unlisted water)."""
        src = self.fluids.get(f, (f,))[0]
        if src in self.listed:
            return None if self.listed[src] == 0 else 'f:' + src
        return None if src == 'minecraft:water' else 'f:' + src

    # ---- ProjectE's default values (its jar's pe_custom_conversions) ----
    def members(self, spec):
        if 'tag' in spec:
            return self.tags.get(spec['tag'], [])
        return [spec['id']] if 'id' in spec else []

    def _load_pe_defaults(self, src):
        """ProjectE's pe_custom_conversions: from its jar, or a directory of the extracted JSON files."""
        if os.path.isdir(src):
            files = {n: json.load(open(os.path.join(src, n))) for n in sorted(os.listdir(src)) if n.endswith('.json')}
        else:
            with zipfile.ZipFile(src) as z:
                names = sorted(n for n in z.namelist() if n.startswith('data/projecte/pe_custom_conversions/'))
                files = {os.path.basename(n): json.loads(z.read(n)) for n in names if n.endswith('.json')}
        # the Pack's own pe_custom_conversions datapack files (#81): one with "replace" replaces ProjectE's file of the
        # same name, as ProjectE merges them (metals.json keeps only ProjectE's vanilla metals)
        if os.path.isdir(PACK_CONVERSIONS):
            for n in sorted(os.listdir(PACK_CONVERSIONS)):
                if n.endswith('.json'):
                    d = json.load(open(os.path.join(PACK_CONVERSIONS, n)))
                    if d.get('replace') or n not in files:
                        files[n] = d
                    else:
                        raise SystemExit('merging a non-replacing pe_custom_conversions file is not modelled: %s' % n)
        for _, d in sorted(files.items()):
            for e in d.get('values', {}).get('before', []):
                for m in self.members(e):
                    self.fixed['i:' + m] = e['emc_value']
            # values.conversion entries are setValueFromConversion: the output is fixed at the conversion's cost
            for c in d.get('values', {}).get('conversion', []):
                tot = 0
                for x in c['ingredients']:
                    vs = [self.fixed.get('i:' + m) for m in self.members(x)]
                    vs = [v for v in vs if v]
                    tot += min(vs) * x.get('amount', 1) if vs else float('nan')
                if tot == tot:
                    for m in self.members(c['output']):
                        self.fixed['i:' + m] = tot // c.get('count', 1)
            for g in d.get('groups', {}).values():
                for c in g.get('conversions', []):
                    ing = {}
                    for x in c['ingredients']:
                        mem = self.members(x)
                        if not mem:
                            break
                        node = self.group(mem)
                        ing[node] = ing.get(node, 0) + x.get('amount', 1)
                    else:
                        for m in self.members(c['output']):
                            self.conv.append(('i:' + m, c.get('count', 1), ing, 'projecte default'))

    # ---- ProjectE's vanilla recipe mapper ----
    def _add_vanilla(self, r):
        if r['type'] == 'minecraft:smithing' and not r['i'] and r['o']:
            # The dump can't read a smithing recipe's ingredients. GT's netherite tools are its diamond tools
            # upgraded with a netherite ingot and an upgrade template (ProjectE doesn't map GT tools either way).
            out = r['o'][0]['ids'][0]
            if self.mode == 'cost' and r['id'].endswith('_smithing_transform_from_diamond') and 'netherite' in out:
                base = out.replace('netherite', 'diamond', 1)
                if base in self.items:
                    self.conv.append(('i:' + out, 1, {'i:' + base: 1, 'i:minecraft:netherite_ingot': 1,
                                                       'i:minecraft:netherite_upgrade_smithing_template': 1}, r['id']))
                    return None
            return 'smithing'
        if r['type'] not in VANILLA_TYPES or not r['o'] or not r['i']:
            return 'not mapped'
        out = r['o'][0]
        if out.get('c') and self.mode == 'game':
            return 'makes a stack with data components'  # ProjectE values that stack, not the plain item
        ing = defaultdict(float)
        tool = False
        for x in r['i']:
            ids = [i for i in x['ids'] if i != 'minecraft:air']
            if not ids:
                continue
            if all(i in self.tools for i in ids):
                # The Prestige mod v0.4.0 maps these when EU or time is counted (#67): the tool isn't consumed and the
                # craft takes no time. ProjectE alone doesn't map them.
                if self.mode == 'game' and not (self.time_rate or self.eu_price):
                    return 'uses a tool'
                tool = True
                continue  # a GT tool comes back damaged: not consumed
            ing[self.group(ids)] += x['n']
            if all(i.endswith('_bucket') and i != 'minecraft:bucket' for i in ids):
                ing['i:minecraft:bucket'] -= x['n']  # a filled bucket gives the bucket back
        if tool and self.mode == 'game' and ing.get('i:minecraft:bucket', 0) < 0:
            return 'uses a tool'  # the mapper skips tool crafts whose other ingredients leave something behind
        self.conv.append(('i:' + out['ids'][0], out['n'], dict(ing), r['id']))
        return None

    # ---- the Prestige mod's GT recipe mapper (GtRecipeEmcMapper) ----
    @staticmethod
    def _is_form_change(r):
        ins = [x for x in r['i'] if x['ch'] > 0]
        outs = [x for x in r['o'] + r['fo'] if x['ch'] >= x['mx']]
        return len(ins) == 1 and len(outs) == 1 and bool(ins[0]['ids']) and all(BASIC_FORM.search(i) for i in ins[0]['ids'])

    def gt_sides(self, r):
        """(inputs, outputs) as {node: amount in thousandths}, or a reason string when the mapper skips the recipe."""
        inp, out = defaultdict(int), defaultdict(int)
        for x in r['i']:
            if x['ch'] == 0 or x.get('cu') == 'IntCircuitIngredient':
                continue
            cu = (x.get('cu') or '').split('.')[-1]
            if cu.startswith('IntProvider') or cu.startswith('FluidContainer'):
                return 'custom ingredient'
            if not x['ids']:
                return 'empty ingredient'
            inp[self.group(x['ids'])] += x['n'] * 1000
        for x in r['fi']:
            if x['ch'] == 0:
                continue
            if x['cl'].split('.')[-1].startswith('IntProvider') or not x['ids']:
                return 'unsupported fluid'
            nodes = [self.fluid_node(f) for f in x['ids']]
            if any(n is None for n in nodes):
                continue
            inp[nodes[0] if len(set(nodes)) == 1 else self.group([n[2:] for n in nodes], 'f')] += x['n']
        for x in r['o']:
            if x['ch'] < x['mx']:
                continue
            if len(x['ids']) != 1:
                return 'ambiguous output'
            # an output carrying data components (a turbine rotor's material): the game values that stack and, since
            # the Prestige mod v0.11.0 (#63), the plain item at its cheapest such stack, which this models
            out['i:' + x['ids'][0]] += x['n'] * 1000
        for x in r['fo']:
            if x['ch'] < x['mx']:
                continue
            if x['cl'].split('.')[-1].startswith('IntProvider') or len(x['ids']) != 1:
                return 'unsupported fluid'
            n = self.fluid_node(x['ids'][0])
            if n is not None:
                out[n] += x['n']
        consumed = bool(inp)  # anything but free fluids (and catalysts) goes in
        for node in list(out):
            if node in inp:
                net = out.pop(node) - inp.pop(node)
                if net > 0:
                    out[node] = net
                elif net < 0:
                    inp[node] = -net
        if not out and (not (self.mode == 'cost' or self.chanced) or not any(x['ch'] < x['mx'] for x in r['o'])):
            return 'no output'
        if consumed and not inp:
            return 'consumes only what it makes'
        return inp, out

    def _add_gt(self, r):
        cat = r.get('cat') or ''
        recycling = cat.endswith('_recycling') and not self._is_form_change(r)
        if recycling and self.mode == 'game':
            return 'recycling'
        # In cost mode both are fallbacks: every output gets an equal share (below).
        decomposition = recycling or 'decomposition_' in r['id'].split(':', 1)[1]
        if decomposition and self.mode == 'game':
            return 'decomposition'
        sides = self.gt_sides(r)
        if isinstance(sides, str):
            return sides
        inp, out = sides
        # Like the mapper (Prestige mod v0.12.0, #63), a recipe consuming no material (a gas collector, water
        # electrolysis) still costs its EU and machine time; one with neither stays unvalued.
        energy = recipe_energy(r, self.eu, self.eu_price)
        if energy:
            inp['e:' + energy[0]] = int(round(energy[1] * 1000))  # thousandths, like the other amounts
        spent = recipe_time(r, self.time_rate)
        if spent:
            inp['s:' + spent[0]] = int(round(spent[1] * 1000))
        if not inp:
            return 'no consumed input'
        inp = {k: v for k, v in inp.items() if v}
        prim = next(iter(out), None)
        if self.chanced and prim is None:
            for x in r['o']:
                if 0 < x['ch'] < x['mx'] and len(x['ids']) == 1:
                    n = x['n'] * x['ch'] / x['mx']
                    self.conv.append(('i:' + x['ids'][0], n, {k: v / 1000 for k, v in inp.items()}, r['id'] + ' (chanced)'))
            return None
        if self.mode == 'cost':
            # Fallback costs for what the mapper doesn't value: the other guaranteed outputs (byproducts), chanced
            # outputs (at their expected amount), and every output of a decomposition. Each output unit (an item, or
            # 1000 mB of fluid) costs an equal share of the inputs.
            shares = dict(out)
            for x in r['o']:
                if x['ch'] < x['mx'] and len(x['ids']) == 1:
                    node = 'i:' + x['ids'][0]
                    shares[node] = shares.get(node, 0) + x['n'] * 1000 * x['ch'] / x['mx']
            units = sum(shares.values())
            for node, n in shares.items():
                if (node != prim or decomposition) and n > 0:
                    self.conv.append((node, n / 1000, {k: v * n / units / 1000 for k, v in inp.items()},
                                      r['id'] + ' (share)'))
            if decomposition or prim is None:
                return None
        amounts = dict(inp)
        for node, n in out.items():
            # the mapper subtracts byproduct fluids with an explicit value; an ingredient cost ('cost') doesn't
            if node != prim and node.startswith('f:') and node[2:] in self.listed and self.mode == 'game':
                amounts[node] = amounts.get(node, 0) - n
        amounts = {k: v for k, v in amounts.items() if v}
        g = out[prim]
        for v in amounts.values():
            g = math.gcd(g, abs(v))
        self.conv.append((prim, out[prim] // g, {k: v / g for k, v in amounts.items()}, r['id']))
        return None

    # ---- solving ----
    def solve(self, fixed, max_rounds=500):
        """node -> value: fixed values win; every other node takes its cheapest conversion. Values stay fractions, as
        in ProjectE, which floors them only at the end (so an item costing less than 1 EMC ends up at 0). A
        conversion with no ingredients, or one costing 0 or less, gives nothing."""
        val = {k: v for k, v in fixed.items() if v > 0}
        if self.eu_price:
            fixed = dict(fixed)
            for i, p in self.eu_price.items():
                if p > 0:
                    fixed['e:' + TIER_NAMES[i]] = val['e:' + TIER_NAMES[i]] = p
        if self.time_rate:
            fixed = dict(fixed)
            for i, p in self.time_rate.items():
                if p > 0:
                    fixed['s:' + TIER_NAMES[i]] = val['s:' + TIER_NAMES[i]] = p
        by_ing = defaultdict(list)
        for c in self.conv:
            for k in c[2]:
                by_ing[k].append(c)
        dirty = list(self.conv)
        for _ in range(max_rounds):
            if not dirty:
                break
            nxt = {}
            for c in dirty:
                out, cnt, ing, _src = c
                if out in fixed:
                    continue
                if not ing:
                    continue
                tot = 0.0
                for k, a in ing.items():
                    v = val.get(k)
                    if v is None:
                        break
                    tot += a * v
                else:
                    if tot <= 0:
                        continue
                    v = tot / cnt
                    if v < val.get(out, math.inf) * (1 - 1e-12):
                        val[out] = v
                        for c2 in by_ing[out]:
                            nxt[id(c2)] = c2
            dirty = list(nxt.values())
        return val

    def best(self, val, node):
        """The conversion that gives node its value, for explaining a result."""
        for c in self.conv:
            if c[0] != node:
                continue
            try:
                tot = sum(a * val[k] for k, a in c[2].items())
            except KeyError:
                continue
            if c[2] and tot > 0 and abs(tot / c[1] - val.get(node, -1)) <= 1e-9 * max(1, tot / c[1]):
                return c
        return None


def custom_emc_values(path, tags):
    """{node: value} from a custom_emc.json file (item ids and tags)."""
    fixed = {}
    for e in json.load(open(path))['entries']:
        for m in (tags.get(e['tag'], []) if 'tag' in e else [e['id']]):
            fixed['i:' + m] = e['emc']
    return fixed
