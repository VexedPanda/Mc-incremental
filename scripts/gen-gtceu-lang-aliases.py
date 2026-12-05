#!/usr/bin/env python3
"""Alias lang keys GTCEu looks up but doesn't ship to GTCEu's own English text for them.

WORKAROUND: the pinned GTCEu snapshot (pack/mods/gtceu.pw.toml) has key-format mismatches, so players see raw
keys. Delete this script and the aliases it wrote once GTCEu fixes them. The mismatches (looked up <- shipped):
- EMI vein pages (OreVeinRecipeWidget.getOreName/getFluidName/getBedrockOreName) read
  `gtceu.jei.ore_vein.<path>`, `gtceu.jei.bedrock_fluid.<path>` and `gtceu.jei.bedrock_ore.<path>`; the lang
  datagen (IntegrationLang, ResourceLocation.toLanguageKey) writes `ore_vein.gtceu.<path>` and
  `bedrock_fluid.gtceu.<path>`.
- Smart Item Filter modes (SmartItemFilter$SmartFilteringMode.getTooltip) read
  `cover.smart_item_filter.filtering_mode.<mode>`; GTCEu ships `cover.item_smart_filter.filtering_mode.<mode>`.
- Medical-condition death messages: the damage types' message_id is `gtceu.medical_condition.<id>`, so the
  game reads `death.attack.gtceu.medical_condition.<id>`; GTCEu ships `death.attack.gtceu.medical_condition/<id>`.
- Multiblock tooltips listing extra recipe types (GTMultiMachines, GCYMMachines) read `gtceu.<recipe type>` for
  alloy_smelter, assembler, electric_furnace and packer; GTCEu ships `recipe_type.gtceu.<recipe type>`.
- The monitor's "no target" error (NoTargetException) reads `gtceu.computer_monitor_cover.error.no_target`;
  GTCEu ships `gtceu.provider.computer_monitor_cover.error.no_target`.

Every key GTCEu ships matching a source pattern is copied, value unchanged, to the key it is looked up by,
in pack/kubejs/assets/gtceu/lang/en_us.json. Nothing is written by hand: a looked-up key with no GTCEu source
has no alias. Other keys of the override (the recipe_category.gtceu.* names) keep their place
and order; the aliases follow them, sorted. Idempotent: run it again and nothing changes.

    python3 scripts/gen-gtceu-lang-aliases.py [path/to/gtceu.jar]

Without a jar path it downloads the jar from pack/mods/gtceu.pw.toml and checks its sha256. Afterwards run
`packwiz refresh` in pack/.
"""
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PW_TOML = os.path.join(ROOT, 'pack/mods/gtceu.pw.toml')
LANG = os.path.join(ROOT, 'pack/kubejs/assets/gtceu/lang/en_us.json')
JAR_LANG = 'assets/gtceu/lang/en_us.json'

# (pattern of the key GTCEu ships, the key GTCEu looks up; \1 is the pattern's group)
ALIASES = [
    (r'ore_vein\.gtceu\.([a-z0-9_]+)', r'gtceu.jei.ore_vein.\1'),
    (r'bedrock_fluid\.gtceu\.([a-z0-9_]+)', r'gtceu.jei.bedrock_fluid.\1'),
    (r'bedrock_ore\.gtceu\.([a-z0-9_]+)', r'gtceu.jei.bedrock_ore.\1'),
    (r'cover\.item_smart_filter\.filtering_mode\.([a-z0-9_]+)', r'cover.smart_item_filter.filtering_mode.\1'),
    (r'death\.attack\.gtceu\.medical_condition/([a-z0-9_]+)', r'death.attack.gtceu.medical_condition.\1'),
    (r'gtceu\.provider\.computer_monitor_cover\.error\.no_target', r'gtceu.computer_monitor_cover.error.no_target'),
    (r'recipe_type\.gtceu\.(alloy_smelter|assembler|electric_furnace|packer)', r'gtceu.\1'),
]


def read_jar():
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'rb') as f:
            return f.read()
    toml = open(PW_TOML).read()
    url = re.search(r'^url = "(.+)"$', toml, re.M).group(1)
    want = re.search(r'^hash = "([0-9a-f]+)"$', toml, re.M).group(1)
    with urllib.request.urlopen(url) as r:
        data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        sys.exit('sha256 mismatch for %s: got %s, want %s' % (url, got, want))
    return data


def main():
    with zipfile.ZipFile(io.BytesIO(read_jar())) as z:
        gt = json.loads(z.read(JAR_LANG).decode('utf-8'))
    with open(LANG, encoding='utf-8') as f:
        lang = json.load(f, object_pairs_hook=OrderedDict)

    groups = {}  # alias key -> (group, GTCEu's text)
    for src, dst in ALIASES:
        for k, v in gt.items():
            m = re.fullmatch(src, k)
            if m and m.expand(dst) not in gt:  # GTCEu already ships it: leave it to GTCEu
                groups[m.expand(dst)] = (dst, v)
    # Drop aliases from earlier runs (by the same patterns), then add the current ones after the other keys.
    dst_rx = [re.compile(re.escape(dst).replace(re.escape(r'\1'), re.search(r'\(.*\)', src).group(0) if '(' in src else ''))
              for src, dst in ALIASES]
    out = OrderedDict((k, v) for k, v in lang.items() if not any(r.fullmatch(k) for r in dst_rx))
    for k in sorted(groups):
        out[k] = groups[k][1]

    text = json.dumps(out, indent=2, ensure_ascii=False) + '\n'
    with open(LANG, 'w', encoding='utf-8') as f:
        f.write(text)
    for src, dst in ALIASES:
        print('%s <- %s: %d' % (dst, src.replace('\\', ''), sum(1 for g, _ in groups.values() if g == dst)))


if __name__ == '__main__':
    main()
