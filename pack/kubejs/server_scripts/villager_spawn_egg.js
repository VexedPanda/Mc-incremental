// A craftable villager spawn egg, so every Run can get villagers (and so trading) even though villages turn up in
// only about 2.4% of Run areas (docs/research/dimensions.md). Skyblock packs solve the same lack this way.
//
// The recipe mirrors curing a zombie villager: zombie remains, a golden apple and bread, plus the villager's
// emerald. ProjectE prices the egg from this recipe, like any other crafted item.

ServerEvents.recipes(event => {
  event.shaped('minecraft:villager_spawn_egg', [
    'RER',
    'BGB',
    'RBR'
  ], {
    R: 'minecraft:rotten_flesh',
    B: 'minecraft:bread',
    G: 'minecraft:golden_apple',
    E: 'minecraft:emerald'
  }).id('mcincremental:villager_spawn_egg')
})
