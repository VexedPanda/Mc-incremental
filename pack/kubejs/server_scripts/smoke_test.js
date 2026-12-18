// TEST-ONLY: server smoke test assertions, run by scripts/smoke-test.sh.
//
// Inert in normal play: it does nothing unless `smoke-test.json` exists in the
// server directory, which only scripts/smoke-test.sh writes. To strip it from
// player installs instead, add this path to pack/.packwizignore (the smoke test
// would then need to copy it into the server itself).
//
// Contract with scripts/smoke-test.sh: after the server has loaded (and a /reload
// has built ProjectE's EMC map), log exactly
// one of these lines, then stop the server:
//   SMOKE-TEST RESULT: PASS
//   SMOKE-TEST RESULT: FAIL
//
// Assertions check external outcomes in the running server (a recipe exists or
// not, an item is registered or not, an EMC value), never script internals.
// Each is { name, check(server) } where check returns true, or returns false /
// throws to fail.

// Paths (relative to the server directory) and classes used below.
const SMOKE_EMC_FILE = 'config/ProjectE/custom_emc.json'
const SMOKE_FLUID_EMC_FILE = 'kubejs/data/mcincremental_prestige/fluid_emc/fluids.json'
const SMOKE_GT_CONFIG = Java.loadClass('com.gregtechceu.gtceu.config.ConfigHolder')
const smokeGTRecipe = Java.loadClass('com.gregtechceu.gtceu.api.recipe.GTRecipe')
const smokeGTItemCap = Java.loadClass('com.gregtechceu.gtceu.api.capability.recipe.ItemRecipeCapability').CAP
const smokeEmcProxy = Java.loadClass('moze_intel.projecte.api.proxy.IEMCProxy')
const smokeItemInfo = Java.loadClass('moze_intel.projecte.api.ItemInfo')
const smokeRegistries = Java.loadClass('net.minecraft.core.registries.BuiltInRegistries')
const smokeRL = Java.loadClass('net.minecraft.resources.ResourceLocation')
const smokeFluidEmc = Java.loadClass('io.github.vexedpanda.mcincremental.prestige.emc.FluidEmc')
// The Prestige mod's GT recipe EMC mapper: its built-in per-tier time rate and EU price (since v0.5.0, #71)
const smokeGtMapper = Java.loadClass('io.github.vexedpanda.mcincremental.prestige.emc.gt.GtRecipeEmcMapper')
// GT voltage tiers, ULV to MAX
const SMOKE_GT_TIERS = 15
const smokeGTUtil = Java.loadClass('com.gregtechceu.gtceu.utils.GTUtil')

// Thresholds.
// The EMC data file has ~3,900 generated entries (#55); far fewer means it was truncated or mis-parsed.
const SMOKE_MIN_EMC_ENTRIES = 2000
// Lava plus the GT fluids must resolve to buckets (GT registers about 380), so the check can't pass vacuously.
const SMOKE_MIN_BUCKETS_CHECKED = 300
// #55: ProjectE's default emerald value (on the c:gems/emerald tag), back in force now nothing pins it.
const SMOKE_DEFAULT_EMERALD_EMC = 16384
// #55: at least this many GT ore blocks and raw ores must be compared with their material, so the
// ore-vs-ingot check can't pass vacuously (GT registers about 1,800).
const SMOKE_MIN_ORES_CHECKED = 1000
// #59: at least this many GT metals (an ingot and a dust) must be compared, so the dust = ingot check can't pass
// vacuously (GT registers about 150).
const SMOKE_MIN_METALS_CHECKED = 100
// #55: what may stay at 0 EMC. Every other registered item and fluid must have a value.
// Items no survival player can obtain, or that ProjectE values only through data components:
const SMOKE_ZERO_EMC_ITEMS = [
  /^minecraft:air$/,
  /^(?!minecraft:villager_spawn_egg$).*_spawn_egg$/,                 // creative only; the villager egg is craftable
  /^minecraft:(command_block|chain_command_block|repeating_command_block|command_block_minecart|structure_block|structure_void|jigsaw|barrier|light|debug_stick|knowledge_book)$/, // creative/technical
  /^gtceu:(creative_.*|test_mui|gui_module|portable_debug_scanner|(overworld|the_nether|the_end)_marker)$/, // GT creative/technical
  /^minecraft:(bedrock|end_portal_frame|spawner|trial_spawner|vault|budding_amethyst|reinforced_deepslate|farmland|frogspawn|petrified_oak_slab|player_head|bundle|infested_.*)$/, // no survival way to pick up (bundle: experimental)
  /^minecraft:(potion|splash_potion|lingering_potion|tipped_arrow|ominous_bottle)$/, // valued per potion content (data components), not as a bare item
  /^gtceu:.*_(energy_converter|solar_panel|item_passthrough_hatch|fluid_passthrough_hatch)$/, // GT ships no recipe for these
  /^gtceu:(uev|uiv|uxv|opv|max)_machine_casing$/,                    // GT ships no recipe beyond UHV
  /^gtceu:(atomic_casing|industrial_steam_casing|zero_point_module|compressed_clay|treated_wood_hanging_sign|sus_record|purple_drink)$/, // no recipe or loot
  /^gtceu:.*_(fluid_drilling_rig|bedrock_ore_miner)$/,               // recipes removed (#40, ADR-0005)
  /^projecte:(collector_mk[123]|tome)$/,                             // recipes removed (#40) / disabled
  /^gtceu:(bromine|mc_guffium_239|uu_matter|light_oil|natural_gas)_bucket$/ // buckets of the fluids below
]
// Fluids nothing in this Pack makes (no ore, no recipe; light oil and natural gas only come from bedrock fluid deposits,
// which only the removed Fluid Drilling Rig taps, and #72 retired natural gas's hand-set value). Raw oil is not one:
// GT generates raw oil sprouts in the overworld, so it is priced (#63).
const SMOKE_ZERO_EMC_FLUIDS = ['minecraft:empty', 'minecraft:water', 'gtceu:bromine', 'gtceu:mc_guffium_239',
  'gtceu:uu_matter', 'gtceu:light_oil', 'gtceu:natural_gas', 'gtceu:potion']
// #59: ProjectE tag defaults the Pack overrides (the nether star at its ingredient cost): only these tags may be pinned
// in the EMC data file. #81: ProjectE's defaults for GT metals and gems are gone (the Pack replaces its metals.json), so
// their tags aren't pinned either; #63: nor is the blaze rod's (the Pack's defaults.json drops it).
const SMOKE_OVERRIDDEN_TAGS = ['c:nether_stars']
// #81: metals whose ingots ProjectE's own metals.json priced at multiples of iron, which the Pack replaces
const SMOKE_PE_METALS = ['tin', 'lead', 'silver', 'nickel', 'osmium', 'platinum', 'bronze']
// How long to wait for ProjectE's EMC map after /reload before failing.
const SMOKE_EMC_WAIT_SECONDS = 60

// EMC helpers. getValue/getSellValue are overloaded, so Rhino needs the explicit method signature.
const smokeEmc = id => smokeEmcProxy.INSTANCE['getValue(moze_intel.projecte.api.ItemInfo)'](smokeItemInfo.fromStack(Item.of(id)))
const smokeSellEmc = id => smokeEmcProxy.INSTANCE['getSellValue(moze_intel.projecte.api.ItemInfo)'](smokeItemInfo.fromStack(Item.of(id)))

// Item ids a recipe outputs. GT machine recipes keep outputs in their own maps
// (getResultItem is empty for them); every other recipe type uses getResultItem.
const smokeRecipeOutputIds = (server, holder) => {
  var recipe = holder.value()
  var ids = []
  var addStack = stack => {
    if (!stack.isEmpty()) ids.push(String(smokeRegistries.ITEM.getKey(stack.getItem())))
  }
  if (recipe instanceof smokeGTRecipe) {
    [recipe.outputs, recipe.tickOutputs].forEach(map => {
      var contents = map.get(smokeGTItemCap)
      if (contents == null) return
      for (var i = 0; i < contents.size(); i++) {
        var stacks = contents.get(i).content().getItems()
        for (var j = 0; j < stacks.length; j++) addStack(stacks[j])
      }
    })
  } else {
    addStack(recipe.getResultItem(server.registryAccess()))
  }
  return ids
}
const smokeEachRecipe = (server, fn) => {
  var it = server.recipeManager.getRecipes().iterator()
  while (it.hasNext()) fn(it.next())
}

const SMOKE_TEST_ASSERTIONS = [
  {
    name: 'vanilla crafting table recipe exists',
    check: server => server.recipeManager.byKey('minecraft:crafting_table').isPresent()
  },
  {
    name: 'GT keeps vanilla ore gen (thin baseline): removeVanillaOreGen=false',
    check: () => SMOKE_GT_CONFIG.INSTANCE.worldgen.oreVeins.removeVanillaOreGen === false
  },
  {
    name: 'GT bedrock ore veins off: doBedrockOres=false',
    check: () => SMOKE_GT_CONFIG.INSTANCE.machines.doBedrockOres === false
  },

  // --- #40: no free resource generation (ADR-0005) ---
  // Removals match recipe ids by substring, so a wrong id format can't pass vacuously.
  {
    name: '#40 no Fluid Drilling Rig recipe',
    check: server => !server.recipeManager.getRecipeIds().anyMatch(id => String(id).includes('fluid_drilling_rig'))
  },
  {
    name: '#40 no Bedrock Ore Miner recipe (GT ships none; guard)',
    check: server => !server.recipeManager.getRecipeIds().anyMatch(id => String(id).includes('bedrock_ore_miner'))
  },
  {
    name: '#40 no stone_dust_separation recipe',
    check: server => !server.recipeManager.getRecipeIds().anyMatch(id => String(id).includes('stone_dust_separation'))
  },
  {
    name: '#40 no ProjectE Energy Collector recipe',
    check: server => !server.recipeManager.getRecipeIds().anyMatch(id => String(id).includes('collector_mk'))
  },
  {
    name: '#40 no recipe of any type outputs a free-resource item (FREE_RESOURCE_ITEMS)',
    check: server => {
      // Guard against a vacuous pass: the output reader must see a vanilla and a GT output.
      var probe = (id, item) => {
        var holder = server.recipeManager.byKey(id)
        if (!holder.isPresent() || smokeRecipeOutputIds(server, holder.get()).indexOf(item) < 0) throw 'cannot read outputs of ' + id
      }
      probe('minecraft:crafting_table', 'minecraft:crafting_table')
      probe('gtceu:rock_breaker/cobblestone', 'minecraft:cobblestone')
      var banned = global.FREE_RESOURCE_ITEMS.map(id => String(id))
      var found = []
      smokeEachRecipe(server, holder => {
        smokeRecipeOutputIds(server, holder).forEach(id => {
          if (banned.indexOf(id) >= 0) found.push(String(holder.id()) + ' -> ' + id)
        })
      })
      if (found.length > 0) throw found.join(', ')
      return true
    }
  },
  {
    name: '#40 GT Rock Breaker outputs stone variants only (no ore, raw ore, crushed ore or dust)',
    check: server => {
      var checked = 0
      var bad = []
      smokeEachRecipe(server, holder => {
        if (String(holder.id()).indexOf('gtceu:rock_breaker/') !== 0) return
        checked++
        smokeRecipeOutputIds(server, holder).forEach(id => {
          if (/(^|[:_])(ore|ores|raw|crushed|purified|impure)(_|$)|dust/.test(id)) bad.push(String(holder.id()) + ' -> ' + id)
        })
      })
      if (checked === 0) throw 'no rock_breaker recipes found'
      if (bad.length > 0) throw bad.join(', ')
      return true
    }
  },
  {
    name: '#40 no chunk loader or power flower items registered',
    check: server => !Item.getTypeList().some(id => /chunk_?load|power_?flower/.test(String(id)))
  },
  {
    name: '#40 air: GT Gas Collector and its air recipe exist',
    check: server => Item.exists('gtceu:lv_gas_collector') &&
      server.recipeManager.byKey('gtceu:gas_collector/air').isPresent()
  },
  {
    name: '#40 water: GT pump machine and infinite water cover exist',
    check: server => Item.exists('gtceu:lv_pump') && Item.exists('gtceu:infinite_water_cover')
  },
  {
    name: '#40 cobble: GT Rock Breaker and its cobblestone recipe exist',
    check: server => Item.exists('gtceu:lv_rock_crusher') &&
      server.recipeManager.byKey('gtceu:rock_breaker/cobblestone').isPresent()
  },
  // --- end #40 ---

  // --- #41 EMC values (pack/config/ProjectE/custom_emc.json)
  //     and fluid EMC (pack/kubejs/data/mcincremental_prestige/fluid_emc/fluids.json) ---
  {
    name: 'EMC: every item in the EMC data file is registered and has exactly its listed value',
    check: server => {
      const file = JsonIO.read(SMOKE_EMC_FILE)
      if (file == null) throw 'EMC data file missing'
      const entries = file.entries
      if (entries.length < SMOKE_MIN_EMC_ENTRIES) throw 'only ' + entries.length + ' entries'
      entries.forEach(e => {
        // (no let/const in this block: Rhino reports them as redeclared on the next entry)
        if (e.tag) {
          if (String(Ingredient.of('#' + e.tag).itemIds).indexOf('minecraft:barrier') >= 0) throw 'empty tag ' + e.tag
          Ingredient.of('#' + e.tag).itemIds.forEach(id => {
            if (smokeEmc(id) != e.emc) throw id + ' (#' + e.tag + ') EMC is ' + smokeEmc(id) + ', file says ' + e.emc
          })
          return
        }
        if (!smokeRegistries.ITEM.containsKey(smokeRL.parse(e.id))) throw 'unregistered item ' + e.id
        if (smokeEmc(e.id) != e.emc) throw e.id + ' EMC is ' + smokeEmc(e.id) + ', file says ' + e.emc
      })
      return true
    }
  },
  {
    name: 'EMC: sell value equals EMC value (lossless)',
    check: server => {
      ['gtceu:steel_ingot', 'gtceu:lv_electric_motor', 'minecraft:diamond'].forEach(id => {
        const sell = smokeSellEmc(id)
        if (smokeEmc(id) <= 0 || sell != smokeEmc(id)) throw id + ' sells for ' + sell + ', EMC ' + smokeEmc(id)
      })
      return true
    }
  },
  {
    name: 'Fluid EMC: file parses, ids are registered fluids, water is free',
    check: server => {
      const file = JsonIO.read(SMOKE_FLUID_EMC_FILE)
      if (file == null) throw 'fluid EMC file missing'
      const values = file.emc_per_1000_mb
      Object.keys(values).forEach(id => {
        if (!smokeRegistries.FLUID.containsKey(smokeRL.parse(id))) throw 'unregistered fluid ' + id
        if (!(values[id] >= 0)) throw id + ' has bad value ' + values[id]
      })
      if (values['minecraft:water'] !== 0) throw 'water is ' + values['minecraft:water']
      return true
    }
  },
  {
    name: 'Fluid EMC: each filled bucket is worth an empty bucket plus its fluid value (listed or derived)',
    check: server => {
      // #72: most fluids are derived by the Prestige mod's GT recipe mapper rather than listed, so every source
      // fluid with a bucket is checked against its runtime value: the EMC intake (bucket emptied) and the Prestige
      // sweep (bucket as an item) must agree.
      const empty = smokeEmc('minecraft:bucket')
      let checked = 0
      const bad = []
      smokeRegistries.FLUID.keySet().forEach(rl => {
        const f = smokeRegistries.FLUID.get(rl)
        if (String(smokeRegistries.FLUID.getKey(smokeFluidEmc.source(f))) != String(rl)) return
        const id = String(rl)
        if (SMOKE_ZERO_EMC_FLUIDS.indexOf(id) >= 0 || id == 'minecraft:water') return
        const bucketId = String(smokeRegistries.ITEM.getKey(f.getBucket()))
        if (bucketId == 'minecraft:air') return
        checked++
        const fluid = Number(smokeFluidEmc.valuePerBucket(f))
        if (smokeEmc(bucketId) != empty + fluid) bad.push(bucketId + ' ' + smokeEmc(bucketId) + ' != ' + empty + ' + ' + fluid)
      })
      if (checked < SMOKE_MIN_BUCKETS_CHECKED) throw 'only ' + checked + ' buckets checked'
      if (bad.length > 0) throw bad.length + ' buckets: ' + bad.slice(0, 40).join(', ')
      return true
    }
  },
  // --- end #41 ---

  // --- #47 ProjectE default EMC values; conversions and Volcanite Amulet restored ---
  {
    name: '#47 EMC: vanilla items have ProjectE default values (block = 9 ingots)',
    check: server => {
      const expected = {
        'minecraft:iron_ingot': 256,
        'minecraft:gold_ingot': 2048,
        'minecraft:copper_ingot': 128,
        'minecraft:diamond': 8192,
        'minecraft:bucket': 768
      }
      Object.keys(expected).forEach(id => {
        if (smokeEmc(id) != expected[id]) throw id + ' EMC is ' + smokeEmc(id) + ', expected ' + expected[id]
      })
      ;['iron', 'gold', 'copper'].forEach(m => {
        const block = smokeEmc('minecraft:' + m + '_block')
        const ingot = smokeEmc('minecraft:' + m + '_ingot')
        if (block != 9 * ingot) throw m + '_block EMC is ' + block + ', ingot ' + ingot
      })
      return true
    }
  },
  {
    name: '#55/#59 EMC data file pins only the tags whose ProjectE defaults #59 overrides, so the others (emerald, iron, gold) apply',
    check: server => {
      JsonIO.read(SMOKE_EMC_FILE).entries.forEach(e => {
        if (e.tag && SMOKE_OVERRIDDEN_TAGS.indexOf(String(e.tag)) < 0) throw 'tag pinned: ' + e.tag
      })
      return true
    }
  },
  {
    name: '#47/#59/#72 EMC: GT metals are priced from rarity and recipes, steel above iron; GT key parts have EMC',
    check: server => {
      // #59: GT-mined metals (tin, lead, silver, nickel, aluminium, ...) are priced by rarity, no longer by ProjectE's
      // metal defaults; vanilla metals keep theirs (the #47 vanilla check above). Iron dust follows the iron ingot.
      // #72: alloys and metals a recipe makes for less (bronze, steel, wrought iron, lead from galena) derive.
      if (smokeEmc('gtceu:iron_dust') != smokeEmc('minecraft:iron_ingot')) throw 'iron dust ' + smokeEmc('gtceu:iron_dust')
      ;['tin', 'lead', 'silver', 'nickel', 'aluminium', 'steel', 'bronze', 'wrought_iron'].forEach(m => {
        const ingot = smokeEmc('gtceu:' + m + '_ingot')
        if (!(ingot > 0) || !(smokeEmc('gtceu:' + m + '_dust') > 0)) {
          throw m + ' ingot/dust EMC ' + ingot + '/' + smokeEmc('gtceu:' + m + '_dust')
        }
      })
      if (!(smokeEmc('gtceu:steel_ingot') > smokeEmc('minecraft:iron_ingot'))) throw 'steel is not worth more than iron'
      ;['gtceu:basic_electronic_circuit', 'gtceu:lv_electric_motor', 'gtceu:lv_machine_casing',
        'gtceu:lv_machine_hull', 'gtceu:lp_steam_solid_boiler'].forEach(id => {
        if (!(smokeEmc(id) > 0)) throw id + ' has no EMC'
      })
      return true
    }
  },
  {
    name: '#47 Fluid EMC: lava equals ProjectE default lava bucket (832) minus empty bucket (768)',
    check: server => {
      // ProjectE defaults: bucket = 3 iron ingots. Redstone no longer keeps its default (#99: it is pinned at what its
      // decomposition yields), so the lava bucket is the bucket plus lava, not plus redstone (redstone_to_lava loses).
      const lava = JsonIO.read(SMOKE_FLUID_EMC_FILE).emc_per_1000_mb['minecraft:lava']
      const bucket = smokeEmc('minecraft:bucket')
      const lavaBucket = smokeEmc('minecraft:lava_bucket')
      if (bucket != 3 * smokeEmc('minecraft:iron_ingot')) {
        throw 'bucket ' + bucket + ', lava bucket ' + lavaBucket
      }
      if (lava != 64 || lava != lavaBucket - bucket) throw 'lava is ' + lava + ', expected ' + lavaBucket + ' - ' + bucket
      return true
    }
  },
  {
    name: '#47/#55 ProjectE Philosopher\'s Stone conversions exist: the 8 restored by #47, plus coal_to_charcoal',
    check: server => {
      // #41 removed 8 conversions and #47 restored them; #53 removed the two emerald ones and #55 restored them.
      // coal_to_charcoal was never removed and is checked as a canary that the conversions datapack loaded at all.
      ;['gold_ingot_to_diamond', 'diamond_to_gold_ingot', 'iron_ingot_to_gold_ingot', 'gold_ingot_to_iron_ingot',
        'iron_ingot_to_ender_pearl', 'redstone_to_lava', 'emerald_to_diamond', 'diamond_to_emerald',
        'coal_to_charcoal'].forEach(id => {
        if (!server.recipeManager.byKey('projecte:conversions/' + id).isPresent()) throw id + ' missing'
      })
      return true
    }
  },
  {
    name: '#47 Volcanite Amulet and Gem Chestplate are craftable',
    check: server => {
      // ProjectE ships the Gem Chestplate under one of two ids, depending on its full_klein_stars config.
      const outputs = {
        'projecte:volcanite_amulet': ['projecte:volcanite_amulet'],
        'projecte:gem_chestplate': ['projecte:gem_chestplate', 'projecte:full_star_gem_chestplate']
      }
      Object.keys(outputs).forEach(item => {
        const found = outputs[item].some(id => {
          const holder = server.recipeManager.byKey(id)
          if (!holder.isPresent()) return false
          const out = holder.get().value().getResultItem(server.registryAccess()).getItem()
          return String(smokeRegistries.ITEM.getKey(out)) === item
        })
        if (!found) throw 'no recipe crafts ' + item
      })
      return true
    }
  },
  {
    name: '#47 water stays free: Evertide Amulet and its recipe exist',
    check: server => Item.exists('projecte:evertide_amulet') &&
      server.recipeManager.byKey('projecte:evertide_amulet').isPresent()
  },
  {
    name: 'Transmutation Tablet has its normal EMC value (its recipe: the table, 4 dark matter blocks and 4 stone)',
    check: server => {
      const expected = smokeEmc('projecte:transmutation_table') + 4 * smokeEmc('projecte:dark_matter_block') + 4 * smokeEmc('minecraft:stone')
      if (smokeEmc('projecte:transmutation_tablet') != expected) throw 'EMC is ' + smokeEmc('projecte:transmutation_tablet') + ', expected ' + expected
      return true
    }
  },
  {
    name: 'TransTable Overhaul\'s crafting tables have their normal EMC value (their recipes: the tablet or table, and a dark matter)',
    check: server => {
      const expected = {
        'transtable_overhaul:portable_transmutation_crafting_table': smokeEmc('projecte:transmutation_tablet') + smokeEmc('projecte:dark_matter'),
        'transtable_overhaul:transmutation_crafting_table': smokeEmc('projecte:transmutation_table') + smokeEmc('projecte:dark_matter')
      }
      Object.keys(expected).forEach(id => {
        if (!(expected[id] > 0)) throw id + ' expected EMC is ' + expected[id]
        if (smokeEmc(id) != expected[id]) throw id + ' EMC is ' + smokeEmc(id) + ', expected ' + expected[id]
      })
      return true
    }
  },
  {
    name: 'Prestige startingItemSubstitutes: the Portable Transmutation Crafting Table stands in for the Tablet, both real items',
    check: server => {
      const pairs = Java.loadClass('io.github.vexedpanda.mcincremental.prestige.Config').STARTING_ITEM_SUBSTITUTES.get()
      const want = 'projecte:transmutation_tablet=transtable_overhaul:portable_transmutation_crafting_table'
      let found = false
      pairs.forEach(p => {
        String(p).split('=').forEach(id => { if (!Item.exists(id)) throw 'not an item: ' + id })
        if (String(p) === want) found = true
      })
      if (!found) throw 'startingItemSubstitutes is ' + pairs + ', missing ' + want
      return true
    }
  },
  {
    name: 'No transmutation furnace or JEI: Crafting Transmutation Tablet, JEI and MezzConfig are gone, the Overhaul adds no furnace',
    check: server => {
      ;['craftingtransmutationtablet', 'jei', 'mezzconfig'].forEach(mod => { if (Platform.isLoaded(mod)) throw mod + ' is loaded' })
      ;['transtable_overhaul', 'projecte_tto_tweaks'].forEach(mod => { if (!Platform.isLoaded(mod)) throw mod + ' is not loaded' })
      const furnaces = []
      smokeRegistries.ITEM.keySet().forEach(rl => {
        const id = String(rl)
        if (/^(transtable_overhaul|projecte_tto_tweaks):.*(furnace|smelt)/.test(id)) furnaces.push(id)
      })
      if (furnaces.length > 0) throw 'furnace items: ' + furnaces.join(', ')
      return true
    }
  },
  // --- end #47 ---

  // --- #55: every obtainable item and fluid has EMC; ores in line with their ingots; GT values derived (#52) ---
  {
    name: '#55 emerald has ProjectE\'s default value (' + SMOKE_DEFAULT_EMERALD_EMC + ')',
    check: server => {
      if (smokeEmc('minecraft:emerald') != SMOKE_DEFAULT_EMERALD_EMC) throw 'emerald EMC is ' + smokeEmc('minecraft:emerald')
      return true
    }
  },
  {
    name: 'Villager spawn egg is craftable, has EMC and its advancement is loaded (villager_spawn_egg.js)',
    check: server => {
      const recipe = server.recipeManager.byKey('mcincremental:villager_spawn_egg')
      if (!recipe.isPresent()) throw 'recipe mcincremental:villager_spawn_egg is missing'
      if (!(smokeEmc('minecraft:villager_spawn_egg') > 0)) throw 'villager spawn egg EMC is ' + smokeEmc('minecraft:villager_spawn_egg')
      const manager = server.getAdvancements()
      const holder = manager.get(smokeRL.fromNamespaceAndPath('mcincremental', 'villager_spawn_egg'))
      if (holder == null) throw 'advancement mcincremental:villager_spawn_egg not loaded'
      if (!holder.value().display().isPresent()) throw 'advancement mcincremental:villager_spawn_egg has no display'
      const parent = holder.value().parent()
      if (!parent.isPresent() || manager.get(parent.get()) == null) throw 'advancement mcincremental:villager_spawn_egg has no loaded parent'
      return true
    }
  },
  {
    name: 'Building Gadgets 2 gadgets are made around an HV power unit and have EMC (building_gadgets.js)',
    check: server => {
      const gadgets = ['gadget_cut_paste', 'gadget_copy_paste', 'gadget_building', 'gadget_exchanging', 'gadget_destruction']
      gadgets.forEach(gadget => {
        if (server.recipeManager.byKey('buildinggadgets2:' + gadget).isPresent()) throw 'default recipe buildinggadgets2:' + gadget + ' still loaded'
        const recipe = server.recipeManager.byKey('mcincremental:' + gadget)
        if (!recipe.isPresent()) throw 'recipe mcincremental:' + gadget + ' is missing'
        const usesPowerUnit = recipe.get().value().getIngredients().stream()
          .anyMatch(ingredient => ingredient.test(Item.of('gtceu:hv_power_unit')))
        if (!usesPowerUnit) throw 'recipe mcincremental:' + gadget + ' has no HV power unit'
        if (!(smokeEmc('buildinggadgets2:' + gadget) > 0)) throw gadget + ' EMC is ' + smokeEmc('buildinggadgets2:' + gadget)
      })
      if (!server.recipeManager.byKey('buildinggadgets2:template_manager').isPresent()) throw 'template manager recipe is missing'
      return true
    }
  },
  {
    name: '#55 every registered item has EMC > 0, except the allow-list (SMOKE_ZERO_EMC_ITEMS)',
    check: server => {
      const zero = []
      smokeRegistries.ITEM.keySet().forEach(rl => {
        const id = String(rl)
        if (SMOKE_ZERO_EMC_ITEMS.some(re => re.test(id))) return
        if (!(smokeEmc(id) > 0)) zero.push(id)
      })
      if (zero.length > 0) throw zero.length + ' items at 0: ' + zero.slice(0, 60).join(', ')
      return true
    }
  },
  {
    name: '#55 every fluid has EMC > 0 at runtime (fluid_emc), except water and SMOKE_ZERO_EMC_FLUIDS',
    check: server => {
      const zero = []
      smokeRegistries.FLUID.keySet().forEach(rl => {
        const f = smokeRegistries.FLUID.get(rl)
        const id = String(smokeRegistries.FLUID.getKey(smokeFluidEmc.source(f)))
        if (SMOKE_ZERO_EMC_FLUIDS.indexOf(id) >= 0) return
        if (!(smokeFluidEmc.valuePerBucket(f) > 0)) zero.push(String(rl))
      })
      if (zero.length > 0) throw zero.length + ' fluids at 0: ' + zero.slice(0, 60).join(', ')
      return true
    }
  },
  {
    name: '#55 each GT ore block and raw ore is worth at least its material\'s dust (or gem)',
    check: server => {
      // Material forms by tag: c:ores/<m> and c:raw_materials/<m> against c:dusts/<m>, else c:gems/<m>. (#72: not the
      // ingot, which an EBF makes from the dust at a cost.)
      let checked = 0
      const bad = []
      const best = m => {
        let v = 0
        ;['c:dusts/', 'c:gems/'].forEach(t => {
          if (v == 0 && !String(Ingredient.of('#' + t + m).itemIds).includes('minecraft:barrier')) {
            Ingredient.of('#' + t + m).itemIds.forEach(id => { v = Math.max(v, smokeEmc(id)) })
          }
        })
        return v
      }
      smokeRegistries.ITEM.getTags().forEach(pair => {
        const tag = String(pair.getFirst().location())
        const match = /^c:(ores|raw_materials)\/(.+)$/.exec(tag)
        if (!match) return
        const unit = best(match[2])
        if (unit == 0) return
        pair.getSecond().forEach(h => {
          const id = String(h.unwrapKey().get().location())
          if (!id.startsWith('gtceu:')) return
          checked++
          if (!(smokeEmc(id) >= unit)) bad.push(id + ' ' + smokeEmc(id) + ' < ' + unit)
        })
      })
      if (checked < SMOKE_MIN_ORES_CHECKED) throw 'only ' + checked + ' ores checked'
      if (bad.length > 0) throw bad.length + ' ores below their dust: ' + bad.slice(0, 40).join(', ')
      return true
    }
  },
  {
    name: '#52/#55 GT machines and circuits are valued from their recipes: LV and MV macerators > 0, good integrated circuit > 0',
    check: server => {
      // #72: not MV > LV any more: aluminium derives from clay electrolysis (a few EMC), so MV parts can cost less
      // than LV's steel and tin ones
      const lv = smokeEmc('gtceu:lv_macerator')
      const mv = smokeEmc('gtceu:mv_macerator')
      if (!(lv > 0 && mv > 0)) throw 'lv_macerator ' + lv + ', mv_macerator ' + mv
      if (!(smokeEmc('gtceu:good_integrated_circuit') > 0)) throw 'good_integrated_circuit has no EMC'
      return true
    }
  },
  {
    name: '#55 the EMC data file no longer pins what the GT recipe mapper derives (circuits, LV parts, LV casing and hull)',
    check: server => {
      const derived = ['gtceu:vacuum_tube', 'gtceu:resistor', 'gtceu:basic_electronic_circuit',
        'gtceu:good_electronic_circuit', 'gtceu:good_integrated_circuit', 'gtceu:lv_electric_motor',
        'gtceu:lv_electric_pump', 'gtceu:lv_electric_piston', 'gtceu:lv_conveyor_module', 'gtceu:lv_robot_arm',
        'gtceu:lv_machine_casing', 'gtceu:lv_machine_hull', 'gtceu:lv_macerator', 'gtceu:mv_macerator']
      JsonIO.read(SMOKE_EMC_FILE).entries.forEach(e => {
        if (derived.indexOf(String(e.id)) >= 0) throw 'pinned: ' + e.id
      })
      derived.forEach(id => { if (!(smokeEmc(id) > 0)) throw id + ' has no EMC' })
      return true
    }
  },
  // --- end #55 ---

  // --- #59: re-priced against the Prestige mod v0.3.0 (docs/research/emc-pricing/README.md) ---
  {
    name: '#59/#72 no GT metal\'s dust is worth 100+ EMC more than its ingot (macerating an ingot gains nothing)',
    check: server => {
      // Every material with a GT ingot and a GT dust (c:ingots/<m>, c:dusts/<m>). #72: dust and ingot are no longer
      // pinned equal; recipes set them, so an ingot an EBF makes is worth its dust plus the EBF's time and EU, and
      // the dust is at most the ingot macerated. A dust 100+ EMC (the exploit threshold) above its ingot would gain.
      // #81: only a pinned dust: an unpinned one is at most the ingot macerated, so a dust above its ingot is the
      // macerator's time and EU, not a gain (an ingot cast from a cheaper fluid)
      const pinned = {}
      JsonIO.read(SMOKE_EMC_FILE).entries.forEach(e => { if (e.id) pinned[String(e.id)] = true })
      let checked = 0
      const bad = []
      smokeRegistries.ITEM.getTags().forEach(pair => {
        const match = /^c:ingots\/(.+)$/.exec(String(pair.getFirst().location()))
        if (!match) return
        const ingot = 'gtceu:' + match[1] + '_ingot'
        const dust = 'gtceu:' + match[1] + '_dust'
        if (!Item.exists(ingot) || !Item.exists(dust)) return
        checked++
        const i = smokeEmc(ingot)
        const d = smokeEmc(dust)
        if (!(i > 0) || !(d > 0) || (pinned[dust] && d - i >= 100)) bad.push(match[1] + ' ingot ' + i + ' dust ' + d)
      })
      if (checked < SMOKE_MIN_METALS_CHECKED) throw 'only ' + checked + ' metals checked'
      if (bad.length > 0) throw bad.length + ' metals: ' + bad.slice(0, 40).join(', ')
      return true
    }
  },
  {
    name: '#81 GT metal ingots, plates and blocks derive from their dusts: none is pinned but late-tier floors, and ProjectE\'s metal defaults are gone',
    check: server => {
      const floors = Object.keys(JsonIO.read(SMOKE_FLUID_EMC_FILE).emc_per_1000_mb)
      const bad = []
      JsonIO.read(SMOKE_EMC_FILE).entries.forEach(e => {
        const m = /^gtceu:(?:hot_)?(.+)_(ingot|plate|block)$/.exec(String(e.id))
        // late-tier floors list their molten fluid; raw ore blocks are checked below; below-1 pins are rounding
        if (m && !m[1].startsWith('raw_') && floors.indexOf('gtceu:' + m[1]) < 0 && e.emc > 2) bad.push(e.id)
      })
      if (bad.length > 0) throw 'pinned: ' + bad.join(', ')
      // with ProjectE's c:ingots/lead default (2 iron) the lead ingot would be 512, below its dust
      SMOKE_PE_METALS.forEach(m => {
        const i = smokeEmc('gtceu:' + m + '_ingot')
        const d = smokeEmc('gtceu:' + m + '_dust')
        if (!(d > 0) || !(i >= d)) throw m + ' ingot ' + i + ' below its dust ' + d
      })
      return true
    }
  },
  {
    name: '#81 every GT raw ore block is worth 9 of its raw ore',
    check: server => {
      const bad = []
      let checked = 0
      JsonIO.read(SMOKE_EMC_FILE).entries.forEach(e => {
        const m = /^gtceu:raw_(.+)_block$/.exec(String(e.id))
        if (!m || !Item.exists('gtceu:raw_' + m[1])) return
        checked++
        if (smokeEmc(e.id) != 9 * smokeEmc('gtceu:raw_' + m[1])) bad.push(e.id + ' ' + smokeEmc(e.id))
      })
      if (checked < 100) throw 'only ' + checked + ' raw ore blocks checked'
      if (bad.length > 0) throw bad.length + ' raw ore blocks: ' + bad.slice(0, 20).join(', ')
      return true
    }
  },
  {
    name: '#59 smelting platinum dust into an ingot gains less than 100 EMC',
    check: server => {
      const gain = smokeEmc('gtceu:platinum_ingot') - smokeEmc('gtceu:platinum_dust')
      if (!(smokeEmc('gtceu:platinum_dust') > 0) || gain >= 100) throw 'dust ' + smokeEmc('gtceu:platinum_dust') + ', ingot ' + smokeEmc('gtceu:platinum_ingot')
      return true
    }
  },
  {
    name: '#63 free fluids are left to the game at their recipe cost: air about 6 (the gas collector\'s EU and time), nether air and ender air above it; hydrogen, oxygen and nitrogen are unlisted and derived from their routes',
    check: server => {
      const v = JsonIO.read(SMOKE_FLUID_EMC_FILE).emc_per_1000_mb
      const derived = id => Number(smokeFluidEmc.valuePerBucket(smokeRegistries.FLUID.get(smokeRL.parse(id))))
      ;['gtceu:air', 'gtceu:nether_air', 'gtceu:ender_air', 'gtceu:hydrogen', 'gtceu:oxygen', 'gtceu:nitrogen',
        'gtceu:carbon_monoxide', 'gtceu:carbon_dioxide'].forEach(f => {
        if (v[f] !== undefined) throw f + ' is listed at ' + v[f] + '; the game derives it from its recipes'
        if (!(derived(f) >= 1)) throw f + ' is derived at ' + derived(f)
      })
      const air = derived('gtceu:air')
      if (air < 5 || air > 7) throw 'air is ' + air + ', expected the gas collector\'s EU and time, about 6'
      if (!(derived('gtceu:nether_air') > air && derived('gtceu:ender_air') > derived('gtceu:nether_air'))) {
        throw 'nether air ' + derived('gtceu:nether_air') + ' and ender air ' + derived('gtceu:ender_air') + ' should cost more than air ' + air
      }
      return true
    }
  },
  {
    name: '#59 nether star is worth its ingredients: 3 wither skeleton skulls (8,192, by rarity) + 4 soul sand',
    check: server => {
      const skull = smokeEmc('minecraft:wither_skeleton_skull')
      const star = smokeEmc('minecraft:nether_star')
      if (skull != 8192 || star != 3 * skull + 4 * smokeEmc('minecraft:soul_sand')) throw 'skull ' + skull + ', star ' + star
      return true
    }
  },
  {
    name: '#59 rocks with valuable byproducts are worth their expected yield: end stone and netherrack above 1',
    check: server => {
      ;['minecraft:end_stone', 'minecraft:netherrack'].forEach(id => {
        if (!(smokeEmc(id) > 1)) throw id + ' is ' + smokeEmc(id)
      })
      if (smokeEmc('gtceu:endstone_dust') != 1) throw 'end stone dust is ' + smokeEmc('gtceu:endstone_dust')
      return true
    }
  },
  // --- end #59 ---

  // --- #68/#71: GT recipes count machine time and EU (built into the Prestige mod since v0.5.0) ---
  {
    name: '#68/#71 time rate is 2 EMC per machine-second at ULV, 4 at LV, doubling every tier to MAX',
    check: server => {
      // (no const in the loop: Rhino keeps its first value)
      for (let t = 0; t < SMOKE_GT_TIERS; t++) {
        if (Number(smokeGtMapper.timeRate(t)) != 2 * Math.pow(2, t)) {
          throw 'timeRate tier ' + t + ' is ' + smokeGtMapper.timeRate(t) + ', expected ' + 2 * Math.pow(2, t)
        }
      }
      return true
    }
  },
  {
    name: '#68/#71 EU price is set for every tier, above 0, and never rises with tier (a lower tier\'s generators stay available)',
    check: server => {
      // (no const in the loop: Rhino keeps its first value)
      for (let t = 0; t < SMOKE_GT_TIERS; t++) {
        if (!(Number(smokeGtMapper.euPrice(t)) > 0)) throw 'euPrice tier ' + t + ' is ' + smokeGtMapper.euPrice(t)
        if (t > 0 && Number(smokeGtMapper.euPrice(t)) > Number(smokeGtMapper.euPrice(t - 1))) {
          throw 'euPrice rises at tier ' + t + ': ' + smokeGtMapper.euPrice(t)
        }
      }
      return true
    }
  },
  {
    name: '#68 a GT recipe\'s output is worth its materials + EU x euPrice + seconds x timeRate: 1 yttrium dust blasted (MV) into a hot yttrium ingot',
    check: server => {
      // The hot ingot's only recipe; the output isn't pinned, so the Prestige mod's GT recipe mapper sets its value.
      const recipe = server.recipeManager.byKey('gtceu:electric_blast_furnace/blast_yttrium').get().value()
      const eu = recipe.getInputEUt()
      const tier = smokeGTUtil.getTierByVoltage(eu.voltage())
      if (tier != 2) throw 'tier ' + tier + ', expected MV (2)'
      const materials = smokeEmc('gtceu:yttrium_dust')
      const energy = Number(eu.getTotalEU()) * recipe.duration * Number(smokeGtMapper.euPrice(tier))
      const time = recipe.duration / 20 * Number(smokeGtMapper.timeRate(tier))
      const value = smokeEmc('gtceu:hot_yttrium_ingot')
      // ProjectE floors the value; the mapper rounds the EU and time cost to thousandths
      if (!(materials > 0 && energy > 0 && time > 0) || Math.abs(value - (materials + energy + time)) > 1) {
        throw 'hot yttrium ingot ' + value + ', expected ' + materials + ' + ' + energy + ' (EU) + ' + time + ' (time)'
      }
      return true
    }
  },
  // --- end #68 ---

  // --- #63: a turbine rotor's material and durability are data components ---
  {
    name: '#63 a worn turbine rotor is worth no more than a fresh one, and the plain rotor is worth the cheapest assembled rotor',
    check: server => {
      // ProjectE values each assembled rotor stack from its own recipe and falls back to the plain item (scaled by
      // durability) for a worn one; the plain item had a pin above every cheap rotor, so a worn one gained.
      const recipe = server.recipeManager.byKey('gtceu:assembler/assemble_magnalium_turbine_blade').get().value()
      const fresh = recipe.outputs.get(smokeGTItemCap).get(0).content().getItems()[0].copy()
      const value = st => Number(smokeEmcProxy.INSTANCE['getValue(moze_intel.projecte.api.ItemInfo)'](smokeItemInfo.fromStack(st)))
      const worn = fresh.copy()
      worn.setDamageValue(1)
      const plain = smokeEmc('gtceu:turbine_rotor')
      if (!(value(fresh) > 0) || !(value(worn) > 0) || value(worn) > value(fresh) || !(plain > 0) || plain > value(fresh)) {
        throw 'magnalium rotor fresh ' + value(fresh) + ', worn ' + value(worn) + ', plain rotor ' + plain
      }
      return true
    }
  },
  // --- end #63 rotor ---

  // --- #146: enchantments add EMC and are kept in Knowledge (ProjectE's Enchantment processor is on) ---
  {
    name: '#146 an enchanted book keeps its enchantment in Knowledge and is worth the enchantment bonus more',
    check: server => {
      const registries = Java.loadClass('net.minecraft.core.registries.Registries')
      const key = Java.loadClass('net.minecraft.resources.ResourceKey')
        .create(registries.ENCHANTMENT, Java.loadClass('net.minecraft.resources.ResourceLocation').parse('minecraft:mending'))
      const mending = server.registryAccess().registryOrThrow(registries.ENCHANTMENT).getHolderOrThrow(key)
      const book = Item.of('minecraft:enchanted_book')
      book['enchant(net.minecraft.core.Holder,int)'](mending, 1)
      const info = smokeItemInfo.fromStack(book)
      const persistent = smokeEmcProxy.INSTANCE.getPersistentInfo(info)
      if (!persistent.equals(info)) throw 'Knowledge keeps ' + persistent + ', not ' + info
      const bonus = Math.floor(5000 / mending.value().definition().weight())
      const value = Number(smokeEmcProxy.INSTANCE['getValue(moze_intel.projecte.api.ItemInfo)'](info))
      const plain = smokeEmc('minecraft:enchanted_book')
      if (!(plain > 0) || value !== plain + bonus) throw 'mending book ' + value + ', expected ' + plain + ' + ' + bonus
      return true
    }
  },
  // --- end #146 ---

  // --- #46: view and simulation distance default to the Run area plus one chunk (radius 2) ---
  // Values come from the Pack's shipped server.properties (the smoke script keeps them).
  // Simulation distance has no server-side clamp; 2 is the lowest value that keeps the
  // whole 3x3 Run area entity-ticking from any chunk inside it.
  {
    name: '#46 server view distance is 2',
    check: server => {
      if (server.playerList.getViewDistance() != 2) throw 'playerList view distance ' + server.playerList.getViewDistance()
      if (server.getProperties().viewDistance != 2) throw 'server.properties view-distance ' + server.getProperties().viewDistance
      return true
    }
  },
  {
    name: '#46 server simulation distance is 2',
    check: server => {
      if (server.playerList.getSimulationDistance() != 2) throw 'playerList simulation distance ' + server.playerList.getSimulationDistance()
      if (server.getProperties().simulationDistance != 2) throw 'server.properties simulation-distance ' + server.getProperties().simulationDistance
      return true
    }
  },
  // --- end #46 ---

  // --- #42: prestige mod (mcincremental_prestige v0.1.0) ---
  {
    name: '#42 Prestige item is registered and its recipe exists',
    check: server => {
      if (!smokeRegistries.ITEM.containsKey(smokeRL.parse('mcincremental_prestige:prestige'))) throw 'item not registered'
      if (!server.recipeManager.byKey('mcincremental_prestige:prestige').isPresent()) throw 'recipe missing'
      return true
    }
  },
  {
    name: '#42 EMC barrel block is registered and its recipe exists',
    check: server => {
      if (!smokeRegistries.BLOCK.containsKey(smokeRL.parse('mcincremental_prestige:emc_barrel'))) throw 'block not registered'
      if (!server.recipeManager.byKey('mcincremental_prestige:emc_barrel').isPresent()) throw 'recipe missing'
      return true
    }
  },
  // --- end #42 ---

  // --- Prestige advancements (mcincremental_prestige v0.17.0: Nether and End Runs) ---
  // The mod ships them in its jar; one that fails to parse or loses its parent is dropped by the server.
  {
    name: 'Prestige advancements (root, nether, end) are loaded, each with a display, and nether/end with a loaded parent',
    check: server => {
      const manager = server.getAdvancements()
      ;['prestige/root', 'prestige/nether', 'prestige/end'].forEach(path => {
        const holder = manager.get(smokeRL.fromNamespaceAndPath('mcincremental_prestige', path))
        if (holder == null) throw 'mcincremental_prestige:' + path + ' not loaded'
        const adv = holder.value()
        if (!adv.display().isPresent()) throw 'mcincremental_prestige:' + path + ' has no display'
        if (path != 'prestige/root') {
          if (!adv.parent().isPresent()) throw 'mcincremental_prestige:' + path + ' has no parent'
          const parent = adv.parent().get()
          if (manager.get(parent) == null) throw 'mcincremental_prestige:' + path + ' parent ' + parent + ' not loaded'
        }
      })
      return true
    }
  },
  // --- end Prestige advancements ---

  // --- GregTech Progression advancement tab (kubejs/data/mcincremental/advancement/gt/) ---
  // A file that fails to parse (bad JSON, an unknown item or tag) or whose parent is missing is dropped by the
  // server, so every expected advancement must be loaded with its display and parent. smoke-test.sh also fails on
  // advancement parse errors in the log.
  {
    name: 'GregTech Progression advancements are loaded, each with a display and its parent, and no others under gt/',
    check: server => {
      const tiers = {
        steam: ['bronze', 'boiler', 'machine', 'coke_oven_brick', 'coke_oven_bricks', 'coke_oven', 'coke', 'wrought_iron',
          'firebrick', 'firebricks', 'primitive_blast_furnace', 'steel', 'protective_gear'],
        ulv: ['red_alloy', 'terminal', 'glass_tube', 'circuit', 'hull'],
        lv: ['circuit', 'hull', 'invar', 'heatproof_casing', 'cupronickel', 'cupronickel_coil', 'maintenance_hatch', 'energy_hatch',
          'muffler', 'input_bus', 'electric_blast_furnace'],
        mv: ['gallium_arsenide', 'circuit', 'aluminium', 'hull', 'polyvinyl_chloride', 'pyrolyse_oven', 'activated_carbon', 'mask_filter',
          'hazmat_suit'],
        hv: ['polyethylene', 'silicon_boule', 'wafer', 'kanthal', 'kanthal_coil', 'transistor', 'circuit', 'stainless_steel',
          'hull', 'frostproof_casing', 'vacuum_freezer', 'multi_smelter', 'inert_casing', 'large_chemical_reactor', 'clean_casing', 'cracker', 'plascrete', 'filter_casing', 'cleanroom'],
        ev: ['circuit', 'titanium', 'hull', 'solid_casing', 'implosion_compressor', 'distillation_tower', 'nichrome_coil'],
        iv: ['circuit', 'tungsten_steel', 'ptfe', 'hull', 'assembly_line_casing', 'assembly_line_unit', 'assembly_line', 'rtm_alloy_coil', 'hssg_coil'],
        luv: ['circuit', 'rhodium_plated_palladium', 'hull', 'superconducting_coil', 'fusion_casing', 'fusion_reactor'],
        zpm: ['circuit', 'naquadah_coil', 'naquadah_alloy', 'polybenzimidazole', 'hull', 'fusion_coil', 'fusion_casing_mk2', 'trinium_coil', 'fusion_reactor'],
        uv: ['circuit', 'darmstadtium', 'hull', 'fusion_casing_mk3', 'tritanium_coil', 'fusion_reactor']
      }
      const expected = ['gt/root']
      Object.keys(tiers).forEach(tier => tiers[tier].forEach(step => expected.push('gt/' + tier + '/' + step)))
      const manager = server.getAdvancements()
      expected.forEach(path => {
        const holder = manager.get(smokeRL.fromNamespaceAndPath('mcincremental', path))
        if (holder == null) throw 'mcincremental:' + path + ' not loaded'
        const adv = holder.value()
        if (!adv.display().isPresent()) throw 'mcincremental:' + path + ' has no display'
        if (path != 'gt/root') {
          if (!adv.parent().isPresent()) throw 'mcincremental:' + path + ' has no parent'
          const parent = adv.parent().get()
          if (manager.get(parent) == null) throw 'mcincremental:' + path + ' parent ' + parent + ' not loaded'
        }
      })
      let loaded = 0
      manager.getAllAdvancements().forEach(holder => {
        if (holder.id().getNamespace() == 'mcincremental' && holder.id().getPath().startsWith('gt/')) loaded++
      })
      if (loaded != expected.length) throw loaded + ' advancements under mcincremental:gt/, expected ' + expected.length
      return true
    }
  },
  // --- end GregTech Progression advancements ---

  // --- keep inventory on death (server_scripts/keep_inventory.js) ---
  {
    name: 'keepInventory gamerule is on',
    check: server => {
      const rule = Java.loadClass('net.minecraft.world.level.GameRules').RULE_KEEPINVENTORY
      if (!server.getGameRules().getBoolean(rule)) throw 'keepInventory is false'
      return true
    }
  },
  // --- end keep inventory ---

  // --- mob spawning sized for the Run area (server_scripts/mob_spawning.js) ---
  // EntityType.spawn fires the same FinalizeSpawnEvent as natural spawning, with the spawn type it is given, and
  // returns null when a listener cancels the spawn. Every mob spawned here is discarded again, with its mount.
  // A natural zombie is now and then a chicken jockey (a baby zombie that spawns riding a chicken). A rider requires
  // custom persistence, so the cap doesn't count it, as vanilla's cap doesn't: such a spawn doesn't use up a slot.
  {
    name: 'natural spawns are denied outside the world border and monsters are capped inside it; other spawns are not',
    check: server => {
      const level = server.overworld()
      const border = level.getWorldBorder()
      const cap = runAreaMonsterCap(border)
      if (cap != 9) throw 'Run area monster cap is ' + cap + ', expected 9 (border size ' + border.getSize() + ')'
      const zombie = Java.loadClass('net.minecraft.world.entity.EntityType').ZOMBIE
      const spawnType = Java.loadClass('net.minecraft.world.entity.MobSpawnType')
      const BlockPos = Java.loadClass('net.minecraft.core.BlockPos')
      const spawned = []
      const spawnAt = (x, z, type) => {
        const mob = zombie['spawn(net.minecraft.server.level.ServerLevel,net.minecraft.core.BlockPos,net.minecraft.world.entity.MobSpawnType)'](
          level, new BlockPos(Math.floor(x), 100, Math.floor(z)), type)
        if (mob != null) spawned.push(mob)
        return mob
      }
      // Whether the cap counts `mob` (see runAreaMonsterCount): not a rider or otherwise persistent.
      const counted = mob => !mob.isPersistenceRequired() && !mob.requiresCustomPersistence()
      const outsideX = border.getMaxX() + 8
      const midZ = border.getCenterZ()
      let before = 0
      let natural = 0
      let riders = 0
      let denied = false
      let mob = null
      try {
        if (spawnAt(outsideX, midZ, spawnType.NATURAL) != null) throw 'a natural zombie spawned outside the border'
        if (spawnAt(outsideX, midZ, spawnType.SPAWN_EGG) == null) throw 'a spawn-egg zombie was denied outside the border'
        before = runAreaMonsterCount(level, null)
        // Spawn until the first denial; uncounted riders don't use up an attempt.
        for (let attempts = 0; !denied && attempts <= cap; ) {
          mob = spawnAt(border.getCenterX(), midZ, spawnType.NATURAL)
          if (mob == null) denied = true
          else if (counted(mob)) { natural++; attempts++ }
          else riders++
        }
        if (!denied || natural != Math.max(0, cap - before)) throw natural + ' counted natural zombies spawned inside (and ' + riders +
          ' uncounted riders) with ' + before + ' already there, cap ' + cap + (denied ? '' : ', none denied')
        if (runAreaMonsterCount(level, null) != Math.max(cap, before)) throw 'monster count ' + runAreaMonsterCount(level, null) + ' after filling the cap'
        if (spawnAt(border.getCenterX(), midZ, spawnType.NATURAL) != null) throw 'a natural zombie spawned inside the border at the cap'
        if (spawnAt(border.getCenterX(), midZ, spawnType.SPAWNER) == null) throw 'a spawner zombie was denied inside the border at the cap'
        return true
      } finally {
        spawned.forEach(mob => {
          const mount = mob.getVehicle()
          if (mount != null) mount.discard()
          mob.discard()
        })
      }
    }
  },
  // --- end mob spawning ---

  // --- GregTech medical condition notices (server_scripts/medical_condition_notices.js) ---
  {
    name: 'every condition with a cure names a GT medical condition and a registered pill',
    check: server => {
      const conditions = Java.loadClass('com.gregtechceu.gtceu.api.registry.GTRegistries').MEDICAL_CONDITIONS
      Object.keys(MEDICAL_CONDITION_CURES).forEach(id => {
        if (conditions.get(smokeRL.parse(id)) == null) throw 'no GT medical condition ' + id
        const pill = MEDICAL_CONDITION_CURES[id]
        if (!smokeRegistries.ITEM.containsKey(smokeRL.parse(pill))) throw id + "'s cure " + pill + ' is not registered'
      })
      return true
    }
  },
  {
    name: 'a player who catches Cancer is told it and its cure, and told again when it is gone',
    check: server => {
      const medPlayer = Java.loadClass('net.neoforged.neoforge.common.util.FakePlayerFactory').getMinecraft(server.overworld())
      const medCancer = Java.loadClass('com.gregtechceu.gtceu.api.registry.GTRegistries').MEDICAL_CONDITIONS
        .get(smokeRL.parse('gtceu:carcinogen'))
      const medTracker = medicalGTCapabilities.getMedicalConditionTracker(medPlayer)
      let medFresh, medCaught, medCaughtText, medKnownIds, medCured, medGoneText, medPoisonText
      try {
        medFresh = medicalConditionChanges(medPlayer, {})
        if (medFresh.caught.length != 0) throw 'a fresh player already has ' + Object.keys(medFresh.now)
        medTracker.progressCondition(medCancer, 1)
        medCaught = medicalConditionChanges(medPlayer, medFresh.now)
        if (medCaught.caught.length != 1 || String(medCaught.caught[0].id) != 'gtceu:carcinogen') {
          throw 'caught ' + medCaught.caught.map(c => String(c.id)) + ', expected gtceu:carcinogen'
        }
        medCaughtText = medicalCaughtMessage(medCaught.caught[0]).getString()
        if (medCaughtText.indexOf('Cancer') < 0 || medCaughtText.indexOf('RadAway') < 0) throw 'the caught message is: ' + medCaughtText
        // The per-tick check runs (a fake player's messages go nowhere) and remembers the condition.
        medicalNotify(medPlayer)
        medKnownIds = Object.keys(medicalKnownConditions[String(medPlayer.getStringUuid())] || {})
        if (medKnownIds.indexOf('gtceu:carcinogen') < 0) throw 'the tick check knows ' + medKnownIds + ', expected gtceu:carcinogen'
        // GT flags a cured condition and drops it on its next tick, as after a pill.
        medTracker.removeMedicalCondition(medCancer)
        medTracker.tick()
        medCured = medicalConditionChanges(medPlayer, medCaught.now)
        if (medCured.gone.length != 1 || medCured.caught.length != 0) {
          throw 'after the cure: ' + medCured.gone.length + ' gone, ' + medCured.caught.length + ' caught'
        }
        medGoneText = medicalGoneMessage(medCured.gone[0]).getString()
        if (medGoneText.indexOf('Cancer') < 0) throw 'the gone message is: ' + medGoneText
        // Poisoning (from holding a poisonous material) has no pill and heals once the player isn't exposed.
        medPoisonText = medicalCaughtMessage(Java.loadClass('com.gregtechceu.gtceu.api.registry.GTRegistries')
          .MEDICAL_CONDITIONS.get(smokeRL.parse('gtceu:poison'))).getString()
        if (medPoisonText.indexOf('No pill') < 0 || medPoisonText.indexOf('wears off') < 0) throw 'the poison message is: ' + medPoisonText
        return true
      } finally {
        medTracker.removeMedicalCondition(medCancer)
        medTracker.tick()
        delete medicalKnownConditions[String(medPlayer.getStringUuid())]
      }
    }
  }
  // --- end GregTech medical condition notices ---
]

if (JsonIO.read('smoke-test.json') != null) {
  ServerEvents.loaded(event => {
    const server = event.server
    const runAssertions = () => {
      let failures = 0
      SMOKE_TEST_ASSERTIONS.forEach(assertion => {
        let ok = false
        let detail = ''
        try {
          ok = assertion.check(server) === true
        } catch (e) {
          detail = ' (' + e + ')'
        }
        if (!ok) failures++
        console.info('SMOKE-TEST ' + (ok ? 'ok    ' : 'FAILED') + ': ' + assertion.name + detail)
      })
      console.info('SMOKE-TEST RESULT: ' + (failures === 0 ? 'PASS' : 'FAIL') +
        ' (' + (SMOKE_TEST_ASSERTIONS.length - failures) + '/' + SMOKE_TEST_ASSERTIONS.length + ' assertions passed)')
    }
    // ProjectE only builds its EMC map on player join or /reload, so reload first and
    // wait (bounded) until cobblestone has EMC before asserting anything. If it never
    // gets EMC, fail once with a clear reason instead of every EMC assertion failing.
    let attempts = 0
    const waitForEmc = () => {
      let done = true
      try {
        if (smokeEmc('minecraft:cobblestone') == 0) {
          if (++attempts < SMOKE_EMC_WAIT_SECONDS) {
            done = false
            server.scheduleInTicks(20, waitForEmc)
            return
          }
          console.info('SMOKE-TEST FAILED: EMC map not built (cobblestone EMC still 0 after ' + SMOKE_EMC_WAIT_SECONDS + 's)')
          console.info('SMOKE-TEST RESULT: FAIL (EMC map not built)')
          return
        }
        runAssertions()
      } catch (e) {
        console.error('SMOKE-TEST RESULT: FAIL (' + e + ')')
      } finally {
        if (done) server.runCommandSilent('stop')
      }
    }
    server.runCommandSilent('reload')
    server.scheduleInTicks(20, waitForEmc)
  })
}
