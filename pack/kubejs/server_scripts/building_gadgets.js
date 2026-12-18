// Building Gadgets 2 at HV: each gadget is built around a GregTech HV power unit, so it arrives with GT's HV
// tier, before the first Cleanroom (every part below has a Cleanroom-free route). The gadgets run on FE; a GT
// battery buffer or charger fills them from EU (gtceu.yaml nativeEUToFE, 4 FE per EU).
//
// The Cut/Paste Gadget is why the mod is in the Pack: it lifts a built setup (a Cleanroom and the machines in it)
// out of one Run area and pastes it into the next, so it doesn't have to be rebuilt by hand every Prestige.
// Each gadget's part says what it does: sensors read a structure, emitters place it, robot arms move it,
// conveyors and pistons place blocks. The Template Manager uses no power and keeps its own recipe.
//
// ProjectE prices each gadget from these recipes, like any other crafted item.

ServerEvents.recipes(event => {
  const gadgets = {
    gadget_cut_paste: ['PSP', 'AUA', 'PEP'],
    gadget_copy_paste: ['PSP', 'CUC', 'PEP'],
    gadget_building: ['PVP', 'CUC', 'PTP'],
    gadget_exchanging: ['PAP', 'CUC', 'PTP'],
    gadget_destruction: ['PEP', 'CUC', 'PTP']
  }
  const key = {
    U: 'gtceu:hv_power_unit',
    P: 'gtceu:stainless_steel_plate',
    C: '#gtceu:circuits/hv',
    S: 'gtceu:hv_sensor',
    E: 'gtceu:hv_emitter',
    A: 'gtceu:hv_robot_arm',
    V: 'gtceu:hv_conveyor_module',
    T: 'gtceu:hv_electric_piston'
  }
  Object.keys(gadgets).forEach(gadget => {
    event.remove({ id: `buildinggadgets2:${gadget}` })
    const pattern = gadgets[gadget]
    const used = {}
    pattern.join('').split('').forEach(k => { used[k] = key[k] })
    event.shaped(`buildinggadgets2:${gadget}`, pattern, used).id(`mcincremental:${gadget}`)
  })
})
