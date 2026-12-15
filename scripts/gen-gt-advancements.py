#!/usr/bin/env python3
"""Generate the GregTech Progression advancement tab from one table.

Rewrites pack/kubejs/data/mcincremental/advancement/gt/**.json (deleting gt files the table no longer has) and the
advancements.mcincremental.gt.* keys of pack/kubejs/assets/mcincremental/lang/en_us.json (other keys keep their place
and order). Nothing else. Idempotent: run it again and nothing changes.

    python3 scripts/gen-gt-advancements.py

Each description ends with "Next: ..." built from its children's `name`, so the text always matches the tree. Every
item ID and tag in a criterion or icon is checked against the committed game dump
(docs/research/emc-pricing/dump.txt.xz, its EMCDUMP and TAGDUMP lines): an unknown ID would silently drop the
advancement in game. File IDs are permanent: renaming one revokes it from players who earned it.

After adding or removing an entry, update the `tiers` table of the GregTech Progression assertion in
pack/kubejs/server_scripts/smoke_test.js (it checks the exact set) and run `packwiz refresh` in pack/.
"""
import json
import lzma
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADV_DIR = os.path.join(ROOT, 'pack/kubejs/data/mcincremental/advancement/gt')
LANG = os.path.join(ROOT, 'pack/kubejs/assets/mcincremental/lang/en_us.json')
DUMP = os.path.join(ROOT, 'docs/research/emc-pricing/dump.txt.xz')
KEY = 'advancements.mcincremental.gt.'
# Longest description, Next: line included. The Prestige mod wraps long advancement descriptions up to 300 px wide
# (AdvancementWidgetMixin; vanilla wraps them to the title's width), about 50 characters a line, so 600 characters is
# about 12 lines: a box that still fits on a small screen. Past that, cut the text rather than raising this.
MAX_DESCRIPTION = 600

TIERS = ['ulv', 'lv', 'mv', 'hv', 'ev', 'iv', 'luv', 'zpm', 'uv', 'uhv']
ENERGY_HATCHES = ['gtceu:%s_energy_input_hatch%s' % (t, s) for t in TIERS[1:]
                  for s in ([''] if TIERS.index(t) < 4 else ['', '_4a', '_16a'])]
MUFFLERS = ['gtceu:%s_muffler_hatch' % t for t in TIERS[1:9]]
INPUT_BUSES = ['gtceu:%s_input_bus' % t for t in TIERS]
MAINT = 'Needs exactly one Maintenance Hatch.'
EMI = "Use EMI's multiblock preview on the controller for the exact layout."

# id, parent, frame, announce, criterion (item ID, tag '#...' or list of IDs), icon (None: the criterion's first item),
# name (how a parent's "Next:" names this step), title, text (the description before "Next:"), tail (optional text
# for a leaf instead of "Next:", or extra words after it).
T = []


def adv(id, parent, frame, announce, items, name, title, text, icon=None, tail=None):
    T.append(dict(id=id, parent=parent, frame=frame, announce=announce, items=items, name=name, title=title,
                  text=text, icon=icon, tail=tail))


# --- root and steam ---
adv('root', None, 'task', True, '#gtceu:crafting_tools/hammer', 'a GregTech hammer', 'GregTech Progression',
    'Craft a GregTech hammer, the first tool of the climb. These advancements are kept across Prestiges.',
    icon='gtceu:iron_hammer')
adv('steam/bronze', 'root', 'task', True, 'gtceu:bronze_ingot', 'a Bronze ingot', 'Bronze Age',
    'Make bronze: 3 copper and 1 tin, mixed as dusts and smelted, or melted together in an alloy smelter. '
    'Bronze plates build the whole steam age.')
adv('steam/boiler', 'steam/bronze', 'task', True,
    ['gtceu:lp_steam_solid_boiler', 'gtceu:lp_steam_liquid_boiler', 'gtceu:lp_steam_solar_boiler'],
    'a small steam boiler', 'Building Up Steam',
    'Craft a low pressure steam boiler: bronze plates over bricks and a furnace, or a liquid or solar one.')
adv('steam/machine', 'steam/boiler', 'task', True,
    ['gtceu:lp_steam_macerator', 'gtceu:lp_steam_forge_hammer', 'gtceu:lp_steam_compressor',
     'gtceu:lp_steam_extractor', 'gtceu:lp_steam_alloy_smelter', 'gtceu:lp_steam_furnace',
     'gtceu:lp_steam_rock_crusher', 'gtceu:lp_steam_miner'],
    'a steam machine', 'Full Steam Ahead',
    'Craft your first steam machine on a Bronze Machine Casing. Steam machines run any recipe up to LV, and a '
    'steam macerator doubles your ore.')
adv('steam/coke_oven_brick', 'steam/machine', 'task', False, 'gtceu:coke_oven_brick', 'a Coke Oven Brick',
    'Brick by Brick',
    'Alloy-smelt sand and clay into Coke Oven Bricks (a steam alloy smelter works), or smelt Compressed Coke Clay '
    'shaped with a Brick Wooden Form.')
adv('steam/coke_oven_bricks', 'steam/coke_oven_brick', 'task', False, 'gtceu:coke_oven_bricks',
    'a Coke Oven Bricks block', 'Walls of Soot',
    'Craft 4 Coke Oven Bricks into a Coke Oven Bricks block, the oven\'s wall.')
adv('steam/coke_oven', 'steam/coke_oven_bricks', 'goal', True, 'gtceu:coke_oven', 'a Coke Oven', 'Black Gold',
    'Craft a Coke Oven (Coke Oven Bricks, iron plates and a wrench) and build it: a hollow 3x3x3 of Coke Oven '
    'Bricks with the controller in the middle of one face; up to 5 bricks can be Coke Oven Hatches for automation. '
    + EMI)
adv('steam/coke', 'steam/coke_oven', 'task', False, 'gtceu:coke_gem', 'Coke', 'Hot Coals',
    'Run the Coke Oven: each coal becomes Coke and 500 mB of creosote, no power needed.')
adv('steam/wrought_iron', 'steam/coke', 'task', False, 'gtceu:wrought_iron_ingot', 'a Wrought Iron ingot',
    'Wrought and Ready',
    'Smelt an iron ingot in a furnace to get Wrought Iron, which makes steel faster in the blast furnace and '
    'plates ULV machines.')
adv('steam/firebrick', 'steam/wrought_iron', 'task', False, 'gtceu:firebrick', 'a Firebrick', 'Fireproof',
    'Mix brick dust and clay dust into fireclay dust, compress it (a steam compressor works) and smelt the '
    'Compressed Fireclay into a Firebrick.')
adv('steam/firebricks', 'steam/firebrick', 'task', False, 'gtceu:firebricks', 'a Firebricks block', 'Kiln Walls',
    'Craft 4 Firebricks into a Firebricks block, the Primitive Blast Furnace\'s wall.')
adv('steam/primitive_blast_furnace', 'steam/firebricks', 'goal', True, 'gtceu:primitive_blast_furnace',
    'a Primitive Blast Furnace', 'Forged in Fire',
    'Craft a Primitive Blast Furnace (Firebricks, iron rods, screws and a plate) and build it from Firebricks '
    'around a hollow, open-topped core; it needs no hatches or power. ' + EMI)
adv('steam/steel', 'steam/primitive_blast_furnace', 'task', True, 'gtceu:steel_ingot', 'a Steel ingot',
    'Man of Steel',
    'Blast iron or wrought iron with coke, coal or charcoal in the Primitive Blast Furnace; wrought iron with coke '
    'is fastest. Steel defines LV.')

# --- ULV ---
adv('ulv/red_alloy', 'steam/steel', 'task', False, 'gtceu:red_alloy_ingot', 'a Red Alloy ingot', 'Seeing Red',
    'Alloy-smelt 1 copper with 4 redstone (a steam alloy smelter works) for Red Alloy, the wire and cable of ULV.')
adv('ulv/glass_tube', 'ulv/red_alloy', 'task', False, 'gtceu:glass_tube', 'a Glass Tube', 'Glass Act',
    'Alloy-smelt glass dust with a Ball Casting Mold (a steam alloy smelter works); glass dust comes from '
    'macerating glass, and the mold from an Empty Mold (4 steel plates, hammer and file) shaped with a hammer. '
    'Later a forming press or a fluid solidifier with molten glass does it too. The Vacuum Tube needs it.')
adv('ulv/circuit', 'ulv/glass_tube', 'task', True, '#gtceu:circuits/ulv', 'a ULV circuit', 'Tubular',
    'Make a ULV circuit: a Vacuum Tube is a Glass Tube, 2 steel bolts and 3 copper wires on the crafting table.',
    icon='gtceu:vacuum_tube')
adv('ulv/hull', 'ulv/circuit', 'task', True, 'gtceu:ulv_machine_hull', 'a ULV Machine Hull', 'Humble Beginnings',
    'Craft a ULV Machine Hull: a ULV Machine Casing (8 wrought iron plates) with wood plates, a wrought iron plate '
    'and 2 Red Alloy cables.')

# --- LV ---
adv('lv/circuit', 'ulv/hull', 'task', True, '#gtceu:circuits/lv', 'an LV circuit', 'Low Voltage',
    'Make an LV circuit: a Basic Electronic Circuit is a resin circuit board, 2 resistors, 2 Vacuum Tubes, Red '
    'Alloy cables and a steel plate, or the same in a circuit assembler.',
    icon='gtceu:basic_electronic_circuit')
adv('lv/hull', 'lv/circuit', 'task', True, 'gtceu:lv_machine_hull', 'an LV Machine Hull', 'Going Electric',
    'Craft an LV Machine Hull: an LV Machine Casing (8 steel plates) with wrought iron plates, a steel plate and '
    '2 tin cables. Every LV machine starts here.')
adv('lv/invar', 'lv/hull', 'task', False, 'gtceu:invar_ingot', 'an Invar ingot', 'Invariably Hot',
    'Alloy-smelt 2 iron dust with 1 nickel dust into Invar.')
adv('lv/heatproof_casing', 'lv/invar', 'task', False, 'gtceu:heatproof_machine_casing', 'a Heat Proof Casing',
    'Heat Shield',
    'Craft Heat Proof Invar Machine Casings from 6 invar plates and an invar frame (hammer and wrench, or a welder).')
adv('lv/cupronickel', 'lv/heatproof_casing', 'task', False, 'gtceu:cupronickel_ingot', 'a Cupronickel ingot',
    'Two-Tone Metal', 'Alloy-smelt copper and nickel into Cupronickel, the first coil metal.')
adv('lv/cupronickel_coil', 'lv/cupronickel', 'task', False, 'gtceu:cupronickel_coil_block',
    'a Cupronickel Coil Block', 'Coiled Up',
    'Spool 8 cupronickel double wires, 8 bronze foils and molten tin alloy in an LV Spooler: coils come from the '
    'spooler here, not the assembler. Cupronickel coils reach 1800 K.')
adv('lv/maintenance_hatch', 'lv/cupronickel_coil', 'task', False, 'gtceu:maintenance_hatch', 'a Maintenance Hatch',
    'Some Assembly Required',
    'Craft a Maintenance Hatch from an LV hull and one of each GregTech tool (or in an assembler). Nearly every '
    'electric multiblock needs exactly one.')
adv('lv/energy_hatch', 'lv/maintenance_hatch', 'task', False, ENERGY_HATCHES, 'an Energy Hatch', 'Plugged In',
    'Craft an Energy Input Hatch: an LV hull, 2 tin cables and an LV Voltage Coil. Two LV hatches in one '
    'multiblock give it MV power.', icon='gtceu:lv_energy_input_hatch')
adv('lv/muffler', 'lv/energy_hatch', 'task', False, MUFFLERS, 'a Muffler Hatch', 'Exhaust Note',
    'Craft a Muffler Hatch from an LV hull, an LV motor, a bronze pipe and a tin rotor; smoky multiblocks need one.', icon='gtceu:lv_muffler_hatch')
adv('lv/input_bus', 'lv/muffler', 'task', False, INPUT_BUSES, 'an Input Bus', 'Load Bearing',
    'Assemble an Input Bus in an assembler: a hull with a chest (ULV) or wood crate (LV) and glue or plastic; there '
    'is no crafting-table recipe. Output buses and fluid hatches are made the same way.',
    icon='gtceu:lv_input_bus')
adv('lv/electric_blast_furnace', 'lv/input_bus', 'goal', True, 'gtceu:electric_blast_furnace',
    'an Electric Blast Furnace', 'Hotter Than Bronze',
    'Craft an Electric Blast Furnace (3 vanilla blast furnaces, a Heat Proof Casing, LV circuits, tin cables) and build it from '
    'Heat Proof Casings and two rings of matching coils, with a Muffler Hatch on top, 1-2 Energy Hatches, buses and '
    '1 Maintenance Hatch. Every blast recipe needs MV power, so give it two LV Energy Hatches. ' + EMI)

# --- MV ---
adv('mv/gallium_arsenide', 'lv/electric_blast_furnace', 'task', False, 'gtceu:gallium_arsenide_dust',
    'Gallium Arsenide', 'Semiconductor',
    'Mix 1 gallium and 1 arsenic dust into 2 gallium arsenide (LV mixer). Gallium: bathe crushed bauxite (mica '
    'veins) in sodium persulfate (70%), macerate refined bauxite (14%), or electrolyse Nether sphalerite. Arsenic: '
    'centrifuge realgar (copper-tin veins) or electrolyse cobaltite (MV). Every diode and silicon boule needs '
    'a small pile.')
adv('mv/circuit', 'mv/gallium_arsenide', 'task', True, '#gtceu:circuits/mv', 'an MV circuit',
    'Medium Voltage',
    'Make an MV circuit: a Good Electronic Circuit is a phenolic printed circuit board (wood pulp and glue in an LV '
    'assembler, then 8 silver wires), 2 Basic Electronic Circuits, 2 diodes and copper wire. Diodes come from an LV '
    'assembler: 4 fine copper wires, a small pile of gallium arsenide and molten glass.',
    icon='gtceu:good_electronic_circuit')
adv('mv/aluminium', 'mv/circuit', 'task', True, 'gtceu:aluminium_ingot', 'an Aluminium ingot', 'Light Metal',
    'No MV machine is needed. Get aluminium dust in an LV Electrolyzer from sapphire or green sapphire dust (deep '
    'sapphire veins), or as a macerating byproduct; bauxite and ruby electrolysis need an MV Electrolyzer, so they '
    'come later. Blast it in the Electric Blast Furnace (1700 K: cupronickel coils do) with two LV Energy Hatches, '
    'which together give MV power. Aluminium defines MV.')
adv('mv/hull', 'mv/aluminium', 'task', True, 'gtceu:mv_machine_hull', 'an MV Machine Hull', 'Stepping Up',
    'Craft an MV Machine Hull: an MV Machine Casing (8 aluminium plates) with wrought iron plates, an aluminium plate '
    'and 2 copper cables.')
adv('mv/pyrolyse_oven', 'mv/hull', 'goal', True, 'gtceu:pyrolyse_oven', 'a Pyrolyse Oven', 'Up in Smoke',
    'Craft a Pyrolyse Oven (MV hull, MV pistons and pump, cupronickel wire) and build it from ULV Machine Casings '
    'around matching coils, with exactly one Muffler Hatch, 1-2 Energy Hatches and buses. ' + MAINT + ' It turns '
    'logs into charcoal, creosote, wood gas and heavy oil. ' + EMI,
    tail='This branch ends here.')

# --- HV ---
# Every HV circuit needs transistors (silicon plates, so silicon ingots at 2273 K, so Kanthal coils) and polyethylene,
# and IC/RAM chips from silicon wafers, so all of that comes before hv/circuit.
adv('hv/polyethylene', 'mv/hull', 'task', False, 'gtceu:polyethylene_plate', 'a Polyethylene sheet',
    'Plastic Fantastic',
    'Distill biomass into ethanol (MV distillery), react it with sulfuric acid into ethylene (MV chemical reactor), '
    'then react ethylene with oxygen or air and solidify the molten polyethylene with a plate mold. Transistors, '
    'capacitors and circuit boards need it before HV.')
adv('hv/silicon_boule', 'hv/polyethylene', 'task', True, 'gtceu:silicon_boule', 'a Silicon Boule', 'Crystal Growth',
    'Blast 32 silicon dust and a small pile of gallium arsenide at 1784 K with MV power (cupronickel coils do), for '
    '7.5 minutes. Silicon dust: furnace sand into glass, macerate it, centrifuge the glass dust into silicon dioxide '
    'and electrolyse 3 of that into 1 silicon (all LV); bentonite or talc electrolysis (MV) gives more.')
adv('hv/wafer', 'hv/silicon_boule', 'task', False,
    ['gtceu:ilc_chip', 'gtceu:ram_chip', 'gtceu:ulpic_chip', 'gtceu:cpu_chip'], 'a wafer chip', 'Chip Off the Block',
    'Cut the boule into 16 Silicon Wafers (MV cutter, with water or lubricant), engrave each in an MV Laser Engraver '
    'and cut it again into chips: a ruby lens makes IC Chips, emerald RAM Chips, sapphire ULPIC Chips and diamond '
    'CPU Chips. Lenses come from an MV lathe on a gem plate (cut from a gem block); coloured glass lenses need an HV '
    'chemical bath. An ULPIC Chip makes an MV Energy Hatch.', icon='gtceu:ram_chip')
adv('hv/kanthal', 'hv/wafer', 'task', False, 'gtceu:kanthal_ingot', 'a Kanthal ingot', 'Hot Stuff',
    'Mix iron, aluminium and chromium dust into kanthal (MV mixer; chromium from ruby or chromite electrolysis), '
    'blast it at 1800 K with HV power, which two MV Energy Hatches give, and cool the hot ingot in an MV chemical '
    'bath with water; no Vacuum Freezer needed.')
adv('hv/kanthal_coil', 'hv/kanthal', 'task', False, 'gtceu:kanthal_coil_block', 'a Kanthal Coil Block',
    'Turning Up the Heat',
    'Spool 8 kanthal double wires, 8 aluminium foils and molten copper in an MV Spooler. Kanthal coils reach 2700 K, '
    'enough for silicon ingots now and titanium later.')
adv('hv/transistor', 'hv/kanthal_coil', 'task', False, 'gtceu:transistor', 'a Transistor', 'Switched On',
    'Blast silicon dust into a hot silicon ingot at 2273 K with MV power (Kanthal coils: cupronickel cannot), cool it '
    'in an MV chemical bath with water and make plates. An MV assembler turns a silicon plate, 6 fine tin wires and '
    'molten polyethylene into 8 transistors.')
adv('hv/circuit', 'hv/transistor', 'task', True, '#gtceu:circuits/hv', 'an HV circuit', 'High Voltage',
    'Make an HV circuit; neither route needs a Cleanroom. An Advanced Integrated Circuit (LV circuit assembler) takes '
    '2 Good Integrated Circuits, 2 IC Chips, 2 RAM Chips, 4 transistors, electrum fine wire and annealed copper '
    'bolts; a Microprocessor Assembly (MV circuit assembler) takes a plastic circuit board, 2 Microprocessors (CPU '
    'Chips), inductors, capacitors and 4 RAM Chips. Set up the Microprocessor line: EV circuits are made from it.',
    icon='gtceu:advanced_integrated_circuit')
adv('hv/stainless_steel', 'hv/circuit', 'task', True, 'gtceu:stainless_steel_ingot', 'a Stainless Steel ingot',
    'Spotless',
    'Mix 6 iron, nickel, manganese and chromium dusts into stainless steel dust (MV mixer), then blast it at 1700 K '
    'with HV power (two MV Energy Hatches). Stainless steel defines HV.')
adv('hv/hull', 'hv/stainless_steel', 'task', True, 'gtceu:hv_machine_hull', 'an HV Machine Hull', 'Stainless',
    'Craft an HV Machine Hull: an HV Machine Casing (8 stainless steel plates) with polyethylene sheets, a stainless '
    'plate and 2 gold cables.')
adv('hv/multi_smelter', 'hv/hull', 'goal', True, 'gtceu:multi_smelter', 'a Multi Smelter', 'Mass Production',
    'Craft a Multi Smelter (3 furnaces, a Heat Proof Casing, HV circuits, copper cables) and build it from Heat '
    'Proof Casings around a ring of matching coils, with a Muffler Hatch, 1-2 Energy Hatches and buses. ' + MAINT
    + ' It runs furnace and alloy smelter recipes. ' + EMI, tail='This branch ends here.')
adv('iv/ptfe', 'hv/hull', 'task', False, 'gtceu:polytetrafluoroethylene_plate', 'a PTFE sheet', 'Teflon Don',
    'React 2 chloroform (methane and chlorine) with 4 hydrofluoric acid (hydrogen and fluorine; fluorine from '
    'electrolysing mica or lepidolite) into tetrafluoroethylene in an HV chemical reactor, react that with oxygen or '
    'air, and solidify the molten PTFE with a plate mold.')
adv('hv/inert_casing', 'iv/ptfe', 'task', False, 'gtceu:inert_machine_casing', 'a Chemically Inert Casing',
    'Nonstick',
    'Coat a Solid Steel Machine Casing (6 steel plates and a steel frame) with 216 mB of molten PTFE in an assembler.')
adv('hv/large_chemical_reactor', 'hv/inert_casing', 'goal', True, 'gtceu:large_chemical_reactor',
    'a Large Chemical Reactor', 'Better Living Through Chemistry',
    'Craft a Large Chemical Reactor (HV hull and motor, stainless rotor, PTFE pipes, HV circuits) and build it from '
    'Chemically Inert Casings around one PTFE Pipe Casing, with exactly one heating coil, 1-2 Energy Hatches and any '
    'buses and hatches. ' + MAINT + ' ' + EMI,
    tail='Later chemistry needs it: radon, iridium, naquadah and PBI steps are Large Chemical Reactor only.')
adv('hv/clean_casing', 'hv/hull', 'task', False, 'gtceu:clean_machine_casing', 'a Clean Stainless Steel Casing',
    'Squeaky Clean', 'Craft Clean Stainless Steel Casings from 6 stainless steel plates and a stainless steel frame.')
adv('hv/cracker', 'hv/clean_casing', 'goal', True, 'gtceu:cracker', 'a Cracker', 'Crack It Open',
    'Craft a Cracking Unit (4 cupronickel coils, 2 HV pumps, an HV hull, HV circuits) and build it from Clean '
    'Stainless Steel Casings and matching coils, with exactly one Muffler Hatch, 1-2 Energy Hatches and fluid hatches. '
    + MAINT + ' It cracks gases and fuels with steam or hydrogen. ' + EMI, tail='This branch ends here.')
adv('hv/plascrete', 'hv/hull', 'task', False, 'gtceu:plascrete', 'Plascrete', 'Concrete Plans',
    'Assemble Plascrete from a steel frame, 6 polyethylene sheets and molten concrete (LV mixer: stone dust, clay '
    'dust and water).')
adv('hv/filter_casing', 'hv/plascrete', 'task', False, 'gtceu:filter_casing', 'a Filter Casing', 'Air Filter',
    'Craft a Filter Casing from iron bars, 3 item filters (8 zinc foils around a steel plate), an MV motor, a steel '
    'frame and a steel rotor.')
adv('hv/cleanroom', 'hv/filter_casing', 'goal', True, 'gtceu:cleanroom', 'a Cleanroom', 'Dust-Free Zone',
    'Craft a Cleanroom (HV hull and motors, stainless rotors, item filters, HV circuits) and build a room of '
    'Plascrete or Cleanroom Glass walls under a ceiling of Filter Casings, with iron doors and 1-3 Energy Hatches. '
    + MAINT + ' Every EV to ZPM circuit, LPIC chip cutting (so the HV Energy Hatch), all phosphorus-wafer work '
    'and fusion parts must be made inside one. ' + EMI)

# --- EV ---
adv('ev/circuit', 'hv/cleanroom', 'task', True, '#gtceu:circuits/ev', 'an EV circuit', 'Extreme Voltage',
    'Every EV circuit needs a Cleanroom. The first is the Microprocessor Supercomputer: an MV circuit assembler in '
    'the Cleanroom, with a plastic circuit board, 2 Microprocessor Assemblies, 4 diodes, 4 RAM Chips, electrum fine '
    'wire and blue alloy bolts (silver with electrotine, itself redstone and electrum).',
    icon='gtceu:micro_processor_computer')
adv('hv/frostproof_casing', 'ev/circuit', 'task', False, 'gtceu:frostproof_machine_casing', 'a Frost Proof Casing',
    'Chill Out',
    'Craft Frost Proof Aluminium Machine Casings from 6 aluminium plates and an aluminium frame.')
adv('hv/vacuum_freezer', 'hv/frostproof_casing', 'goal', True, 'gtceu:vacuum_freezer', 'a Vacuum Freezer',
    'Cool Down',
    'Craft a Vacuum Freezer (3 HV pumps, a Frost Proof Casing, 3 EV circuits, gold cables) and build a hollow cube of '
    'Frost Proof Casings with 1-2 Energy Hatches and buses or hatches. ' + MAINT + ' Hot titanium and nearly every '
    'hotter metal can only be cooled here. ' + EMI)
adv('ev/titanium', 'hv/vacuum_freezer', 'task', True, 'gtceu:titanium_ingot', 'a Titanium ingot', 'Titan',
    'React rutile (a bauxite or ilmenite byproduct), carbon and chlorine into titanium tetrachloride (HV chemical '
    'reactor), then blast it with magnesium, or blast titanium dust, at 1941 K: Kanthal coils and HV power. Cool the '
    'hot ingot in the Vacuum Freezer. Titanium defines EV.')
adv('ev/hull', 'ev/titanium', 'task', True, 'gtceu:ev_machine_hull', 'an EV Machine Hull', 'Titanic',
    'Craft an EV Machine Hull: an EV Machine Casing (8 titanium plates) with polyethylene sheets, a titanium plate '
    'and 2 aluminium cables.')
adv('ev/solid_casing', 'ev/hull', 'task', False, 'gtceu:solid_machine_casing', 'a Solid Steel Casing',
    'Rock Solid', 'Craft Solid Steel Machine Casings from 6 steel plates and a steel frame.')
adv('ev/implosion_compressor', 'ev/solid_casing', 'goal', True, 'gtceu:implosion_compressor',
    'an Implosion Compressor', 'Under Pressure',
    'Craft an Implosion Compressor (3 obsidian, a Solid Steel Casing, HV circuits, gold cables) and build a hollow '
    'cube of Solid Steel Casings with exactly one Muffler Hatch, 1-2 Energy Hatches and buses. ' + MAINT + ' 4 '
    'diamond dust and 4 TNT make 3 diamonds. ' + EMI, tail='This branch ends here.')
adv('ev/distillation_tower', 'ev/circuit', 'goal', True, 'gtceu:distillation_tower', 'a Distillation Tower',
    'Tower of Power',
    'Craft a Distillation Tower (HV hull and pumps, stainless pipes, EV circuits) and stack hollow layers of Clean '
    'Stainless Steel Casings: the bottom layer holds the controller, 1-2 Energy Hatches and exactly one fluid input '
    'hatch, and each layer above takes one fluid output hatch. ' + MAINT + ' ' + EMI,
    tail='Keep it: osmium, ethylene from cracking and helium from liquid air all go through it.')
adv('ev/nichrome_coil', 'ev/hull', 'task', False, 'gtceu:nichrome_coil_block', 'a Nichrome Coil Block',
    'Red Hot',
    'Mix 4 nickel and 1 chromium into nichrome, blast it at 2700 K with EV power (two HV Energy Hatches, whose LPIC '
    'Chips are cut in the Cleanroom, give it) and cool it in the Vacuum Freezer, then spool 8 nichrome double wires, '
    '8 stainless foils and molten aluminium in an HV Spooler. Nichrome coils reach 3600 K.',
    tail='Next: put them in your Electric Blast Furnace and go for tungstensteel.')

# --- IV ---
adv('iv/circuit', 'ev/hull', 'task', True, '#gtceu:circuits/iv', 'an IV circuit', 'Insane Voltage',
    'Make an IV circuit in the Cleanroom; all of them need one. The first is the Microprocessor Mainframe: an HV '
    'circuit assembler with 2 aluminium frames, 2 Microprocessor Supercomputers, 8 inductors, 16 capacitors, 16 RAM '
    'Chips and annealed copper wire.', icon='gtceu:quantum_processor_assembly')
adv('iv/tungsten_steel', 'iv/circuit', 'task', True, 'gtceu:tungsten_steel_ingot', 'a Tungstensteel ingot',
    'Heavy Metal',
    'Tungsten is End-only: scheelite or tungstate ore, or centrifuged end stone dust (4% tungstate). Bathe it in '
    'hydrochloric acid (EV chemical bath) and electrolyse the tungstic acid (EV). Mix tungsten and steel dust (EV '
    'mixer), blast at 3000 K with Nichrome coils and EV power, and cool the hot ingot in the Vacuum Freezer. '
    'Tungstensteel defines IV.')
adv('iv/hull', 'iv/tungsten_steel', 'task', True, 'gtceu:iv_machine_hull', 'an IV Machine Hull', 'Tungstensteel',
    'Craft an IV Machine Hull: an IV Machine Casing (8 tungstensteel plates) with PTFE sheets, a tungstensteel plate '
    'and 2 platinum cables. Platinum: dissolve purified chalcopyrite or pentlandite in nitric acid for platinum '
    'group sludge, centrifuge that with aqua regia (HV) and electrolyse the raw platinum (MV).')
adv('iv/assembly_line_casing', 'iv/hull', 'task', False, 'gtceu:assembly_line_casing',
    'an Assembly Line Casing', 'Control Freak',
    'Craft Assembly Line Casings from an HPIC chip, 4 EV circuits, an IV sensor, emitter and motor and a '
    'tungstensteel frame. HPIC: phosphorus wafers (HV boule, 2484 K, nitrogen) engraved with a brown lens, then '
    'indium gallium phosphide and molten vanadium gallium (IV chemical reactor), all in the Cleanroom; indium needs '
    'Nether sphalerite. IV sensors and emitters each need a quantum star (nether star and radon).')
adv('iv/assembly_line_unit', 'iv/assembly_line_casing', 'task', False, 'gtceu:assembly_line_unit',
    'an Assembly Line Unit', 'Moving Parts',
    'Craft Assembly Line Units from steel plates, 2 ruridit gears, 2 IV robot arms and a tungstensteel frame. '
    'Ruridit is 2 ruthenium and 1 iridium (IV mixer): ruthenium from the inert metal mixture of platinum group '
    'sludge (EV chemical reactor), iridium from its rarest metal mixture (IV Large Chemical Reactor).')
adv('iv/assembly_line', 'iv/assembly_line_unit', 'goal', True, 'gtceu:assembly_line', 'an Assembly Line',
    'Production Line',
    'Craft an Assembly Line (IV hull, 2 IV robot arms, 4 Assembly Line Casings, IV circuits) and build its slices '
    'from Assembly Line Casings and Units, gratings, Laminated Glass and Solid Steel Casings: ULV Input Buses only, up '
    'to 4 fluid input hatches, 1-2 Energy Hatches, a data access hatch and one output bus at the far end; no '
    'Maintenance Hatch. Its recipes need research: scan the item onto a data stick (Cleanroom-made) in a Scanner. '
    + EMI, tail='This branch ends here.')
adv('iv/rtm_alloy_coil', 'iv/hull', 'task', False, 'gtceu:rtm_alloy_coil_block', 'an RTM Alloy Coil Block',
    'White Hot',
    'Mix 4 ruthenium, 2 tungsten and 1 molybdenum (Nether or End veins) into RTM alloy, blast it at 3000 K with EV '
    'power and cool it in the Vacuum Freezer, then spool 8 RTM alloy double wires, 8 vanadium steel foils and molten '
    'nichrome in an EV Spooler. RTM coils reach 4500 K, enough for rhodium-plated palladium.')
adv('iv/hssg_coil', 'iv/rtm_alloy_coil', 'task', False, 'gtceu:hssg_coil_block', 'an HSS-G Coil Block',
    'Tool Steel',
    'Mix 5 tungstensteel, 1 chromium, 2 molybdenum and 1 vanadium into HSS-G, blast it at 4200 K (RTM coils, EV '
    'power) and cool it in the Vacuum Freezer, then spool 8 HSS-G double wires, 8 tungsten carbide foils and molten '
    'tungsten in an IV Spooler. HSS-G coils reach 5400 K; naquadah needs 5000 K, which RTM coils never reach '
    'below ZPM power.', tail='Next: put them in your Electric Blast Furnace and go for naquadah.')

# --- LuV ---
adv('luv/circuit', 'iv/hull', 'task', True, '#gtceu:circuits/luv', 'a LuV circuit', 'Ludicrous Voltage',
    'Make a LuV circuit in the Cleanroom. The Nanoprocessor Mainframe (EV circuit assembler) takes 2 aluminium '
    'frames, 2 Nanoprocessor Supercomputers, SMD inductors and capacitors and 16 RAM Chips. Nano CPU Chips are CPU '
    'wafers treated with carbon fibers and molten glowstone (EV chemical reactor); NOR chips need phosphorus wafers.',
    icon='gtceu:nano_processor_mainframe')
adv('luv/rhodium_plated_palladium', 'luv/circuit', 'task', True, 'gtceu:rhodium_plated_palladium_ingot',
    'a Rhodium-Plated Palladium ingot', 'Precious',
    'Palladium comes from the raw palladium of platinum group sludge (MV chemical reactor, hydrochloric acid), rhodium '
    'from the rhodium sulfate of its inert metal mixture (EV chemical reactor, then MV electrolyzer). Mix 3 palladium '
    'and 1 rhodium dust (IV mixer), blast at 4500 K with RTM Alloy coils and IV power (two EV Energy Hatches: MPIC '
    'chips from phosphorus wafers, cut in the Cleanroom), and cool the hot ingot in the '
    'Vacuum Freezer. It defines LuV.')
adv('luv/hull', 'luv/rhodium_plated_palladium', 'task', True, 'gtceu:luv_machine_hull', 'a LuV Machine Hull',
    'Ludicrous',
    'Craft a LuV Machine Hull: a LuV Machine Casing (8 rhodium-plated palladium plates) with PTFE sheets and 2 '
    'niobium-titanium cables (niobium from tantalite or pyrochlore, mixed with titanium, blasted at 4500 K).')
adv('zpm/naquadah_coil', 'luv/hull', 'task', False, 'gtceu:naquadah_coil_block', 'a Naquadah Coil Block',
    'Alien Heat',
    'Naquadah ore is End-only. Blast naquadah dust at 5000 K (HSS-G coils, IV power) and cool it in the Vacuum '
    'Freezer with liquid helium, which the Vacuum Freezer makes from helium gas with EV power (helium from '
    'centrifuged end stone dust or liquid air). Spool 8 naquadah double wires, 8 osmium foils (osmium from the rarest '
    'metal mixture) and molten tungstensteel in a LuV Spooler. Naquadah coils reach 7200 K.')
adv('luv/superconducting_coil', 'zpm/naquadah_coil', 'task', False, 'gtceu:superconducting_coil',
    'a Superconducting Coil Block', 'Superconductor',
    'Assemble a Superconducting Coil from 32 indium tin barium titanium cuprate double wires, 32 niobium-titanium '
    'foils and molten trinium (LuV assembler). The cuprate is mixed with oxygen (LuV mixer), blasted at 6000 K, so '
    'Naquadah coils, and cooled with liquid helium. Trinium: dissolve naquadah dust in fluoroantimonic acid (LuV '
    'Large Chemical Reactor), centrifuge the impure enriched naquadah solution (EV) for trinium sulfide and blast '
    'that with zinc at 7200 K.')
adv('zpm/polybenzimidazole', 'luv/superconducting_coil', 'task', False, 'gtceu:polybenzimidazole_plate',
    'a Polybenzimidazole sheet', 'Polymer Peak',
    'React diaminobenzidine with diphenyl isophthalate (IV), then solidify the molten '
    'polybenzimidazole with a plate mold. Diaminobenzidine: dichlorobenzidine (from nitrochlorobenzene) with ammonia; '
    'diphenyl isophthalate: phenol, sulfuric acid and phthalic acid; both only in the Large Chemical Reactor.')
adv('luv/fusion_casing', 'zpm/polybenzimidazole', 'task', False, 'gtceu:fusion_casing',
    'a Fusion Machine Casing', 'Containment',
    'Assemble Fusion Machine Casings in a Cleanroom from a LuV Machine Casing, a Superconducting Coil, a neutron '
    'reflector (ruridit, beryllium and tungsten carbide plates), a LuV pump, tungstensteel plates and molten '
    'polybenzimidazole.')
adv('luv/fusion_reactor', 'luv/fusion_casing', 'goal', True, 'gtceu:luv_fusion_reactor',
    'a Fusion Reactor Computer MK I', 'Star Power',
    'Make a Fusion Reactor Computer MK I in the Assembly Line (4 ZPM circuits, 64 UHPIC chips: HPIC wafers with '
    'molten naquadah, LuV chemical reactor, Cleanroom). Build its ring of Fusion Machine Casings, Fusion Glass and 4 '
    'Superconducting Coils, with at least 2 fluid input hatches, output hatches and LuV or better Energy Hatches (10M EU of start-up storage each); '
    'no Maintenance Hatch. ' + EMI, tail='This branch ends here; the MK II comes at ZPM.')

# --- ZPM ---
adv('zpm/circuit', 'luv/hull', 'task', True, '#gtceu:circuits/zpm', 'a ZPM circuit', 'Zero Point',
    'Make a ZPM circuit in the Cleanroom. The Quantum Processor Mainframe (IV circuit assembler) takes 2 HSS-G frames, '
    '2 Quantum Processor Supercomputers, SMD inductors and capacitors and 24 RAM Chips. Qubit CPU Chips are Nano CPU '
    'wafers treated with indium gallium phosphide and radon (EV chemical reactor); radon comes from plutonium-239, '
    'uranium-238 and air (HV Large Chemical Reactor).', icon='gtceu:quantum_processor_mainframe')
adv('zpm/naquadah_alloy', 'zpm/circuit', 'task', True, 'gtceu:naquadah_alloy_ingot', 'a Naquadah Alloy ingot',
    'Out of This World',
    'Osmiridium is 1 osmium and 3 iridium (LuV mixer). Mix 2 naquadah, 1 osmiridium and 1 trinium dust, blast at '
    '7200 K with Naquadah coils and LuV power (two IV Energy Hatches, with HPIC chips, give it) and cool the hot '
    'ingot with liquid helium. It defines ZPM.')
adv('zpm/hull', 'zpm/naquadah_alloy', 'task', True, 'gtceu:zpm_machine_hull', 'a ZPM Machine Hull',
    'Point of No Return',
    'Craft a ZPM Machine Hull: a ZPM Machine Casing (8 naquadah alloy plates) with polybenzimidazole sheets and 2 '
    'vanadium-gallium cables.')
adv('zpm/fusion_coil', 'zpm/hull', 'task', False, 'gtceu:fusion_coil', 'a Fusion Coil Block', 'Magnetic Bottle',
    'Assemble a Fusion Coil in a Cleanroom from a Superconducting Coil, IV field generators, an IV pump, neutron '
    'reflectors, LuV circuits and europium plates. Europium is fused from neodymium and hydrogen in the MK I; it '
    'takes 150M EU to start, so 15 or more LuV Energy Hatches.')
adv('zpm/fusion_casing_mk2', 'zpm/fusion_coil', 'task', False, 'gtceu:fusion_casing_mk2',
    'a Fusion Machine Casing MK II', 'Thicker Walls',
    'Assemble Fusion Machine Casings MK II in a Cleanroom from a ZPM Machine Casing, a Fusion Coil, ZPM voltage coils, '
    'a LuV field generator, europium plates and polybenzimidazole.')
adv('zpm/trinium_coil', 'zpm/fusion_casing_mk2', 'task', False, 'gtceu:trinium_coil_block', 'a Trinium Coil Block',
    'Beyond the Stars',
    'Spool 8 trinium double wires, 8 enriched naquadah foils and molten naquadah in a ZPM Spooler. Trinium coils reach '
    '9001 K: naquadria and uranium rhodium dinaquadide blast at 9000 K, out of Naquadah coils\' reach, and the MK II '
    'needs both.')
adv('zpm/fusion_reactor', 'zpm/trinium_coil', 'goal', True, 'gtceu:zpm_fusion_reactor',
    'a Fusion Reactor Computer MK II', 'Brighter Star',
    'Make a Fusion Reactor Computer MK II in the Assembly Line (4 UV circuits, naquadria and europium plates, uranium '
    'rhodium dinaquadide wire, UHPIC chips; naquadria comes from the naquadah chain\'s impure naquadria solution) and '
    'build the same ring from Fusion Machine Casings MK II, Fusion Glass and 4 Fusion Coils, with ZPM or better '
    'Energy Hatches (20M EU of start-up storage each). ' + EMI)

# --- UV ---
adv('uv/circuit', 'zpm/hull', 'task', True, '#gtceu:circuits/uv', 'a UV circuit', 'Ultimate Voltage',
    'Make a UV circuit in the Assembly Line: a Crystal Processor Mainframe (LuV) or a Wetware Processor Supercomputer. '
    'Crystal CPUs grow from emerald or olivine in molten europium (autoclave, Cleanroom).',
    icon='gtceu:crystal_processor_mainframe',
    tail='Next: the UV Machine Hull also needs darmstadtium, from the Fusion Reactor MK II.')
adv('uv/darmstadtium', 'zpm/fusion_reactor', 'task', True, 'gtceu:darmstadtium_ingot', 'a Darmstadtium ingot',
    'Element 110',
    'Fuse arsenic and ruthenium: it takes 200M EU to start, so a Fusion Reactor MK II with at least 10 Energy '
    'Hatches (or an MK III). Solidify the molten darmstadtium with an ingot mold. It defines UV.')
adv('uv/hull', 'uv/darmstadtium', 'challenge', True, 'gtceu:uv_machine_hull', 'a UV Machine Hull', 'Ultimate',
    'Craft a UV Machine Hull: a UV Machine Casing (8 darmstadtium plates) with polybenzimidazole sheets and 2 '
    'yttrium barium cuprate cables, plus UV circuits on the way.')
adv('uv/fusion_casing_mk3', 'uv/hull', 'task', False, 'gtceu:fusion_casing_mk3', 'a Fusion Machine Casing MK III',
    'Hardened Shell',
    'Assemble Fusion Machine Casings MK III in a Cleanroom from a UV Machine Casing, a Fusion Coil, UV voltage coils, '
    'a ZPM field generator, americium plates and polybenzimidazole. Americium is fused from lutetium and chromium in '
    'the MK II (200M EU); lutetium from lanthanum and silicon.')
adv('uv/tritanium_coil', 'uv/fusion_casing_mk3', 'task', False, 'gtceu:tritanium_coil_block',
    'a Tritanium Coil Block', 'Hottest of All',
    'Fuse gallium and radon into duranium, then titanium and duranium into tritanium (MK II). Spool 8 tritanium '
    'double wires, 8 naquadria foils and molten trinium in a UV Spooler. Tritanium coils reach 10800 K; the MK III\'s '
    'enriched naquadah trinium europium duranide wire blasts at 9900 K, past Trinium coils.')
adv('uv/fusion_reactor', 'uv/tritanium_coil', 'challenge', True, 'gtceu:uv_fusion_reactor',
    'a Fusion Reactor Computer MK III', 'Supernova',
    'Make a Fusion Reactor Computer MK III in the Assembly Line (4 Wetware Processor Mainframes, UHV circuits from '
    'the Assembly Line; a quantum star; americium) and build the ring from Fusion Machine Casings MK III, Fusion Glass '
    'and 4 Fusion Coils, with UV Energy Hatches (40M EU of start-up storage each). ' + EMI,
    tail='This is the end of the tree; beyond it lie the UHV tiers.')


def items_of(e):
    i = e['items']
    return i if isinstance(i, list) else [i]


def check(table):
    ids = [e['id'] for e in table]
    assert len(ids) == len(set(ids)), 'duplicate ids'
    by = {e['id']: e for e in table}
    for e in table:
        assert e['parent'] is None or e['parent'] in by, e['id'] + ': unknown parent ' + str(e['parent'])
        assert e['frame'] in ('task', 'goal', 'challenge'), e['id']
    assert [e['id'] for e in table if e['parent'] is None] == ['root']
    if not os.path.exists(DUMP):
        sys.exit('missing ' + DUMP + ' (needed to check item IDs)')
    items, tags = set(), set()
    with lzma.open(DUMP, 'rt') as f:
        for line in f:
            if line.startswith('EMCDUMP '):
                items.add(line.split(' ')[1])
            elif line.startswith('TAGDUMP '):
                tags.add(line.split(' ')[1])
    bad = []
    for e in table:
        for i in items_of(e) + ([e['icon']] if e['icon'] else []):
            if i.startswith('#'):
                if i[1:] not in tags:
                    bad.append(e['id'] + ': unknown tag ' + i)
            elif i not in items:
                bad.append(e['id'] + ': unknown item ' + i)
        icon = e['icon'] or items_of(e)[0]
        assert not icon.startswith('#'), e['id'] + ': a tag criterion needs an explicit icon'
    if bad:
        sys.exit('\n'.join(bad))


def description(e, children):
    text = e['text']
    if children:
        names = [c['name'] for c in children]
        joined = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]
        nxt = 'Next: ' + joined + '.'
        if e['tail']:
            nxt = e['tail']
        return text + ' ' + nxt
    assert e['tail'], e['id'] + ' is a leaf and needs a tail'
    return text + ' ' + e['tail']


def main():
    check(T)
    kids = {e['id']: [c for c in T if c['parent'] == e['id']] for e in T}
    long = ['%s: description is %d characters, over %d' % (e['id'], len(d), MAX_DESCRIPTION)
            for e in T for d in [description(e, kids[e['id']])] if len(d) > MAX_DESCRIPTION]
    if long:
        sys.exit('\n'.join(long))
    lang_gt = {}
    wanted = set()
    for e in T:
        key = KEY + e['id'].replace('/', '.')
        icon = e['icon'] or items_of(e)[0]
        display = {
            'icon': {'id': icon, 'count': 1},
            'title': {'translate': key + '.title'},
            'description': {'translate': key + '.description'},
            'frame': e['frame'],
            'show_toast': True,
            'announce_to_chat': e['announce'],
            'hidden': False,
        }
        if e['id'] == 'root':
            display['background'] = 'gtceu:textures/block/casings/solid/machine_casing_solid_steel.png'
        data = {}
        if e['parent']:
            data['parent'] = 'mcincremental:gt/' + e['parent']
        data['display'] = display
        data['criteria'] = {'has_item': {'trigger': 'minecraft:inventory_changed',
                                         'conditions': {'items': [{'items': e['items']}]}}}
        path = os.path.join(ADV_DIR, e['id'] + '.json')
        wanted.add(os.path.normpath(path))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        out = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
        if not os.path.exists(path) or open(path, encoding='utf-8').read() != out:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(out)
        lang_gt[key + '.title'] = e['title']
        lang_gt[key + '.description'] = description(e, kids[e['id']])
    for d, _, files in os.walk(ADV_DIR, topdown=False):
        for name in files:
            p = os.path.normpath(os.path.join(d, name))
            if name.endswith('.json') and p not in wanted:
                os.remove(p)
        if d != ADV_DIR and not os.listdir(d):
            os.rmdir(d)

    lang = json.load(open(LANG, encoding='utf-8'))
    new, placed = {}, False
    for k, v in lang.items():
        if k.startswith(KEY):
            if not placed:
                new.update(lang_gt)
                placed = True
        else:
            new[k] = v
    if not placed:
        new.update(lang_gt)
    out = json.dumps(new, indent=2, ensure_ascii=False) + '\n'
    if open(LANG, encoding='utf-8').read() != out:
        with open(LANG, 'w', encoding='utf-8') as f:
            f.write(out)

    # Every advancement's keys exist, and no gt key is orphaned.
    used = set()
    for p in wanted:
        d = json.load(open(p, encoding='utf-8'))['display']
        used.update([d['title']['translate'], d['description']['translate']])
    have = {k for k in new if k.startswith(KEY)}
    assert used <= have, 'missing lang keys: ' + str(sorted(used - have))
    assert have <= used, 'orphaned lang keys: ' + str(sorted(have - used))
    print('%d advancements, %d lang keys' % (len(T), len(have)))


if __name__ == '__main__':
    main()
