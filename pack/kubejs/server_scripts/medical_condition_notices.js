// Tells players when they catch or lose a GregTech medical condition.
//
// GregTech's hazards (config/gtceu.yaml: hazardsEnabled, universalHazards) give a player a medical condition
// (Cancer, Asbestosis, Chemical Burns...) for handling a hazardous material without protective gear. Its symptoms are
// attribute changes (slowness, lowered lung capacity, fatigue...), not potion effects, so nothing shows in the effects
// list, milk doesn't clear them, and GregTech itself never says what is wrong: only /medical_condition query does,
// and it needs cheats. So once a second this checks each player's conditions and, for each one caught, says so in chat
// and on the action bar, with the pill that cures it; it also says when one is gone. The known conditions live only
// in memory: after a login or a /reload the player is told again about the conditions they have, as a reminder.

// GregTech's antidotes (GTItems: AntidoteBehavior) and the conditions each cures. The rest have no pill.
const MEDICAL_CONDITION_CURES = {
  'gtceu:carcinogen': 'gtceu:rad_away_pill',
  'gtceu:chemical_burns': 'gtceu:paracetamol_pill',
  'gtceu:weak_poison': 'gtceu:paracetamol_pill',
  'gtceu:nausea': 'gtceu:paracetamol_pill',
  'gtceu:irritant': 'gtceu:paracetamol_pill',
  'gtceu:methanol_poisoning': 'gtceu:paracetamol_pill',
  'gtceu:carbon_monoxide_poisoning': 'gtceu:paracetamol_pill'
}
const MEDICAL_CONDITION_CHECK_TICKS = 20

const medicalGTCapabilities = Java.loadClass('com.gregtechceu.gtceu.api.capability.GTCapabilityHelper')
const medicalComponent = Java.loadClass('net.minecraft.network.chat.Component')
const medicalFormatting = Java.loadClass('net.minecraft.ChatFormatting')
const medicalItems = Java.loadClass('net.minecraft.core.registries.BuiltInRegistries').ITEM
const medicalRL = Java.loadClass('net.minecraft.resources.ResourceLocation')

// The conditions (by id) each online player was last seen with, by player UUID.
const medicalKnownConditions = {}

// The player's current conditions, by id.
function medicalConditionsOf(medPlayer) {
  const medTracker = medicalGTCapabilities.getMedicalConditionTracker(medPlayer)
  const medConditions = {}
  if (medTracker == null) return medConditions
  medTracker.getMedicalConditions().keySet().forEach(medCondition => { medConditions[String(medCondition.id)] = medCondition })
  return medConditions
}

// What changed since `medKnown` (conditions by id): the conditions caught and gone, and those now held (by id).
function medicalConditionChanges(medPlayer, medKnown) {
  const medNow = medicalConditionsOf(medPlayer)
  const medCaught = Object.keys(medNow).filter(id => !(id in medKnown)).map(id => medNow[id])
  const medGone = Object.keys(medKnown).filter(id => !(id in medNow)).map(id => medKnown[id])
  return { caught: medCaught, gone: medGone, now: medNow }
}

// The chat line for a condition just caught: its name, and its cure if there is one.
function medicalCaughtMessage(medCondition) {
  const medCure = MEDICAL_CONDITION_CURES[String(medCondition.id)]
  const medMessage = medicalComponent.literal('You have ').append(medCondition.getAffectedName())
    .append(medicalComponent.literal(' from a hazardous material. '))
  if (medCure) {
    medMessage.append(medicalComponent.literal('A ')).append(medicalItems.get(medicalRL.parse(medCure)).getDescription())
      .append(medicalComponent.literal(' cures it.'))
  } else {
    medMessage.append(medicalComponent.literal('No pill cures it.'))
  }
  // What it does while the player isn't exposed (permanent conditions, which GT doesn't expose, never heal).
  const medIdle = String(medCondition.idleProgressionType)
  if (medIdle == 'HEAL') medMessage.append(medicalComponent.literal(' It wears off once you stop handling what caused it.'))
  else if (medIdle == 'UNTREATED_PROGRESSION') medMessage.append(medicalComponent.literal(' It gets worse until treated.'))
  else medMessage.append(medicalComponent.literal(" It doesn't wear off."))
  return medMessage.append(medicalComponent.literal(' Protective gear (face mask, rubber gloves, hazmat suit) prevents it.'))
    ['withStyle(net.minecraft.ChatFormatting)'](medicalFormatting.RED)
}

function medicalGoneMessage(medCondition) {
  return medicalComponent.literal('You no longer have ').append(medCondition.getAffectedName())
    .append(medicalComponent.literal('.'))['withStyle(net.minecraft.ChatFormatting)'](medicalFormatting.GREEN)
}

// Once every MEDICAL_CONDITION_CHECK_TICKS of the player's ticks, tells them which conditions they caught or lost.
function medicalNotify(medPlayer) {
  if (medPlayer.tickCount % MEDICAL_CONDITION_CHECK_TICKS != 0) return
  const medUuid = String(medPlayer.getStringUuid())
  const medChanges = medicalConditionChanges(medPlayer, medicalKnownConditions[medUuid] || {})
  medicalKnownConditions[medUuid] = medChanges.now
  medChanges.caught.forEach(medCondition => {
    medPlayer.sendSystemMessage(medicalCaughtMessage(medCondition))
    medPlayer.displayClientMessage(medicalComponent.literal('You have ').append(medCondition.getAffectedName())
      ['withStyle(net.minecraft.ChatFormatting)'](medicalFormatting.RED), true)
  })
  medChanges.gone.forEach(medCondition => medPlayer.sendSystemMessage(medicalGoneMessage(medCondition)))
}

PlayerEvents.tick(event => medicalNotify(event.player))

PlayerEvents.loggedOut(event => {
  delete medicalKnownConditions[String(event.player.getStringUuid())]
})
