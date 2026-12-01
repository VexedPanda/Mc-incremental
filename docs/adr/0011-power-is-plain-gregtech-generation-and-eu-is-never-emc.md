# Power is plain GregTech generation, and EU is never EMC

GT machines need EU, and ADR-0005 forbids making meaningful value from nothing, so we had to decide where power comes from and whether it is worth EMC (#25). We decided that power stays plain GregTech: generators burn fuel mined in the Run area or bought with EMC through transmutation, as in any GT pack. GT's free generators stay (solar boilers, solar panel covers, plasma generators fed by fusion). EU is only ever a cost inside recipe prices (ADR-0010) and never turns back into EMC.

## Why this holds together

- **Free generators can't mint EMC.** ADR-0010 prices EU at each tier from the cheapest generator available, so a recipe's EU costs what the cheapest power costs. Free power only saves the player fuel; no recipe run on it is worth more than it cost. We revisit this only if playtesting shows solar replacing fuel entirely.
- **EU never becomes EMC.** ProjectE gives EU no value, and nothing converts EU into anything ProjectE values except by running recipes, whose prices already pay for it. If EU could be refunded, every free generator would become an EMC source.
- **The Prestige sweep drops stored EU.** Charged batteries, battery buffers, energy hatches, capacitors and machines are refunded at the item's own EMC, the same as uncharged; the EU in them is lost.

## Considered options

- **A custom EMC→EU generator, burning the world's EMC balance at a fixed rate.** Rejected: transmuting fuel already turns EMC into power at GT's own rates, and a fixed rate would be a second EU price to keep in line with ADR-0010.
- **Free power: generators run on nothing.** Rejected: fuel logistics are part of GT's Progression, and a Run area's fuel is one of the resources that make a Run scarce.
- **Removing or nerfing solar and other free generators.** Rejected for now: priced through the cheapest generator, they can't create EMC, and they are part of GT's own Progression.
