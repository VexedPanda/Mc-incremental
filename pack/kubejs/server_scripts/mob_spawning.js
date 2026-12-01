// Natural mob spawning sized for the Run area.
//
// Vanilla sizes its mob caps for a player who can roam: the monster cap is 70 x (chunks within 8 of a player) / 289,
// which for one player is 70 x 289 / 289 = 70 whatever the view or simulation distance, because the chunk count
// (DistanceManager's natural spawn counter) counts chunk positions, not loaded chunks. Vanilla spreads those 70 over
// the 17x17-chunk spawn range, about 0.24 per chunk. In a Run the world border shuts natural spawning out of every
// chunk not wholly inside it (ServerChunkCache.tickChunks), so the whole cap fills the 3x3-chunk Run area instead:
// up to 70 monsters in 48x48 blocks, about 30 times vanilla's density, and mostly in caves and the area's corners,
// since nothing spawns within 24 blocks of a player or of the world spawn (the Run area's middle). A pack's group
// members also drift up to about 15 blocks from its first spawn, into loaded chunks past the border, where they
// can never get in (the border blocks mobs as it blocks players) and keep counting against the cap.
//
// So, for natural spawns only (spawners, trial spawners, spawn eggs, raids and patrols, structures' fixed spawns
// and commands are untouched):
// - nothing spawns outside the world border, whatever its category;
// - monsters stop spawning once the border holds RUN_AREA_MONSTERS_PER_CHUNK per chunk of its area, counted as
//   vanilla counts its cap (monster-category mobs that may despawn, so named or otherwise persistent ones don't
//   count). Nether fortress spawns are natural spawns, so they fill the same cap.
// A border too big for the cap to bind (no Run yet, or a server that removed it) leaves vanilla's own cap in charge.

const RUN_AREA_MONSTERS_PER_CHUNK = 1
// Vanilla's monster cap for one player (MobCategory.MONSTER's max instances per chunk, x 289 / 289).
const VANILLA_MONSTER_CAP = 70

// RUN_AREA_MONSTERS_PER_CHUNK = 1 is 9 monsters in the 3x3-chunk Run area, against vanilla's 70 per 289 chunks
// (0.24 per chunk, about 2 in 9 chunks): about 4 times vanilla's density. The slack keeps mob drops a usable
// renewable (docs/research/emc-economy.md): a farm that kills what spawns keeps the count under the cap, so the cap
// limits the standing crowd rather than a farm's rate.

const spawnMobCategory = Java.loadClass('net.minecraft.world.entity.MobCategory')
const spawnMobSpawnType = Java.loadClass('net.minecraft.world.entity.MobSpawnType')
const spawnMob = Java.loadClass('net.minecraft.world.entity.Mob')
const spawnAABB = Java.loadClass('net.minecraft.world.phys.AABB')
const spawnEntityTypes = Java.loadClass('net.minecraft.core.registries.BuiltInRegistries').ENTITY_TYPE
const spawnRL = Java.loadClass('net.minecraft.resources.ResourceLocation')

// KubeJS's getType() gives an entity's id rather than its EntityType, so look the type up by id.
const isMonster = entity => spawnEntityTypes.get(spawnRL.parse(entity.getType())).getCategory() == spawnMobCategory.MONSTER

// The monster cap of the area inside `border`: RUN_AREA_MONSTERS_PER_CHUNK for each 16x16 of its area.
// Server scripts share one scope, so smoke_test.js uses these two as well.
const runAreaMonsterCap = border => Math.floor(RUN_AREA_MONSTERS_PER_CHUNK * border.getSize() * border.getSize() / 256)

// Monsters inside the border that count against the cap, as vanilla's cap counts them.
const runAreaMonsterCount = (level, except) => {
  const border = level.getWorldBorder()
  const box = new spawnAABB(border.getMinX(), level.getMinBuildHeight(), border.getMinZ(),
    border.getMaxX(), level.getMaxBuildHeight(), border.getMaxZ())
  let count = 0
  level['getEntities(net.minecraft.world.entity.Entity,net.minecraft.world.phys.AABB)'](null, box).forEach(entity => {
    if (entity == except || !(entity instanceof spawnMob) || !entity.isAlive()) return
    if (!isMonster(entity)) return
    if (entity.isPersistenceRequired() || entity.requiresCustomPersistence()) return
    count++
  })
  return count
}

// Fired by NeoForge's FinalizeSpawnEvent, before the mob joins the level; cancelling it keeps the mob out.
EntityEvents.checkSpawn(event => {
  if (event.getType() != spawnMobSpawnType.NATURAL) return
  const level = event.getLevel()
  const border = level.getWorldBorder()
  if (!border.isWithinBounds(event.x, event.z)) {
    event.cancel()
    return
  }
  const mob = event.getEntity()
  if (!isMonster(mob)) return
  const cap = runAreaMonsterCap(border)
  if (cap >= VANILLA_MONSTER_CAP) return
  if (runAreaMonsterCount(level, mob) >= cap) event.cancel()
})
