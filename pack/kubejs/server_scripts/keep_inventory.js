// Keep inventory on death.
//
// Turns on the vanilla keepInventory gamerule every time the server loads, so
// new and existing worlds both get it (gamerules are stored per world, and
// vanilla has no pack-level default). A player who turns it off with /gamerule
// gets it back on the next restart.

ServerEvents.loaded(event => {
  event.server.runCommandSilent('gamerule keepInventory true')
})
