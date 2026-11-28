## Appendix A: full catalogue (generated from tracker/catalog.json)

Columns: id, message format as printed (wrapper prefix included), 3.6.6 source, det (det/ctx/amb), version presence of the exact format, effect/notes (abridged). Regexes and full notes are in catalog.json.

### inventory (193 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| container_carefully_open | `You carefully open %s...` | pickup.c:1745 | det | not 3.6.0 | container_context:   [older: 3.6.0: You carefully open the bag...] |
| container_empty | `%s is empty.` | pickup.c:2670 | det | n/a | container_context:  emptymsg built at pickup.c:2575 ('<The/Your/Shk's container> is empty.'). |
| container_locked | `%s locked.` | pickup.c:1731, pickup.c:2535 | det | not 3.4.3 | container_context:  Also matches doors ('This door is locked.'): use only after #loot/apply context. [older: 3.4.3: %s to be locked.] |
| container_open | `You open %s...` | pickup.c:2541 | det | all | container_context:   |
| boh_cursed_vanish | `%s %s vanished!` | pickup.c:2374 | det | all | container_loss:  Cursed bag of holding ate contents when opened (mbag_item_gone). |
| boh_cursed_vanish_see | `You %s %s disappear!` | pickup.c:2376 | det | all | container_loss:   |
| tip_out | `%s out%c` | pickup.c:3220 | amb | not 3.4.3 | container_tip:  #tip: contents spill to floor; container emptied. |
| eat_begin | `You %s %s.` | eat.c:2687 | ctx | all | context:  Partly eaten item; 'eat' = one-turn (consumed now). |
| eat_resume | `You resume %syour meal.` | eat.c:2612 | det | not 3.4.3,3.6.0,3.6.1,3.6.2 | context:   [older: 3.4.3: You resume your meal.; 3.6.0: You resume your meal.] |
| engr_too_worn | `The wand is too worn out to engrave.` | engrave.c:814 | ctx | not 3.4.3 | context:  Wand has 0 charges (x:0). |
| lift_prompt | `%s %s.  Continue?` | pickup.c:1457 | det | n/a | context:  Pickup would raise encumbrance; 'y' -> prinv with the same prefix follows. |
| marker_too_dry | `Your marker is too dry to write that!` | write.c:237 | det | all | context:   |
| read_confused | `Being confused, you %s the magic words...` | read.c:393 | det | not 3.4.3 | context:  Confused-read variant of the scroll effect follows. [older: 3.4.3: Being confused, you mis%s the magic words...] |
| tin_open | `It smells like %s.` | eat.c:1347 | det | not 3.4.3 | context:   [older: 3.4.3: It smells like %s%s.] |
| water_gets_in | `Water gets into your %s!` | trap.c:3550 | det | not 3.4.3 | context:  Container contents water-damaged (not individually reported). |
| water_slides_off | `Some water slides right off your %s.` | trap.c:3556 | det | not 3.4.3,3.6.0 | context:  Oilskin sack: contents safe (identifies oilskin). |
| secure_tether | `You secure the tether.` | wield.c:190 | det | not 3.4.3,3.6.0,3.6.1 | equip:  Aklys wielded (followed by prinv). |
| succubus_puts_ring | `%s puts %s on your %s %s.` | mhitu.c:2522, mhitu.c:2526 | det | all | equip:  Foocubus puts one of YOUR rings on you; prinv of the ring follows. |
| wear_finish | `You finish your dressing maneuver.` | do_wear.c:2035 | ctx | all | equip: op=equip slot=armor Multi-turn armour done; item = letter from the W prompt (not named). AC delta = a_ac + spe - min(erosion, a_ac). |
| wear_now | `You are now wearing %s%s.` | do_wear.c:79 | ctx | all | equip: op=equip slot=armor_or_eyes Zero-delay armour/blindfold/towel; uses xname (no BUC/+n). Item = letter from the W/P prompt. AC change on the status line gives the armour's +n (obj->known set... |
| wield_corpse_bare | `You now wield %s in your bare %s.` | do_wear.c:541 | det | not 3.4.3 | equip:   [older: 3.4.3: You wield the %s in your bare %s.] |
| wield_corpse_bare2 | `You wield %s in your bare %s.` | wield.c:128 | det | not 3.4.3 | equip:   [older: 3.4.3: You wield the %s corpse in your bare %s.] |
| wield_tool | `You now wield %s.` | wield.c:582 | det | all | equip: op=equip slot=weapon Applying a pick-axe/polearm/whip etc. wields it. |
| artifact_gift | `An object appears at your feet!` | pray.c:757 | det | n/a | floor_gift:  Sacrifice gift (artifact weapon) / crowning spellbook on the floor; 'Use my gift wisely!' follows. Artifact becomes discovered. |
| gold_pickup_343 | `%s %ld gold piece%s.` | src_versions/3.4.3:pickup.c:1291 | det | not 3.6.0,3.6.1,3.6.2,3.6.3,3.6.4,3.6.5,3.6.6 | gold_gain:  3.4.3 only (no GOLDOBJ): burdened gold pickup prints no '$ - '. 3.6.x uses the inv_line prefix form ('You have a little trouble lifting $ - 50 gold pieces.'). |
| purse_heavier | `Your purse feels heavier.` | uhitm.c:1788 | det | all | gold_gain:  Polymorphed hero stole gold (AD_SGLD). |
| fountain_gold_lost | `You lost some of your money in the fountain!` | fountain.c:477 | det | all | gold_loss:  Gold reduced (status line $). |
| gold_throw_catch | `%s catches the gold.` | dokick.c:314 | det | all | gold_loss:   |
| gold_throw_floor | `The gold hits the %s.` | dothrow.c:2179 | det | all | gold_loss:  Threw gold (t $): gone from inventory (status line $). |
| purse_lighter | `Your purse feels lighter.` | steal.c:134 | det | all | gold_loss: op=gold_from_status Leprechaun stole gold; amount from status-line $ delta. |
| succubus_pays | `%s takes %ld %s for services rendered!` | mhitu.c:2714 | det | all | gold_loss: op=gold  |
| take_gold_sit | `You notice you have no money!` | sit.c:28 | det | all | gold_loss: op=gold value=0 take_gold() (throne, cursed scroll of gold detection while confused...): all gold gone. |
| gold_snatch | `%s quickly snatches some gold from %s %s %s!` | steal.c:116 | det | not 3.4.3 | gold_nochange:  Leprechaun took gold from the FLOOR under you; hero's purse unchanged. [older: 3.4.3: %s quickly snatches some gold from between your %s] |
| take_gold_none | `You feel a strange sensation.` | sit.c:26 | det | all | gold_nochange:  take_gold() with no gold carried. |
| wallet | `Your wallet contains %ld %s.` | invent.c:3720 | det | all | gold_sync: op=gold value=$n  |
| wallet_empty | `Your wallet is empty.` | invent.c:3718 | det | all | gold_sync: op=gold value=0  |
| whip_snatch | `You snatch %s!` | apply.c:2848 | det | not 3.4.3 | inv_add:  Bullwhip disarm: monster's weapon taken; prinv/hold follows only on failure path. [older: 3.4.3: You snatch %s %s!] |
| punish | `You are being punished for your misbehavior!` | read.c:2353 | det | all | inv_add_ball:  Ball and chain attached (not in inventory until picked up; '(chained to you)' suffix on the ball when carried). |
| amulet_disintegrates | `The amulet disintegrates!` | do_wear.c:766 | det | all | inv_destroy: op=destroy_worn slot=amulet  |
| amulet_vanishes | `Your amulet vanishes!` | pray.c:352, timeout.c:698 | det | all | inv_destroy: op=destroy_worn slot=amulet otyp=amulet of strangulation Worn amulet of strangulation removed by prayer / its timeout path: amulet gone. |
| boh_explode | `As you put %s inside, you are blasted by a magical explosion!` | pickup.c:2231 | det | all | inv_destroy: op=destroy_container_and_item Bag of holding + contents destroyed (pickup.c:2231); learns bag of holding, wand of cancellation / bag of tricks / other BoH inside. |
| break_armor_body | `You break out of your armor!` | polyself.c:898 | det | all | inv_destroy: op=destroy_worn slot=body Polymorph into large form destroys body armour (and cloak). |
| break_armor_cloak_tear | `Your %s tears apart!` | polyself.c:909 | det | all | inv_destroy: op=destroy_worn slot=cloak  |
| break_armor_shirt | `Your shirt rips to shreds!` | polyself.c:915 | det | all | inv_destroy: op=destroy_worn slot=shirt  |
| break_wand | `Raising %s high above your %s, you %s it in two!` | apply.c:3320 | det | not 3.4.3,3.6.0 | inv_destroy: op=remove_by_yname  [older: 3.4.3: Raising %s high above your %s, you break it in two; 3.6.0: Raising %s high above your %s, you break it in two] |
| break_wand_nothing | `But nothing else happens...` | apply.c:3296 | det | all | inv_destroy:   |
| candle_consumed | `%s %s consumed!` | timeout.c:1346 | det | not 3.4.3 | inv_destroy: op=remove_by_yname Lit candle(s) burnt out: stack gone. [older: 3.4.3: %s %s %s consumed!] |
| destroy_body | `Your armor turns to dust and falls to the %s!` | do_wear.c:2720 | det | all | inv_destroy: op=destroy_worn slot=body  |
| destroy_boots | `Your boots disintegrate!` | do_wear.c:2745 | det | all | inv_destroy: op=destroy_worn slot=boots  |
| destroy_cloak | `Your %s crumbles and turns to dust!` | do_wear.c:2714 | det | all | inv_destroy: op=destroy_worn slot=cloak  |
| destroy_gloves | `Your gloves vanish!` | do_wear.c:2738 | det | all | inv_destroy: op=destroy_worn slot=gloves  |
| destroy_helm | `Your %s turns to dust and is blown away!` | do_wear.c:2732 | det | not 3.4.3 | inv_destroy: op=destroy_worn slot=helm  [older: 3.4.3: Your helmet turns to dust and is blown away!] |
| destroy_item | `%s %s %s!` | zap.c:4921 | amb | all | inv_destroy: op=destroy_count_by_xname destroy_one_item(): Your = 1 of 1, One of your = 1 of N, Both = 2 of 2, All = N of N, Some = n of N with 1<n<N (count unknown). xname has no BUC/count, so two s... |
| destroy_shield | `Your shield crumbles away!` | do_wear.c:2751 | det | all | inv_destroy: op=destroy_worn slot=shield  |
| destroy_shirt | `Your shirt crumbles into tiny threads and falls apart!` | do_wear.c:2726 | det | all | inv_destroy: op=destroy_worn slot=shirt  |
| dip_explode | `%sThey explode!` | potion.c:2033 | ctx | not 3.4.3,3.6.0,3.6.1,3.6.2 | inv_destroy:  Alchemy explosion: both potions lost. [older: 3.4.3: BOOM!  They explode!; 3.6.0: BOOM!  They explode!] |
| enchant_armor_evap | `%s violently %s%s%s for a while, then %s.` | read.c:1091 | det | all | inv_destroy: op=destroy_worn_armor Over-enchanted armour (+4..+6 elven) evaporates. |
| enchant_weapon_evap | `%s %s for a while and then %s.` | wield.c:809 | det | all | inv_destroy: op=destroy_wielded  |
| erode_item_destroyed | `%s %s %s away!` | trap.c:256 | det | not 3.4.3 | inv_destroy: op=remove_by_cxname  |
| force_weapon_broke | `%sour %s broke!` | lock.c:242 | det | all | inv_destroy: op=use_one #force with a blade: one wielded weapon destroyed. |
| lifesave_dust | `The medallion crumbles to dust!` | end.c:1175 | det | all | inv_destroy:   |
| lifesave_glow | `Your medallion %s!` | end.c:1171 | det | all | inv_destroy: op=destroy_worn slot=amulet otyp=amulet of life saving Life saving triggered: worn amulet of life saving used up ('The medallion crumbles to dust!'), type learned. |
| oil_burnt_away | `%spotion of oil has burnt away.` | timeout.c:1189 | det | not 3.4.3 | inv_destroy: op=use_one  [older: 3.4.3: %s potion of oil has burnt away.] |
| potion_shatter | `The %s crashes on your %s and breaks into shards.` | potion.c:1327 | det | all | inv_destroy:  Potion thrown at hero by a monster; not inventory. |
| recharge_explode | `%s momentarily, then %s!` | read.c:543 | ctx | not 3.4.3 | inv_destroy:  Ring over-charged: explodes (useup). [older: 3.4.3: Your %s %s momentarily, then %s!] |
| spell_book_dust | `The spellbook crumbles to dust!` | spell.c:564 | ctx | all | inv_destroy: op=use_one Failed study of a too-hard book: book used up. |
| spell_book_explode | `As you read the book, it %s in your %s!` | spell.c:166 | ctx | all | inv_destroy: op=use_one  |
| spell_book_explode_mr | `The book %s, but you are unharmed!` | spell.c:164 | ctx | all | inv_destroy: op=use_one  |
| spell_tear | `You accidentally tear the spellbook to pieces.` | spell.c:191 | ctx | all | inv_destroy: op=use_one  |
| wand_dust | `%s to dust.` | zap.c:2263 | ctx | all | inv_destroy: op=use_one Zapped wand (spe<0) used up. Also 'turns to dust' from cancelled wand engraving. |
| wand_explodes | `%s %s explodes!` | read.c:1889 | ctx | not 3.4.3 | inv_destroy:  Cursed wand backfire (wand_explode): wand gone. |
| hold_artifact_fall | `Suddenly %s out.` | artifact.c:1600 | det | all | inv_floor:   |
| hold_catch_drop | `You catch, but drop, %s.` | mthrowu.c:581 | det | all | inv_floor:   |
| hold_drop_generic | `You drop %s!` | apply.c:2575 | det | all | inv_floor:  hold_another_object() failed (fumbling/52 slots/encumbrance): object ends on floor, net inventory change none. |
| hold_drop_oops | `Oops!  %s out of your grasp!` | write.c:348 | det | all | inv_floor: op=none Object created into inventory slipped to floor (write.c:348). |
| hold_drop_oops_reach | `Oops!  %s out of your reach!` | mkobj.c:2239 | det | all | inv_floor:   |
| hold_juggle_drop | `You juggle and drop %s!` | potion.c:2279 | det | all | inv_floor:   |
| hold_snatch_drop | `You snatched but dropped %s.` | uhitm.c:1595 | det | all | inv_floor:   |
| hold_tin_drop | `You make, but cannot pick up, %s.` | apply.c:1901 | det | all | inv_floor:   |
| sink_ring_back | `You thought %s got lost in the sink, but there it is!` | do.c:408 | det | not 3.4.3 | inv_floor:   [older: 3.4.3: You thought your %s got lost in the sink, but ther] |
| pickup_scare_dust | `The scroll%s %s to dust as you %s %s up.` | pickup.c:1522 | det | all | inv_floor_destroyed: op=learn_identity otyp=scroll of scare monster Scroll of scare monster picked up a 3rd time (or cursed); it is used up on the floor and identity is learned if not named (docall prompt follows). Nothing enter... |
| candelabrum_out | `%scandelabrum's flame%s.` | timeout.c:1331 | det | not 3.4.3 | inv_modify:  Candelabrum candles used up (attached candles -> 0). [older: 3.4.3: %s candelabrum's flame%s.] |
| charge_loss | `You have a feeling of loss.` | read.c:712 | ctx | all | inv_modify:  Recharging a non-chargeable (or failed): 'loss'. |
| dip_coating | `%s forms a coating on %s.` | potion.c:2122 | det | all | inv_modify:  Dip arrows into poison: poisoned. |
| dip_coating_off | `A coating wears off %s.` | potion.c:2128 | det | all | inv_modify:   |
| dip_dilute | `Your %s %s.` | trap.c:3577, trap.c:3593, trap.c:3655 | det | all | inv_modify: op=water_damage water_damage(): potion diluted (2nd time -> water, 'dilutes further'), scroll/book fades to blank paper (unknown blank type). |
| dip_dilute_further | `Your %s %s further.` | trap.c:3644 | det | not 3.4.3 | inv_modify: op=otyp value=water  |
| dip_fill_oil | `You fill %s with oil.` | potion.c:2202 | det | all | inv_modify:   |
| dip_oily | `%s %s less %s.` | potion.c:2164 | det | all | inv_modify: op=erosion Oil dip repairs erosion by one level. |
| disenchant | `%s less effective.` | mhitu.c:1682, uhitm.c:3030 | det | all | inv_modify: op=enchant Disenchanter (AD_ENCH): worn/wielded item spe -1. |
| excalibur_bad | `A freezing mist rises from the %s and envelopes the sword.` | fountain.c:377 | det | not 3.4.3,3.6.0 | inv_modify:  Non-lawful: sword cursed, spe-1? (fountain.c:377). [older: 3.4.3: A freezing mist rises from the water and envelopes; 3.6.0: A freezing mist rises from the water and envelopes] |
| grease_dissolves | `The grease dissolves.` | trap.c:306 | det | all | inv_modify:  Item loses 'greased'. |
| greased_protect | `Your %s %s protected by the layer of grease!` | trap.c:grease_protect | det | all | inv_modify:   |
| lamp_out_power | `Your lamp has run out of power.` | apply.c:1374 | det | all | inv_modify:  Lamp unlit (oil lamp/magic? no: oil lamp out of oil; brass lantern: next). |
| lantern_out | `%slantern has run out of power.` | timeout.c:1253 | det | not 3.4.3 | inv_modify:   [older: 3.4.3: %s lantern has run out of power.] |
| light_gone_out | `%s has gone out.` | timeout.c:1255 | det | not 3.4.3 | inv_modify:  Oil lamp out of fuel (stays, unlit). [older: 3.4.3: %s %s has gone out.] |
| marker_dried | `Your marker seems permanently dried out.` | read.c:599 | det | all | inv_modify:   |
| marker_dries | `Your marker dries out!` | write.c:250 | det | all | inv_modify:  Magic marker charges hit 0 while writing (x:0). |
| punish_heavier | `Your iron ball gets heavier.` | read.c:2355 | det | all | inv_modify:   |
| recharge_glow | `%s%s%s for a moment.` | read.c:439 | ctx | not 3.4.3 | inv_modify:  p_glow2: charging (blue = blessed amount, white = uncursed amount for rings +1). [older: 3.4.3: Your %s %s%s%s for a moment.] |
| recharge_spins | `%s spins %sclockwise for a moment.` | read.c:553 | ctx | all | inv_modify:  Ring charging +/-. |
| recharge_vibrate | `%s briefly.` | read.c:419 | ctx | not 3.4.3 | inv_modify:  stripspe(): cursed charging drained charges to 0. [older: 3.4.3: %s shines briefly.] |
| wand_glows_fades | `%s glows and fades.` | zap.c:2240 | ctx | all | inv_modify:  Zapping a cancelled wand (spe -1) at nothing: wand -> (x:-1). |
| already_empty | `You are already empty %s.` | wield.c:150 | det | all | inv_nochange:   |
| already_wielding | `You are already wielding that!` | wield.c:276 | det | all | inv_nochange:   |
| artifact_blast | `You are blasted by %s power!` | artifact.c:693 | det | all | inv_nochange:  touch_artifact(): cross-aligned artifact; if it also 'evades your grasp' it stays on the floor. |
| artifact_evades | `%s %s your grasp!` | artifact.c:708 | det | all | inv_nochange:   |
| book_of_dead_glow | `%s glows a strange %s, but remains intact.` | trap.c:5331, zap.c:4843, zap.c:5082 | det | all | inv_nochange:   |
| cannot_drop_worn | `You cannot %s %s you are wearing.` | do.c:569, pickup.c:2145 | det | all | inv_nochange:   |
| carry_count_partial | `You can only %s %s of the %s %s.` | pickup.c:1365 | det | all | inv_nochange:  Followed by prinv() of the part actually lifted. |
| eat_spit | `You spit %s out onto the %s.` | eat.c:2513 | det | all | inv_nochange:   |
| knapsack_full | `Your knapsack cannot accommodate any more items%s.` | pickup.c:1431 | det | not 3.4.3,3.6.0,3.6.1,3.6.2,3.6.3 | inv_nochange:   [older: 3.4.3: Your knapsack cannot accommodate any more items.; 3.6.0: Your knapsack cannot accommodate any more items.] |
| lift_too_much | `You are carrying too much stuff to pick up %s %s.` | pickup.c:1414 | det | not 3.4.3 | inv_nochange:   |
| quiver_remains | `%s%s %s %s.` | wield.c:480 | det | not 3.4.3,3.6.0 | inv_nochange:   [older: 3.4.3: %s's %s.] |
| steal_gives_up | `%s tries to %s %s%s but gives up.` | steal.c:358 | det | not 3.4.3 | inv_nochange:   [older: 3.4.3: %s tries to %s your %s but gives up.] |
| steal_nothing | `%s tries to rob you, but there is nothing to steal!` | steal.c:277 | det | all | inv_nochange:   |
| absorb_item | `%s pulls %s away from you and absorbs %s!` | steal.c:635 | det | not 3.4.3 | inv_remove:   |
| corpse_revive_pack | `You feel squirming in your backpack!` | do.c:1816 | amb | all | inv_remove: op=remove_one_of_class Carried corpse revived (troll/Rider): one corpse gone. |
| corpse_writhes | `The %s writhes out of your grasp!` | do.c:1814 | det | all | inv_remove: op=remove_one_of_class  |
| drop | `You drop %s.` | do.c:648, do.c:659, pickup.c:2007 | det | all | inv_remove: op=remove_by_name item = doname of the dropped part (count included); remove that many from the stack whose name matches. Gold: '$' count, status line $ confirms. |
| drop_engulfed | `You drop %s into %s %s.` | do.c:630 | det | all | inv_remove: op=remove_by_name  |
| drop_sink_ring | `You drop %s down the drain.` | do.c:404 | det | all | inv_remove: op=remove_by_name Ring lost (unless regurgitated); the following sink message identifies ring type (dosinkring do.c:398-548). |
| drop_weapon_poly | `You find you must %s %s %s!` | polyself.c:1031 | det | not 3.4.3 | inv_remove: op=unequip_or_drop slot=weapon New form cannot wield: 'drop' (item to floor) or 'release' (stays in inventory). |
| egg_hatch_pack | `You feel %s %s from your pack!` | apply.c:2153, timeout.c:897 | amb | all | inv_remove: op=remove_one_of_class Egg hatched / cursed figurine animated inside inventory: that egg/figurine is gone (which stack is not named). |
| egg_hatch_pack_see | `You see %s %s out of your pack!` | timeout.c:900 | amb | all | inv_remove: op=remove_one_of_class  |
| glib_rings | `Your %s off your %s.` | do_wear.c:2167 | det | all | inv_remove: op=drop_worn slot=rings_noncursed Slippery fingers: non-cursed worn rings drop to floor. |
| glib_swapweapon | `Your %s %s%s from your %s%s.` | do_wear.c:2196 | det | not 3.4.3 | inv_remove: op=drop_worn slot=swapweapon  [older: 3.4.3: Your %s %sslips from your %s.] |
| glib_weapon | `%s %s%s %s%s from your %s%s.` | do_wear.c:2229 | det | not 3.4.3 | inv_remove: op=drop_worn slot=weapon Slippery fingers: wielded (non-welded) weapon dropped. [older: 3.4.3: Your %s%s %sslips from your %s.] |
| item_pulled_from | `%s %s pulled from your %s!` | steal.c:642 | det | not 3.4.3 | inv_remove:   |
| multishot | `You %s %d %s.` | dothrow.c:208 | amb | all | inv_remove: op=remove_count_selected Volley of n (n>1) from the selected stack (t prompt) or quiver (f). The volley can stop early, so n is an upper bound. Single throws are SILENT about inventory. |
| steals_armor | `%s steals %s!` | steal.c:163, steal.c:605 | det | all | inv_remove: op=remove_by_name stealarm (after seduced removal) / stealamulet (Wizard/quest nemesis: Amulet, quest artifact, invocation items). |
| stole | `%s%s stole %s.` | steal.c:467 | det | not 3.4.3,3.6.0,3.6.1,3.6.2 | inv_remove: op=remove_by_name Nymph/monkey theft (whole stack; doname). Seduction steals worn armour. [older: 3.4.3: %s stole %s.; 3.6.0: %s stole %s.] |
| succubus_takes | `%s decides she'd like %s, and takes it.` | mhitu.c:2486 | det | not 3.4.3 | inv_remove:   [older: 3.4.3: %s decides she'd like your %s, and takes it.] |
| throw_bare | `You throw %s with your bare %s.` | dothrow.c:89 | ctx | not 3.4.3 | inv_remove:   [older: 3.4.3: You throw the %s corpse with your bare %s.] |
| throw_return_hand | `%s the %s and returns to your hand!` | dothrow.c:1169 | det | all | inv_return:  Mjollnir/aklys returns; inventory unchanged net. |
| inv_line | `%s%s%s` | invent.c:2447 | ctx | all | inv_slot: op=slot_upsert Single-item inventory line printed by prinv(). The quantity shown is the count just added when the caller passes quan (pickup_object pickup.c:1548, out_containe... |
| you_ready_quiver | `You ready: %s` | dothrow.c:399 | det | not 3.4.3 | inv_slot:  Covered by inv_line (prefix 'You ready:'); 'f' with empty quiver picked a stack. |
| put_in | `You put %s into %s.` | pickup.c:2264 | det | all | inv_to_container: op=move_to_container  |
| dip_poly_result | `Nothing seems to happen.` | potion.c:1990 | amb | all | inv_transform:  Generic; after a polymorph dip the new item is printed by prinv (potion.c:1987). |
| dragon_merge | `You merge with your scaly armor.` | polyself.c:500 | det | all | inv_transform:  Polymorph into dragon while wearing DSM: armour becomes uskin. |
| dragon_merge_scales | `Your %s reverts to scales as you merge with them.` | polyself.c:513 | det | not 3.4.3 | inv_transform:   |
| dragon_scales_merge | `%s merges and hardens!` | read.c:1109 | det | all | inv_transform:  Dragon scales -> dragon scale mail (blessed: +1, blessed). |
| excalibur | `From the murky depths, a hand reaches up to bless the sword.` | fountain.c:388 | det | all | inv_transform: op=transform_dipped buc=blessed Dipped long sword becomes Excalibur: blessed, erodeproof, oeroded=0 (lawful XL>=5). |
| rub_djinni | `In a cloud of smoke, %s emerges!` | potion.c:2333 | ctx | all | inv_transform: op=otyp value=oil lamp Rubbing a magic lamp (apply.c:1482-1495): the wielded magic lamp becomes an oil lamp (otyp change, silent) before the djinni line; also smoky potions. |
| skin_back | `Your skin returns to its original form.` | polyself.c:1594 | det | all | inv_transform:  Dragon form ends: scales are worn armour again. |
| spell_book_faint | `This spellbook is too faint to be read any more.` | spell.c:385 | ctx | all | inv_transform: op=otyp value=spellbook of blank paper Selected book becomes spellbook of blank paper. |
| spell_book_faint2 | `This spellbook is too faint to read even once.` | spell.c:408 | ctx | not 3.4.3 | inv_transform: op=otyp value=spellbook of blank paper  |
| break_armor_boots | `Your boots fall away!` | polyself.c:993 | det | all | inv_unequip_floor: op=drop_worn slot=boots  |
| break_armor_boots2 | `Your boots %s off your feet!` | polyself.c:995 | det | all | inv_unequip_floor: op=drop_worn slot=boots  |
| break_armor_cloak_off | `Your %s falls off!` | polyself.c:905 | det | all | inv_unequip_floor: op=drop_worn slot=cloak Cloak (elven/mummy wrapping...) falls to the floor. |
| break_armor_falls | `Your armor falls around you!` | polyself.c:922 | det | all | inv_unequip_floor: op=drop_worn slot=body  |
| break_armor_falls_to | `Your %s falls to the %s!` | polyself.c:955, polyself.c:981 | det | not 3.4.3 | inv_unequip_floor: op=drop_worn slot=helm_or_shield  [older: 3.4.3: Your helmet falls to the %s!] |
| break_armor_gloves | `You drop your gloves%s!` | polyself.c:967 | det | all | inv_unequip_floor: op=drop_worn slot=gloves  |
| break_armor_helm_through | `Your %s %s through %s.` | polyself.c:950 | det | not 3.4.3 | inv_unequip_floor: op=drop_worn slot=helm  [older: 3.4.3: Your %s %s through %s %s.] |
| break_armor_seep_shirt | `You seep right through your shirt!` | polyself.c:936 | det | all | inv_unequip_floor: op=drop_worn slot=shirt  |
| break_armor_shield | `You can no longer hold your shield!` | polyself.c:974 | det | all | inv_unequip_floor: op=drop_worn slot=shield  |
| break_armor_shrink | `You shrink out of your %s!` | polyself.c:930 | det | all | inv_unequip_floor: op=drop_worn slot=body_or_cloak  |
| break_armor_small_shirt | `You become much too small for your shirt!` | polyself.c:938 | det | all | inv_unequip_floor: op=drop_worn slot=shirt  |
| break_armor_unsupported | `Your %s falls, unsupported!` | polyself.c:928 | det | all | inv_unequip_floor: op=drop_worn slot=cloak  |
| twoweapon_lost | `You can no longer use two weapons at once.` | wield.c:715 | det | all | twoweapon: op=flag  |
| twoweapon_lost2 | `You are no longer wielding two weapons at once.` | wield.c:512 | det | not 3.4.3,3.6.0 | twoweapon: op=flag  |
| twoweapon_off | `You switch to your primary weapon.` | wield.c:655 | det | all | twoweapon: op=flag  |
| twoweapon_on | `You begin two-weapon combat.` | wield.c:664 | det | all | twoweapon: op=flag  |
| charm_remove | `%s charms you.  You gladly %s your %s.` | steal.c:413 | det | all | unequip: op=unequip  |
| empty_handed | `You are empty %s.` | do_wear.c:2447, invent.c:3730, wield.c:146 | det | all | unequip: op=unequip slot=weapon No weapon wielded (wield '-' or ')' with nothing). Primary weapon slot cleared. |
| no_ammo | `You now have no ammunition readied.` | wield.c:384 | det | all | unequip: op=unequip slot=quiver  |
| no_ammo2 | `You no longer have ammunition readied.` | do_wear.c:2456 | det | all | unequip: op=unequip slot=quiver  |
| no_second_weapon | `You no longer have a second weapon readied.` | do_wear.c:2452 | det | all | unequip: op=unequip slot=swapweapon  |
| no_secondary | `You have no secondary weapon readied.` | wield.c:343 | det | all | unequip: op=unequip slot=swapweapon  |
| now_empty_handed | `You are now empty %s.` | wield.c:509 | det | not 3.4.3,3.6.0 | unequip: op=unequip slot=weapon  |
| seduce_remove | `%s seduces you and %s off your %s.` | steal.c:421 | det | all | unequip: op=unequip Armour being removed; theft completes later ('steals ...!'). |
| seducer_takes_off | `%s takes off your %s.` | mhitu.c:2745 | det | not 3.4.3,3.6.0,3.6.1 | unequip: op=unequip Foocubus removes worn armour (it stays in inventory). [older: 3.4.3: "Take off your %s; %s."; 3.6.0: "Take off your %s; %s."] |
| takeoff_all_finish | `You finish %s.` | do_wear.c:2538 | ctx | all | unequip:  'A' command multi-removal done ('disrobing'/'taking off ...'). |
| takeoff_continue | `You continue %s.` | do_wear.c:2615 | ctx | all | unequip:   |
| takeoff_finish | `You finish taking off your %s.` | do_wear.c:1617 | ctx | not 3.4.3,3.6.0,3.6.1,3.6.2 | unequip: op=unequip Multi-turn armour removal finished (nomovemsg). |
| takeoff_were | `You were wearing %s.` | do_wear.c:62 | det | all | unequip: op=unequip doname of the removed item (BUC/+n as known). |
| chain_breaks | `Your chain breaks!` | music.c:388 | det | not 3.4.3,3.6.0,3.6.1 | unpunish:  Punishment ended (ball stays where it is). |
| chain_disappears | `Your chain disappears.` | pray.c:472 | det | all | unpunish:   |
| wrest | `You wrest one last charge from the worn-out wand.` | zap.c:2140 | ctx | all | use_charge: op=charges value=-1 Wand at (x:0) used once more; will turn to dust ('<wand> turns to dust.' zap.c dozap). |
| occupation_stop | `You stop %s.` | allmain.c:531 | ctx | all | use_partial: op=partly_eaten_if Interrupted occupation ('You stop eating the food ration.'; occtxt 'eating <food>' set at eat.c:1779) => that food is now 'partly eaten' (split off a stack); ot... |
| eat_finish | `You finish eating %s.` | eat.c:466 | ctx | all | use_selected: op=use_one Food item fully consumed (slot -1 or the floor item). |
| eat_ring | `This ring is indigestible!` | eat.c:2528 | ctx | all | use_selected:   |
| quaff_prompt_note | `You have a %s feeling for a moment, then it passes.` | potion.c:1199, potion.c:575 | ctx | all | use_selected:  strange_feeling(): nothing obvious; potion still used up (unidentified -> docall). |
| read_scroll | `As you read the scroll, it disappears.` | read.c:387 | ctx | all | use_selected: op=use_one Selected scroll (r prompt letter) quan -1. Identity usually follows from the effect message (makeknown) or a 'Call a scroll labeled X:' prompt (docall) when not... |
| read_scroll_blind | `As you %s the formula on it, the scroll disappears.` | read.c:382 | ctx | all | use_selected: op=use_one  |
| read_scroll_blind_keep | `You %s the formula on the scroll.` | read.c:382 | ctx | not 3.4.3 | use_selected: op=use_one  |
| read_scroll_keep_name | `You read the scroll.` | read.c:387 | ctx | not 3.4.3 | use_selected: op=use_one nodisappear case: scroll of fire, or cursed remove curse. Still used up. |
| tin_consume | `You consume %s %s.` | eat.c:1363 | ctx | all | use_selected: op=use_one  |
| tin_discard | `You discard the open tin.` | eat.c:1350, eat.c:1397 | ctx | all | use_selected: op=use_one  |
| tin_empty | `It turns out to be empty.` | eat.c:1322 | ctx | all | use_selected: op=use_one  |
| fountain_wish | `Grateful for %s release, %s grants you a wish!` | fountain.c:71 | det | all | wish:   |
| throne_wish | `"By thine Imperious order, %s..."` | sit.c:220 | det | not 3.4.3 | wish:  Throne wish follows ('For what do you wish?'). [older: 3.4.3: "By thy Imperious order, %s..."] |
| wish_prompt | `For what do you wish?` | zap.c:5298 | det | n/a | wish:  Wish: the typed text and the resulting prinv (x - item) give the new item. |

### identify (84 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| malignant_aura | `You feel a malignant aura surround %s.` | sit.c:337 | amb | all | buc_maybe_curse: op=buc_maybe_curse rndcurse(): random subset of inventory becomes cursed (blessed->uncursed). Magicbane absorbs it ('the magic-absorbing blade'). |
| altar_flash | `There is %s flash as %s %s the altar.` | do.c:286 | det | all | buc_reveal: op=remove_by_name buc={'amber': 'blessed', 'black': 'cursed'} Also implies the item was dropped (removed from inventory). amber => blessed, black => cursed (hallucination: random colour, bknown not set). |
| altar_land | `%s %s on the altar.` | do.c:292 | det | all | buc_reveal: op=remove_by_name buc=uncursed Uncursed (bknown set). Also a drop. |
| cursed_cant_remove | `You can't.  %s cursed.` | do_wear.c:1569 | ctx | all | buc_reveal: op=buc buc=cursed Removal blocked; the item selected at the T/R prompt is cursed (bknown set). |
| cursed_slippery | `Despite your slippery %s, you can't.` | do_wear.c:1566 | ctx | not 3.4.3,3.6.0,3.6.1,3.6.2 | buc_reveal: op=buc buc=cursed  |
| food_terrible | `This %s is %s` | eat.c:1883 | ctx | all | buc_reveal: op=buc_hint terrible/grody => cursed (no bknown change in code; knowledge for the tracker); delicious/bland/gnarly => not cursed. |
| fountain_loss | `A feeling of loss comes over you.` | fountain.c:430 | ctx | all | buc_reveal: op=buc_not buc=cursed #dip into a fountain, uncurse branch (fountain.c:420-431): the dipped item was NOT cursed (unchanged). The curse branch (case 16) is SILENT. |
| gloves_merged | `The %s merged with your skin!` | do_wear.c:1512 | det | all | buc_reveal:   |
| helm_autocurse | `%s %s for a moment.` | do_wear.c:427 | det | all | buc_reveal: op=buc buc=cursed Helmet_on for helm of opposite alignment / dunce cap that was not cursed: it becomes cursed (and HoOA known). Same shape as charging glow (read.c:439) -- disamb... |
| ring_stuck | `The ring is stuck.` | do_wear.c:2326 | ctx | all | buc_reveal: op=buc buc=cursed  |
| weld | `%s%s %s to your %s!` | wield.c:170 | ctx | all | buc_reveal: op=equip slot=weapon buc=cursed Wielding a cursed weapon/weptool: item is now wielded and known cursed (set_bknown). Item = the one picked at the wield prompt. |
| welded_msg | `%s welded to your %s!` | wield.c:875 | det | not 3.4.3 | buc_reveal: op=buc buc=cursed weldmsg(): trying to unwield/drop a welded weapon; reveals cursed. [older: 3.4.3: Your %s %s welded to your %s!] |
| fountain_uncurse | `The %s glows for a moment.` | fountain.c:427 | ctx | not 3.4.3,3.6.0 | buc_set: op=buc buc=uncursed Dipped item was cursed, now uncursed (not when blind). [older: 3.4.3: The water glows for a moment.; 3.6.0: The water glows for a moment.] |
| holy_water_bless | `%s with %s aura.` | potion.c:1277 | ctx | not 3.4.3 | buc_set: op=buc  [older: 3.4.3: %s %s with a%s %s aura.] |
| holy_water_uncurse | `%s %s.` | potion.c:1279 | ctx | all | buc_set: op=buc Dip into holy water: amber => was cursed, now uncursed; unholy: brown => was blessed, now uncursed (bknown set unless hallucinating). |
| light_blue_aura | `You are surrounded by %s aura.` | pray.c:1131 | det | all | buc_set:  Prayer boon 4: all cursed items uncursed (each prints a glow line). |
| pray_fix_glow | `%s %s.` | pray.c:504, pray.c:566 | det | all | buc_set:  fix_worst_trouble: cursed item (TROUBLE_CURSED_ITEMS / unuseable hands) uncursed. |
| pray_uncurse_glow | `%s %s.` | pray.c:1137 | det | all | buc_set: op=buc buc=uncursed Prayer pat_on_head 4: each cursed item uncursed with this line (bknown set). |
| remove_curse_ok | `You feel like someone is helping you.` | read.c:1273 | amb | all | buc_uncurse_hidden: op=buc_maybe_uncurse Remove curse (or prayer fix): worn/wielded (blessed scroll: all) cursed items uncursed; bknown NOT set unless shown, so displayed BUC is unchanged. Items with k... |
| call_prompt | `Call %s:` | do_name.c:1483 | ctx | n/a | call_type: op=call_type getlin prompt; the typed text (echoed on the top line) becomes the type name: later displays show 'called <text>'. The prompt itself means the game did NOT iden... |
| call_prompt_sink | `Call a stream of %s fluid:` | do_name.c:1480 | ctx | all | call_type:   |
| call_type_prompt | `What do you want to call %s?` | do_name.c:1159 | ctx | all | call_type:   |
| dip_interesting | `Interesting...` | potion.c:2287 | ctx | all | context:  Dip had no visible effect (potion of water on same-BUC, etc.). |
| dip_mixture | `The mixture %s.` | potion.c:2076, potion.c:2078 | amb | all | context:  Alchemy: both potions consumed into new potion (printed later or unknown). |
| engrave_finger | `You %s the %s with your %s.` | engrave.c:1020 | det | all | context:   |
| novel_name | `%s already has a published name.` | do_name.c:1216 | det | not 3.4.3 | context:   |
| remove_curse_bad | `You feel like you need some help.` | read.c:1273 | det | all | context:  Remove curse while punished/cursed-confused: no uncursing (or curses when confused). |
| rotten_food | `Blecch!  Rotten %s!` | eat.c:1550 | det | all | context:   |
| see_invis_taste | `This tastes like %s%s.` | potion.c:762 | amb | all | context:  Fruit juice or see invisible (unidentified). Blessed see invisible = permanent SEE_INVIS. |
| wand_nothing_happens | `Nothing happens.` | zap.c:2233 | amb | n/a | context:  Generic: zapped wand with no visible effect (also many non-wand uses). Charge was spent if the wand was zappable; (0) charges => 'You feel a tingling'? no: 3.6 ... |
| weapon_warm | `Your weapon feels warm for a moment.` | read.c:1373 | det | all | context:  Confused enchant weapon blind; erodeproofing set (rknown unknown). |
| destroy_armor_cursed | `%s.` | read.c:1189 | ctx | all | enchant:  Cursed destroy armor on cursed armour: spe -1. Same text as stripspe for wands would be '... vibrates briefly.' |
| enchant_armor | `%s %s%s%s%s for a %s.` | read.c:1125 | amb | all | enchant: op=enchant_worn_armor Enchant armor on a random worn piece: silver+moment = +1, silver+while = +2..3 (blessed), black = -1 and cursed, 'violently ... moment' = +0/+1 at spe>=9. BUC: ... |
| enchant_weapon | `%s %s for a %s.` | wield.c:820 | amb | all | enchant: op=enchant_wielded chwepon(): blue = +, black = -; moment = 1, while = 2+. Also uncurses on +. Wielded weapon only. The SAME text is produced by scroll of charging on a wand/tool ... |
| enchant_armor_vibrate | `%s %s.` | read.c:1153 | det | all | enchant_hint:  Armour now above safe limit (spe>3, or >5 elven). |
| enchant_armor_conf | `%s covered by a %s %s %s!` | read.c:1055 | det | all | erodeproof: op=erodeproof value={'shimmering': True, 'mottled': False} Confused enchant armor: shimmering => erodeproof (rknown), mottled => proofing removed. |
| erode_item_immune | `%s %s %s not affected by %s.` | trap.c:206 | det | not 3.4.3,3.6.0 | erodeproof:  Material immune or already known proofed. [older: 3.4.3: %s's %s %s not affected.; 3.6.0: %s %s %s not affected.] |
| erode_item_proof | `Somehow, %s %s %s not affected by the %s.` | trap.c:213 | amb | not 3.4.3,3.6.0 | erodeproof: op=erodeproof_maybe Erodeproof (rknown set -> next listing shows rustproof/fireproof...) OR blessed luck save (no rknown). [older: 3.4.3: Somehow, %s's %s %s not affected.; 3.6.0: Somehow, %s %s %s not affected.] |
| erode_item | `%s %s %s%s!` | trap.c:236 | det | not 3.4.3 | erosion: op=erosion Hero's item erodes one level: ''->1, ' further'->2, ' completely'->3 (erosion kind by verb: smoulder=burnt, rust=rusty, rot=rotted, corrode=corroded). [older: 3.4.3: %s's %s %s%s!] |
| erode_item_max | `Your %s %s completely %s.` | trap.c:271 | det | all | erosion: op=erosion value=3  |
| weapon_duller | `Your %s %s much duller now.` | wield.c:782 | det | not 3.4.3 | erosion:   |
| as_good_as_new | `%s as good as new!` | read.c:1063, read.c:1383 | det | all | erosion_fix: op=erosion value=0  |
| cleaver_sharper | `Your %s %s much sharper now.` | wield.c:761 | det | not 3.4.3 | erosion_fix:   |
| amnesia_1 | `Who was that Maud person anyway?` | read.c:1592 | det | all | forget: op=forget_discoveries Scroll of amnesia: forgets map and some discoveries (forget_objects: random 1/3 of known types become unknown) and spells. |
| amnesia_2 | `Thinking of Maud you forget everything else.` | read.c:1594 | det | all | forget: op=forget_discoveries  |
| amnesia_3 | `As your mind turns inward on itself, you forget everything else.` | read.c:1589 | det | all | forget: op=forget_discoveries  |
| amnesia_4 | `Your mind releases itself from mundane concerns.` | read.c:1587 | det | all | forget: op=forget_discoveries  |
| identified_all | `You have already identified all %sof your possessions.` | invent.c:2352 | det | not 3.4.3 | identify_context:   [older: 3.4.3: You have already identified all of your possession] |
| identify_menu | `What would you like to identify %s?` | invent.c:2301 | det | all | identify_context:  Identify menu; each chosen item then printed by prinv (invent.c:2286) as an inv_line with full identification (slot := item). 'You have already identified all o... |
| identify_nothing | `You're not carrying anything to be identified.` | read.c:1511 | det | not 3.4.3 | identify_context:   |
| wand_digging_engrave | `This %s is a wand of digging!` | engrave.c:754 | ctx | all | learn: op=learn otyp=wand of digging  |
| wand_fire_engrave | `This %s is a wand of fire!` | engrave.c:777 | ctx | all | learn: op=learn otyp=wand of fire  |
| wand_lightning_engrave | `This %s is a wand of lightning!` | engrave.c:788 | ctx | all | learn: op=learn otyp=wand of lightning  |
| gold_detect_fail | `You feel materially poor.` | detect.c:372 | ctx | all | learn_selected:   |
| magic_map | `A map coalesces in your mind!` | read.c:1572 | ctx | all | learn_selected: op=learn otyp=scroll of magic mapping  |
| scroll_blank | `This scroll seems to be blank.` | read.c:1266 | ctx | all | learn_selected: op=learn otyp=scroll of blank paper Selected scroll is blank paper (not used up). |
| scroll_blank_known | `You don't remember there being any magic words on this scroll.` | read.c:1264 | ctx | all | learn_selected: op=learn otyp=scroll of blank paper  |
| scroll_charging | `This is a charging scroll.` | read.c:1532 | ctx | all | learn_selected: op=learn otyp=scroll of charging  |
| scroll_identify | `This is an identify scroll.` | read.c:1493 | ctx | all | learn_selected: op=learn otyp=scroll of identify  |
| scroll_identify_conf | `You identify this as an identify scroll.` | read.c:1489 | ctx | all | learn_selected: op=learn otyp=scroll of identify  |
| spell_book_blank | `This spellbook is all blank.` | spell.c:476 | ctx | all | learn_selected: op=learn otyp=spellbook of blank paper  |
| dunce_cap_on | `You feel %s.` | do_wear.c:435 | det | all | learn_worn: op=learn otyp=dunce cap buc=cursed Helmet_on: dunce cap worn (autocursed, Int/Wis fixed at 6). |
| name_artifact_slip | `While engraving, your %s slips.` | do_name.c:1270 | det | not 3.4.3 | name_object:  Tried to name an existing artifact name: name altered. [older: 3.4.3: While engraving your %s slips.] |
| name_prompt | `What do you want to name %s ` | do_name.c:1220 | ctx | not 3.4.3 | name_object:  #name an individual object; later shown as '<item> named <text>'. [older: 3.4.3: What do you want to name %s %s?] |
| cannot_drop_loadstone | `For some reason, you cannot %s%s the stone%s!` | do.c:580 | det | all | otyp_hint: op=learn otyp=loadstone buc=cursed Cursed loadstone: reveals loadstone + cursed (canletgo do.c:580). |
| engr_bugs_fast | `The bugs on the %s speed up!` | engrave.c:680 | ctx | all | otyp_hint: op=otyp_in  |
| engr_bugs_slow | `The bugs on the %s slow down!` | engrave.c:674 | ctx | all | otyp_hint: op=otyp_in  |
| engr_bugs_stop | `The bugs on the %s stop moving!` | engrave.c:720 | ctx | all | otyp_hint: op=otyp_in  |
| engr_bullet | `The %s is riddled by bullet holes!` | engrave.c:711 | ctx | all | otyp_hint: op=otyp_in  |
| engr_fights | `The wand unsuccessfully fights your attempt to write!` | engrave.c:669 | ctx | all | otyp_hint: op=otyp_in  |
| engr_flames | `Flames fly from the wand.` | engrave.c:780 | ctx | all | otyp_hint: op=otyp_in  |
| engr_gravel | `Gravel flies up from the floor.` | engrave.c:757 | ctx | all | otyp_hint: op=otyp_in  |
| engr_ice | `A few ice cubes drop from the wand.` | engrave.c:726 | ctx | all | otyp_hint: op=otyp_in  |
| engr_lightning | `Lightning arcs from the wand.` | engrave.c:792 | ctx | all | otyp_hint: op=otyp_in  |
| engr_vanishes | `The engraving on the %s vanishes!` | engrave.c:735, engrave.c:743 | ctx | all | otyp_hint: op=otyp_in  |
| engrave_with | `You %s the %s with %s.` | engrave.c:1018 | det | all | otyp_hint: op=engrave_verb Engrave verb reveals the stylus kind: burn into = wand of fire/lightning, engrave = wand of digging / hard gem / blade, write in the dust = anything else (no wa... |
| holy_water_awe | `You feel full of awe.` | potion.c:674 | ctx | all | otyp_hint:  Quaffed holy water as non-chaotic: blessed water; cures sickness and lycanthropy ('You feel purified.'), exercises Wis/Con. |
| holy_water_proud | `You feel quite proud of yourself.` | potion.c:666 | ctx | all | otyp_hint:  Quaffed unholy water as chaotic/undead/demon: cursed water; heals; lycanthrope may transform. |
| rub_lantern | `Rubbing the electric lamp is not particularly rewarding.` | apply.c:1504 | det | all | otyp_hint:   |
| rub_smoke | `You %s smoke.` | apply.c:1499 | ctx | not 3.4.3 | otyp_hint:  Rubbed lamp is a magic lamp with charges left (no djinni this time). |
| touchstone_scratch | `You make %s%sscratch marks on the %s.` | apply.c:2469 | ctx | all | otyp_hint:  Non-touchstone (gray stone is flint/luckstone/loadstone) or hard object. |
| touchstone_scritch | `"scritch, scritch"` | apply.c:2347 | ctx | all | otyp_hint:  Touchstone + hard gem (real gem, colour not shown). |
| touchstone_streak | `You see %s streaks on the %s.` | apply.c:2473 | ctx | all | otyp_hint: op=gem_streak Rubbing a gem on a touchstone (non-identifying case): colour streak = glass vs gem colour; 'scritch, scritch' = hard gem. |
| unholy_water_dread | `You feel full of dread.` | potion.c:687 | ctx | all | otyp_hint:  Quaffed unholy water as neutral (lawful: 'This burns like acid!'): cursed water; lycanthrope may transform. |

### shop (24 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| shop_bought | `You bought %s for %ld gold piece%s.%s` | shk.c:1665 | det | all | buy: op=paid Item no longer unpaid; gold -n (status line). |
| shop_bought_id | `%s; you bought %s for %ld gold piece%s.%s` | shk.c:2579 | det | n/a | buy: op=paid Shopkeeper names the (non-magic) item: type identified. |
| shop_free | `You got that for free!` | shk.c:2486, shk.c:2643 | det | all | buy:   |
| shop_paid_used | `You paid for %s at a cost of %ld gold piece%s.%s` | shk.c:1664 | det | all | buy:   |
| shop_careful | `%s says "You be careful with my %s!"` | wield.c:219 | det | all | context:  Wielded an unpaid item. |
| shop_credit_add | `%ld %s added to your credit; total is now %ld %s.` | shk.c:3134 | det | not 3.4.3 | credit:   |
| shop_credit_est | `You have established %ld %s credit.` | shk.c:3131 | det | not 3.4.3 | credit:   |
| shop_inherits | `%s gratefully inherits all your possessions.` | shk.c:1825 | det | all | death:   |
| lost_merch | `You owe %ld %s for lost merchandise.` | pickup.c:2571, pickup.c:3263 | det | all | debt:   |
| shop_escape | `You escaped the shop without paying!` | shk.c:489 | det | all | debt:   |
| shop_owe | `You owe %s %ld %s.` | shk.c:4646, shk.c:795 | det | all | debt:   |
| shop_steal | `You stole %ld %s worth of merchandise.` | shk.c:498 | det | all | debt:  Left the shop with unpaid items: they become yours (no longer unpaid). |
| shop_usage_fee | `"%s%sUsage fee, %ld %s."` | shk.c:4596 | det | all | debt:   |
| shop_credit_cover | `Your credit of %ld %s is used to cover your shopping bill.` | shk.c:485 | det | all | pay:   |
| shop_give_all | `You give %s all your%s gold.` | shk.c:1365 | det | all | pay: op=gold value=0  |
| shop_give_gold | `You give %s the %ld gold piece%s %s asked for.` | shk.c:1361 | det | all | pay: op=gold  |
| shop_thanks | `"Thank you for shopping in %s %s!"` | shk.c:1562 | det | all | pay:   |
| shop_list_price | `The list price of %s%s%s is %ld %s%s.` | shk.c:2718 | det | not 3.4.3 | price_quote:   [older: 3.4.3: The list price of %s is %ld %s%s.] |
| shop_price_quote | `%s %ld %s %s %s%s."` | shk.c:2707 | det | not 3.4.3 | price_quote: op=price Picked up an unpaid item: price per unit. The prinv line (with '(unpaid, N zorkmids)') follows. Price = base*(1 +1/3 if o_id%4==0 (3.6: by o_id) ) * CHA/dunce/t... |
| shop_will_cost | `%s will cost you %ld %s%s.` | shk.c:2694 | det | all | price_quote:   |
| shop_sold | `You sold %s for %ld gold piece%s.%s` | shk.c:3299 | det | all | sell:  Item already dropped (drop message precedes); gold +n. |
| shop_sold_id | `%s; you sold %s for %ld gold piece%s.%s` | shk.c:2579 | det | n/a | sell:   |
| shop_uninterested | `%s seems uninterested.` | shk.c:3077 | det | all | sell:   |
| shop_sell_offer | `%s offers%s %ld gold piece%s for %s%s ` | shk.c:3253 | det | not 3.4.3 | sell_offer: op=price Selling: offer = base/2 (or /3; dunce/tourist /3) -> price ID. Answer char follows. [older: 3.4.3: %s offers%s %ld gold piece%s for%s %s %s.  Sell %s] |

### spell (11 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| spell_difficulty | `You have difficulty remembering the spell.` | spell.c:920 | det | not 3.4.3 | retention:  <=500 turns left. |
| spell_fading | `Your recall of this spell is gradually fading.` | spell.c:924 | det | not 3.4.3 | retention:  Cast spell has <=2000 turns retention left (spell menu Retention column is exact). |
| spell_faint | `Your knowledge of this spell is growing faint.` | spell.c:922 | det | all | retention:  <=1000 turns left. |
| spell_strain | `You strain to recall the spell.` | spell.c:918 | det | all | retention:  <=100 turns left. |
| spell_twisted | `Your knowledge of this spell is twisted.` | spell.c:913 | det | all | retention:  Spell forgotten (retention 0, '(gone)'). |
| spell_known_well | `You know %s quite well already.` | spell.c:390 | det | all | spell_learn:   |
| spell_learn | `You add %s to your repertoire.` | spell.c:417 | det | all | spell_learn: op=spell_add New spell (letter = next free; 'You learn' is the first spell). Book type becomes known (makeknown). splname is '"x"' when the book was identified, 'the "x" spe... |
| spell_refresh | `Your knowledge of %s is %s.` | spell.c:393 | det | not 3.4.3 | spell_learn: op=spell_refresh  [older: 3.4.3: Your knowledge of %s is keener.] |
| spell_begin | `You begin to %s the runes.` | spell.c:584 | ctx | all | study:  Studying the selected book (r prompt letter); result follows when done. |
| spell_continue | `You continue your efforts to %s.` | spell.c:471 | ctx | not 3.4.3 | study:   [older: 3.4.3: You continue your efforts to memorize the spell.] |
| spell_too_hard | `These runes were just too much to comprehend.` | spell.c:144 | det | all | study:   |

### stat (67 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| align_convert | `You have a %ssense of a new direction.` | attrib.c:1154 | det | not 3.4.3 | alignment: op=alignment_from_status Altar conversion; status line alignment changes. |
| helm_oa_off | `Your mind is %s.` | attrib.c:1162 | det | not 3.4.3 | alignment:   |
| helm_oa_on | `Your mind oscillates %s.` | attrib.c:1160 | det | not 3.4.3 | alignment:  Helm of opposite alignment worn (cursed autocurses). |
| seduce_dumps | `You are down in the dumps.` | mhitu.c:2620 | det | all | attr_change:   |
| seduce_senses_dulled | `Your senses are dulled.` | mhitu.c:2626 | det | all | attr_change:   |
| encumbrance | `Your movements are slowed slightly because of your load.` | pickup.c:1616 | det | all | encumbrance:  Burdened (status line). |
| encumbrance_less | `Your movements are only slowed slightly by your load.` | pickup.c:1637 | det | all | encumbrance:   |
| encumbrance_none | `Your movements are now unencumbered.` | pickup.c:1634 | det | all | encumbrance:   |
| encumbrance_overtaxed | `You %s move a handspan with this load!` | pickup.c:1626 | det | all | encumbrance:   |
| encumbrance_strained | `You %s under your heavy load.  Movement is very hard.` | pickup.c:1622 | det | all | encumbrance:   |
| encumbrance_stressed | `You rebalance your load.  Movement is difficult.` | pickup.c:1619 | det | all | encumbrance:   |
| god_mood | `You feel that %s is %s.` | pray.c:695, pray.c:930 | det | all | god:  Prayer result: well-pleased/pleased/satisfied (pat_on_head 0) vs displeased (prayer timeout too high / luck). |
| god_power | `You feel the power of %s increase.` | pray.c:1649 | det | all | god:  Sacrifice reduced prayer timeout / luck up. |
| god_power_decrease | `Unluckily, you feel the power of %s decrease.` | pray.c:1674 | det | all | god:   |
| hopeful | `You have a hopeful feeling.` | pray.c:1731 | det | all | god:  Sacrifice with god angry reduces anger / prayer timeout. |
| inadequacy | `You have a feeling of inadequacy.` | pray.c:1712 | det | all | god:   |
| partially_absolved | `You feel partially absolved.` | pray.c:1720 | det | all | god:   |
| reconciliation | `You have a feeling of reconciliation.` | pray.c:1738 | det | all | god:   |
| full_heal_pot | `You feel completely healed.` | potion.c:1009 | det | all | hp_change:  Full healing: max HP +4/+8 if at full (status line). |
| golden_glow | `You are surrounded by %s glow.` | pray.c:1091 | det | all | hp_change: op=prayer_boon Prayer boon: restore a lost level, else max HP +5; Str restored; hunger fixed. |
| heal_pot | `You feel %sbetter.` | zap.c:2479 | det | all | hp_change:  Healing / extra healing / prayer / unicorn horn ('You feel better.' generic). |
| lifesave_better | `You feel much better!` | end.c:1174 | det | all | hp_change:   |
| seduce_again | `You feel good enough to do it again.` | mhitu.c:2662 | det | all | hp_change:   |
| seduce_exhausted | `You feel exhausted.` | mhitu.c:2645 | det | all | hp_change:   |
| seduce_full_potential | `You feel raised to your full potential.` | mhitu.c:2657 | det | all | hp_change:  Foocubus: Pw max + |
| seduce_out_of_shape | `You feel out of shape.` | mhitu.c:2633 | det | all | hp_change:   |
| seduce_restored | `You feel restored to health!` | mhitu.c:2679 | det | all | hp_change:   |
| throne_heal | `You feel much, much better!` | sit.c:180 | det | all | hp_change:  Throne: full HP, max HP +? (status line), cures. |
| throne_shock | `A%s electric shock shoots through your body!` | sit.c:173 | det | all | hp_change:  Throne: shock; resisted ('n') or max HP loss. |
| faint | `You faint from lack of food.` | eat.c:2989 | det | all | hunger:   |
| glutton | `You feel like a glutton!` | eat.c:247 | det | all | hunger:   |
| hard_time | `You're having a hard time getting all of it down.` | eat.c:2881 | det | all | hunger:  Satiation warning (choke risk). |
| hunger | `You %s.` | eat.c:3041, eat.c:3061 | det | n/a | hunger: op=hunger Hunger state change (status line shows Hungry/Weak). |
| level_down | `%s level %d.` | exper.c:215 | det | all | level_change: op=level value=$level-1 Level drain (losexp): new level = level-1; intrinsics of the lost level removed with lose messages (adjabil). |
| level_up | `Welcome %sto experience level %d.` | exper.c:312 | det | not 3.4.3,3.6.0 | level_change: op=level value=$level 'back' = regaining a drained level. Role/race level intrinsics may follow (adjabil). [older: 3.4.3: Welcome to experience level %d.; 3.6.0: Welcome to experience level %d.] |
| more_experienced | `You feel more experienced.` | exper.c:283 | det | all | level_change:  pluslvl() from potion/wraith/prayer; level line follows. |
| seduce_curious | `You have a curious feeling...` | mhitu.c:2636 | det | all | level_change:   |
| seduce_educational | `That was a very educational experience.` | mhitu.c:2674 | det | all | level_change:   |
| crabgrass | `You see crabgrass at your %s.  A funny thing in a dungeon.` | pray.c:1782 | det | all | luck: op=luck  |
| four_leaf | `You glimpse a four-leaf clover at your %s.` | pray.c:1782 | det | all | luck: op=luck Sacrifice raised luck. |
| four_leaf_blind | `You think %s brushed your %s.` | pickup.c:2418, pray.c:1779 | det | all | luck: op=luck  |
| luck_changing | `You feel your luck is changing.` | sit.c:200 | det | all | luck:  Throne: luck +1 or -1 (unknown sign). |
| eat_bad_feeling | `You have a bad feeling deep inside.` | eat.c:666 | det | all | luck_align:  Cannibal (Caveman/orc exempt) / pet: luck -5 (pet) or aggravate. |
| eat_cannibal | `You cannibal!  You will regret this!` | eat.c:667 | det | all | luck_align: op=intrinsic prop=AGGRAVATE_MONSTER value=True Luck -2..-5, aggravate monster intrinsic (silent). |
| guilty | `You feel guilty.` | eat.c:1163, read.c:1691 | det | all | luck_align:  Vegetarian/knight/samurai conduct breach: alignment -1. |
| guilty_unicorn | `You feel guilty...` | mon.c:2477 | det | all | luck_align:  Killed a co-aligned unicorn: luck -5. |
| hypocrite | `You feel like a hypocrite.` | mon.c:2899 | det | not 3.4.3,3.6.0 | luck_align:  Attacked while standing on an engraved Elbereth (monster scared by it, or peaceful): alignment -5 (-rnd(5) when already low), engraving erased (mon.c:2895-2915;... |
| magic_trap_prodigal | `You feel %slike the prodigal son.` | trap.c:3251 | det | all | luck_align:   |
| murderer | `You murderer!` | mon.c:2469 | det | all | luck_align: op=intrinsic prop=TELEPAT value=False Killed a peaceful human/elf as non-chaotic: luck -2, intrinsic telepathy LOST, alignment -5. |
| priest_cheapskate | `"Cheapskate."` | priest.c:603 | det | all | luck_align:   |
| priest_pious | `"Thou art indeed a pious individual."` | priest.c:610 | det | all | luck_align:   |
| priest_selfless | `"Thy selfless generosity is deeply appreciated."` | priest.c:633 | det | all | luck_align:  Big donation: alignment +2 or cleansed (no protection: limit reached). |
| priest_thanks | `"I thank thee for thy contribution."` | priest.c:605 | det | all | luck_align:   |
| priest_blessing | `"I bestow upon thee a blessing."` | priest.c:614 | det | all | protection:  Temporary clairvoyance (200*XL..400*XL donation while poor). |
| priest_protection | `"Thy devotion has been rewarded."` | priest.c:625 | det | all | protection: op=intrinsic prop=PROTECTION value=True Donated 400*XL..600*XL: intrinsic PROTECTION (AC -2..4 first time, then -1); AC on status line. |
| amulet_drain | `You feel the amulet draining your energy away.` | spell.c:949 | det | all | pw_change: op=learn_carried otyp=Amulet of Yendor Casting while carrying the real Amulet of Yendor (proves it is real). |
| anti_magic_drain | `You feel momentarily lethargic.` | trap.c:3903 | det | all | pw_change:   |
| charged_up | `You feel charged up!` | read.c:1520 | det | all | pw_change:  Confused charging: Pw restored (status line). |
| discharged | `You feel discharged.` | read.c:1517 | det | not 3.4.3 | pw_change:   |
| energy_drain_seduce | `You feel drained of energy.` | mhitu.c:2612 | det | all | pw_change:   |
| energy_drain_trap | `You feel your magical energy drain away%c` | trap.c:3909 | det | not 3.4.3 | pw_change:   [older: 3.4.3: You feel your magical energy drain away!] |
| gain_energy | `Magical energies course through your body.` | potion.c:1085 | det | all | pw_change:   |
| lose_energy | `You feel lackluster.` | potion.c:1083 | det | all | pw_change:   |
| mild_buzz | `You feel a mild buzz.` | eat.c:970 | det | all | pw_change:  Newt: Pw +1..3 (maybe max +1). |
| skill_advance | `You feel more confident in your %sskills.` | weapon.c:72 | det | all | skills:  A skill can be #enhanced. |
| skill_dangerous | `You feel you could be more dangerous!` | weapon.c:1285 | det | all | skills:   |
| skill_enhanced | `You are now %s skilled in %s.` | weapon.c:1134 | det | all | skills:  #enhance result; the #enhance menu itself lists all skill levels (sync). |

### attribute (13 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| attr_innate | `Your innate %s has %s.` | attrib.c:179 | det | not 3.4.3,3.6.0 | attr_base_change:  Base value changed but current unchanged (ring/gauntlets). |
| attr_gain | `You feel %s%s!` | attrib.c:187 | det | all | attr_change: op=attr_delta_sign adjattrib(): + strong/smart/wise/agile/tough/charismatic = Str/Int/Wis/Dex/Con/Cha up; weak/stupid/foolish/clumsy/fragile/repulsive = down; 'very' = \|change\|>1.... |
| brain_eaten | `Your brain is eaten!` | eat.c:513 | det | all | attr_change:  Mind flayer tentacle: Int -rnd(2) (status line), possible amnesia. |
| brain_food | `Yum!  That was real brain food!` | eat.c:1088 | det | not 3.4.3,3.6.0,3.6.1 | attr_change:  Ate a mind flayer: Int +1. [older: 3.4.3: Yum! That was real brain food!; 3.6.0: Yum! That was real brain food!] |
| exercise | `You %s %s.` | attrib.c:599 | det | all | attr_change: op=attr_delta exerchk(): Str/Wis/Dex/Con +1 (must have been) or -1 (haven't been); the 'You feel ...!' line precedes it. |
| monster_spell_weaker | `You suddenly feel weaker!` | mcastu.c:452 | det | all | attr_change:  Monster 'weaken you' spell: Str loss (status line). |
| spell_contact_poison | `The book was coated with contact poison!` | spell.c:148 | det | all | attr_change:   |
| str_restored_pray | `You feel %sstronger.` | pray.c:401 | det | not 3.4.3 | attr_change:  Prayer fixes TROUBLE_POISONED / lost strength. [older: 3.4.3: You feel better.] |
| tin_spinach | `This makes you feel like %s!` | eat.c:1408 | det | all | attr_change:  Spinach: Str +rnd (blessed) or +1 (Popeye) ; Swee'pea hallu. |
| attr_at_max | `You're %s as %s as you can get.` | attrib.c:174 | det | not 3.4.3 | attr_nochange:  Attribute at max/min (with 'currently' when a worn item bonus is involved). [older: 3.4.3: You're already as %s as you can get.] |
| dunce_cap_block | `Your cap constricts briefly, then relaxes again.` | attrib.c:127 | det | all | attr_nochange:  Dunce cap worn (identifies it). |
| restore_ability | `Wow!  This makes you feel %s!` | potion.c:604 | det | all | attr_restore:  Restore ability potion/spell (great/good/fine?); fountain variant 'Wow!  This makes you feel great!' (fountain.c:236) restores all and is blessed. |
| restore_ability_bad | `Ulch!  This makes you feel mediocre!` | potion.c:600 | det | all | attr_restore:  Cursed restore ability: nothing restored (identifies it). |

### intrinsic (141 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| eat_poisonous | `Ecch - that must have been poisonous!` | eat.c:1651, eat.c:2580 | det | all | context:  Poisonous corpse without resistance: Str loss or HP loss. With resistance: 'You seem unaffected by the poison.' (proves POISON_RES). |
| fountain_invis | `You feel %s.` | fountain.c:310, fountain.c:312 | det | n/a | context:  Fountain 'see invisible monsters' joke; no state change ('Then it passes.'). |
| teleport_noctrl_sokoban | `You feel very disoriented for a moment.` | artifact.c:1569, teleport.c:794 | det | all | context:  Level teleport blocked (Amulet / endgame / Sokoban). |
| unchanging_amulet_fail | `Your %s %s!` | polyself.c:1076 | amb | all | context:   |
| you_feel_tired_magic_trap | `You feel tired.` | trap.c:3271 | det | all | context:   |
| crown | `"I crown thee...  The Hand of Elbereth!"` | pray.c:799 | det | all | crowning: op=intrinsics Crowning: see invisible, fire/cold/shock/sleep/poison resistance (FROMOUTSIDE) + gift weapon. |
| crown_chosen | `"Thou art chosen to %s for My Glory!"` | pray.c:813 | det | all | crowning: op=intrinsics  |
| crown_envoy | `"Thou shalt be my Envoy of Balance!"` | pray.c:806 | det | all | crowning: op=intrinsics  |
| feeling_subsides | `The feeling subsides.` | fountain.c:271, potion.c:726, zap.c:2188 | det | all | enlightenment:   |
| self_knowledge | `You feel self-knowledgeable...` | fountain.c:267, potion.c:723, zap.c:2185 | det | all | enlightenment: op=enlightenment_follows Enlightenment window follows (attributes list). Source: potion/wand/fountain/crowning. |
| throne_insight | `You are granted an insight!` | sit.c:261 | det | all | enlightenment:  Throne: enlightenment (or identify) follows. |
| boots_speed_on | `You feel yourself speed up%s.` | do_wear.c:186 | det | all | extrinsic_gain: op=extrinsic prop=FAST value=True Speed boots on (identifies them). |
| cloak_invis_on | `Suddenly you can%s yourself.` | do_wear.c:316 | det | all | extrinsic_gain:  Cloak of invisibility / ring of invisibility on/off feedback. |
| ring_invis_on_seeinv | `Suddenly you are transparent, but there!` | do_wear.c:937 | det | all | extrinsic_gain:  Ring of invisibility on while seeing invisible. |
| stealth_float | `You float imperceptibly.` | do_wear.c:112 | det | not 3.4.3 | extrinsic_gain: op=extrinsic prop=STEALTH value=True  |
| stealth_on | `You %s very quietly.` | do_wear.c:110, do_wear.c:114 | det | all | extrinsic_gain: op=extrinsic prop=STEALTH value=True toggle_stealth(): elven boots/cloak (identifies). |
| amulet_breath_off | `You suddenly inhale an unhealthy amount of %s!` | do_wear.c:820 | det | not 3.4.3,3.6.0 | extrinsic_loss:  Removed amulet of magical breathing underwater. [older: 3.4.3: You suddenly inhale an unhealthy amount of water!; 3.6.0: You suddenly inhale an unhealthy amount of water!] |
| boots_speed_off | `You feel yourself slow down%s.` | do_wear.c:236 | det | all | extrinsic_loss: op=extrinsic prop=FAST value=False  |
| ring_invis_off | `Your body seems to unfade%s.` | do_wear.c:1058 | det | all | extrinsic_loss:   |
| ring_invis_off2 | `Suddenly you cannot see yourself.` | do_wear.c:1051 | det | all | extrinsic_loss:   |
| stealth_off | `You sure are noisy.` | do_wear.c:116 | det | all | extrinsic_loss: op=extrinsic prop=STEALTH value=False  |
| displacement | `You feel that monsters%s have difficulty pinpointing your location.` | do_wear.c:151 | det | not 3.4.3 | extrinsic_toggle: op=extrinsic prop=DISPLACED value=not $no_longer  |
| abil_gain | `You feel %s!` | attrib.c:956 | ctx | all | intrinsic_gain: op=intrinsic_map value=True adjabil() level-up gain (attrib.c tables arc/bar/cav/hea/kni/mon/pri/ran/rog/sam/tou/val/wiz/elf abil): role+level tell which property. quick=FAST (Bar/Cav/Kni/... |
| eat_cold_res | `You feel full of hot air.` | eat.c:883 | det | all | intrinsic_gain: op=intrinsic prop=COLD_RES value=True  |
| eat_disint_res | `You feel very firm.` | eat.c:890 | det | all | intrinsic_gain: op=intrinsic prop=DISINT_RES value=True  |
| eat_disint_res_h | `You feel totally together, man.` | eat.c:890 | det | all | intrinsic_gain: op=intrinsic prop=DISINT_RES value=True  |
| eat_fire_res | `You feel a momentary chill.` | eat.c:869 | det | all | intrinsic_gain: op=intrinsic prop=FIRE_RES value=True  |
| eat_fire_res_h | `You be chillin'.` | eat.c:869 | det | all | intrinsic_gain: op=intrinsic prop=FIRE_RES value=True  |
| eat_poison_res | `You feel healthy.` | eat.c:907 | det | all | intrinsic_gain: op=intrinsic prop=POISON_RES value=True  |
| eat_poison_res2 | `You feel especially healthy.` | eat.c:907 | det | all | intrinsic_gain: op=intrinsic prop=POISON_RES value=True Already resistant from another source (worn item / race), now intrinsic too. |
| eat_quantum_faster | `You seem faster.` | eat.c:1059 | det | all | intrinsic_gain: op=intrinsic prop=FAST value=True  |
| eat_shock_res | `Your health currently feels amplified!` | eat.c:900 | det | all | intrinsic_gain: op=intrinsic prop=SHOCK_RES value=True  |
| eat_shock_res_h | `You feel grounded in reality.` | eat.c:898 | det | all | intrinsic_gain: op=intrinsic prop=SHOCK_RES value=True  |
| eat_sleep_res | `You feel wide awake.` | eat.c:876 | det | all | intrinsic_gain: op=intrinsic prop=SLEEP_RES value=True Also eating a ring of sleep resistance... (eataccessory eat.c:2042). |
| eat_stalker_invis | `You feel hidden!` | eat.c:1003 | det | all | intrinsic_gain: op=intrinsic prop=INVIS value=True Stalker eaten while invisible: permanent INVIS and SEE_INVIS. If not invisible: temporary invisibility (self_invis_message) instead. |
| eat_tele_control | `You feel in control of yourself.` | eat.c:921 | det | all | intrinsic_gain: op=intrinsic prop=TELEPORT_CONTROL value=True  |
| eat_tele_control_h | `You feel centered in your personal space.` | eat.c:921 | det | all | intrinsic_gain: op=intrinsic prop=TELEPORT_CONTROL value=True  |
| eat_telepathy | `You feel a strange mental acuity.` | eat.c:929 | det | all | intrinsic_gain: op=intrinsic prop=TELEPAT value=True  |
| eat_telepathy_h | `You feel in touch with the cosmos.` | eat.c:929 | det | all | intrinsic_gain: op=intrinsic prop=TELEPAT value=True  |
| eat_teleportitis | `You feel very jumpy.` | eat.c:914 | det | all | intrinsic_gain: op=intrinsic prop=TELEPORT value=True  |
| eat_teleportitis_h | `You feel diffuse.` | eat.c:914 | det | all | intrinsic_gain: op=intrinsic prop=TELEPORT value=True  |
| fountain_see_invis | `You see an image of someone stalking you.` | fountain.c:316 | det | all | intrinsic_gain: op=intrinsic prop=SEE_INVIS value=True Fountain quaff: permanent SEE_INVIS ('But it disappears.'). |
| pray_gift_intrinsic | `"and thus I grant thee the gift of %s!"` | pray.c:1152 | det | all | intrinsic_gain: op=intrinsic_map Prayer boon 5: first missing of Telepathy, Speed (intrinsic Fast), Stealth; else divine protection (AC -2..4 first time, -1 after; status line AC). |
| throne_vision | `Your vision becomes clear.` | sit.c:246 | det | all | intrinsic_gain: op=intrinsic prop=SEE_INVIS value=True Throne (sit.c:236-248): when Luck>=0 and SEE_INVIS not already intrinsic -> permanent SEE_INVIS; otherwise 'An image forms in your mind.' (magic mapping). |
| wand_speed_self | `You speed up.` | zap.c:2410 | det | all | intrinsic_gain: op=intrinsic prop=FAST value=True Zapped self with speed monster (or eating... ): permanent intrinsic FAST. |
| wand_speed_self2 | `Your quickness feels more natural.` | zap.c:2412 | det | all | intrinsic_gain: op=intrinsic prop=FAST value=True Already Fast via speed boots; now intrinsic too. |
| abil_lose | `You feel %s!` | attrib.c:962 | ctx | all | intrinsic_loss: op=intrinsic_map value=False adjabil() level-drain loss with explicit lose string (slow=FAST, unaware=SEARCHING, warmer=FIRE_RES, cooler=COLD_RES, conductive=SHOCK_RES, uncontrolled=TELEPOR... |
| abil_lose_less | `You feel less %s!` | attrib.c:964 | ctx | all | intrinsic_loss: op=intrinsic_map value=False  |
| eat_quantum_slower | `You seem slower.` | eat.c:1056 | det | all | intrinsic_loss: op=intrinsic prop=FAST value=False  |
| lose_aggravate | `You feel less attractive.` | sit.c:482 | det | all | intrinsic_loss: op=intrinsic prop=AGGRAVATE_MONSTER value=False  |
| lose_cold_res | `You feel cooler.` | sit.c:438 | det | all | intrinsic_loss: op=intrinsic prop=COLD_RES value=False  |
| lose_fast | `You feel slower.` | sit.c:460 | det | all | intrinsic_loss: op=intrinsic prop=FAST value=False  |
| lose_fire_res | `You feel warmer.` | sit.c:408 | det | all | intrinsic_loss: op=intrinsic prop=FIRE_RES value=False attrcurse(): random intrinsic stolen (gremlin AD_CURS at night, disenchanter corpse, throne curse). Silent when the picked intrinsic is not held. |
| lose_invis | `You feel paranoid.` | sit.c:445 | det | all | intrinsic_loss: op=intrinsic prop=INVIS value=False  |
| lose_poison_res | `You feel a little sick!` | sit.c:422 | det | all | intrinsic_loss: op=intrinsic prop=POISON_RES value=False  |
| lose_protection | `You feel vulnerable.` | sit.c:475 | det | all | intrinsic_loss: op=intrinsic prop=PROTECTION value=False  |
| lose_see_invis | `You thought you saw something!` | sit.c:452 | det | n/a | intrinsic_loss: op=intrinsic prop=SEE_INVIS value=False  |
| lose_see_invis_h | `You tawt you taw a puttie tat!` | sit.c:452 | det | n/a | intrinsic_loss: op=intrinsic prop=SEE_INVIS value=False  |
| lose_stealth | `You feel clumsy.` | sit.c:467 | det | all | intrinsic_loss: op=intrinsic prop=STEALTH value=False '.' not '!' (Dex loss is 'You feel clumsy!'). |
| lose_telepathy | `Your senses fail!` | sit.c:431 | det | all | intrinsic_loss: op=intrinsic prop=TELEPAT value=False  |
| lose_teleportitis | `You feel less jumpy.` | sit.c:415 | det | all | intrinsic_loss: op=intrinsic prop=TELEPORT value=False  |
| slow_down | `You slow down.` | mhitu.c:135 | det | all | intrinsic_loss: op=intrinsic prop=FAST value=False u_slow_down(): skeleton/AD_SLOW attack, wand of slow monster at self: intrinsic FAST lost. |
| slow_down_boots | `Your quickness feels less natural.` | mhitu.c:137 | det | all | intrinsic_loss: op=intrinsic prop=FAST value=False  |
| eat_quantum | `Your velocity suddenly seems very uncertain!` | eat.c:1053 | det | all | intrinsic_toggle:  Quantum mechanic: next line says slower (lost intrinsic FAST) or faster (gained). |
| self_invis | `%s %s.` | potion.c:457 | amb | all | invis_gain: op=intrinsic_or_timed prop=INVIS self_invis_message(): potion (blessed = permanent INVIS, else timed), wand of make invisible at self (permanent), stalker corpse (timed). |
| eat_lycanthropy_silent | `You feel feverish.` | mhitu.c:1314 | det | all | lycanthropy: op=lycanthropy value=True Were bite: lycanthropy (u.ulycn). Eating a were corpse gives it SILENTLY (eat.c:1149). |
| purified | `You feel purified.` | were.c:200 | det | all | lycanthropy: op=lycanthropy value=False  |
| unholy_affinity | `Your affinity to %s disappears!` | potion.c:657 | det | all | lycanthropy: op=lycanthropy value=False Holy water cured lycanthropy. |
| eat_poly | `You feel a change coming over you.` | eat.c:1074, trap.c:1477 | det | all | polymorph:  Chameleon corpse / polymorph trap: self-polymorph follows. |
| eat_poly_unchanging | `You feel momentarily different.` | eat.c:1072, trap.c:1471 | det | all | polymorph:  Unchanging blocked polymorph (identifies Unchanging). |
| poly_fail | `You fail to transform!` | polyself.c:400 | det | not 3.4.3 | polymorph:   |
| poly_ish | `You feel rather %s-ish.` | polyself.c:603 | det | all | polymorph:  Polymorphed into own role's quest-guardian-like form? (polymon same species). |
| poly_newform_dies | `Your new form doesn't seem healthy enough to survive.` | polyself.c:358 | det | all | polymorph:   |
| poly_newman | `You feel like a new %s!` | polyself.c:367 | det | all | polymorph: op=newman newman(): same race re-roll: level +-, max HP/Pw, attributes re-rolled (status lines), may change sex. Sickness cured etc. |
| poly_return | `You return to %s form!` | polyself.c:1084 | det | all | polymorph: op=polyform value=None  |
| poly_shudder | `You shudder for a moment.` | decl.c:255 | det | all | polymorph:  Polymorph resisted (no control, low Con). |
| poly_turn_into | `You %s %s!` | polyself.c:658 | det | all | polymorph: op=polyform value=$form polymon(): new form (status line 1 shows '<name> the <Form>' and HD: instead of Xp). 'feel like a new X' = re-polymorph into same species. Sex may change ('fema... |
| rehumanize_old_form | `Your old form was not healthy enough to survive.` | polyself.c:1089 | det | not 3.4.3 | polymorph:   |
| eat_poison_unaffected | `You seem unaffected by the poison.` | eat.c:1657, eat.c:2585 | det | all | proves: op=has_property prop=POISON_RES  |
| level_teleport_control_prompt | `To what level do you want to teleport?` | teleport.c:801 | det | all | proves: op=has_property prop=TELEPORT_CONTROL  |
| monster_spell_weaker_fixed | `You feel momentarily weakened.` | mcastu.c:450 | det | all | proves: op=has_property prop=ANTIMAGIC Weaken spell blocked by magic resistance (mcastu.c:446-450 Antimagic). |
| poly_control_prompt | `Become what kind of monster? [type the name]` | polyself.c:423 | det | all | proves: op=has_property prop=POLYMORPH_CONTROL  |
| proof_acid | `The %s doesn't hurt.` | zap.c:3875 | det | not 3.4.3,3.6.0 | proves: op=has_property prop=ACID_RES  [older: 3.6.0: The acid doesn't hurt.] |
| proof_cold_ray | `You don't feel cold.` | zap.c:3803 | det | all | proves: op=has_property prop=COLD_RES  |
| proof_disint | `You are not disintegrated.` | zap.c:3822 | det | all | proves: op=has_property prop=DISINT_RES  |
| proof_fire_attack | `The fire doesn't feel hot!` | mhitu.c:1063 | det | all | proves: op=has_property prop=FIRE_RES  |
| proof_fire_ray | `You don't feel hot!` | zap.c:3784 | det | all | proves: op=has_property prop=FIRE_RES Fire ray/breath resisted: FIRE_RES held (any source). |
| proof_magic_missile | `The missiles bounce off!` | mcastu.c:319, zap.c:3775 | det | all | proves: op=has_property prop=ANTIMAGIC Magic missile ray/spell resisted: ANTIMAGIC (cloak of MR, Magicbane, gray DSM...). |
| proof_poison | `The poison doesn't seem to affect you.` | attrib.c:295 | det | all | proves: op=has_property prop=POISON_RES  |
| proof_sick_res | `You feel a slight illness.` | mhitu.c:821 | det | all | proves: op=has_property prop=SICK_RES Disease attack resisted: SICK_RES held. |
| proof_sleep_ray | `You don't feel sleepy.` | zap.c:3814 | det | all | proves: op=has_property prop=SLEEP_RES  |
| proof_sleep_self | `You don't feel sleepy!` | zap.c:2423 | det | all | proves: op=has_property prop=SLEEP_RES  |
| teleport_control_prompt | `Where do %s want to be teleported?` | teleport.c:519 | det | not 3.4.3,3.6.0,3.6.1 | proves: op=has_property prop=TELEPORT_CONTROL Teleport with control (not stunned) -> TELEPORT_CONTROL held (wizard mode excepted). [older: 3.4.3: To what position do you%s want to be teleported?; 3.6.0: To what position do %s want to be teleported?] |
| see_invis_potion | `You can see through yourself, but you are visible!` | potion.c:786 | amb | all | see_invis_gain:  See invisible potion while invisible: blessed = permanent SEE_INVIS, else timed. Without invisibility the potion is silent except the fruit-juice taste line. |
| amulet_change | `You are suddenly very %s!` | do_wear.c:759, eat.c:2049 | det | all | sex_change: op=sex value=$sex Amulet of change: amulet used up (do_wear.c:766 'The amulet disintegrates!'), sex flips. |
| amulet_change_fail | `You don't feel like yourself.` | do_wear.c:765 | det | all | sex_change:   |
| sick_better | `You feel somewhat better.` | potion.c:145 | det | all | status_change:   |
| amulet_strangle | `It constricts your throat!` | do_wear.c:779 | det | all | status_gain: op=status status=strangled value=True otyp=amulet of strangulation  |
| blind_start | `A cloud of darkness falls upon you.` | potion.c:292 | det | all | status_gain: op=status status=blind value=True  |
| deaf_start | `You are unable to hear anything.` | potion.c:439 | det | not 3.4.3 | status_gain: op=status status=deaf value=True  |
| eat_hallu_corpse | `Oh wow!  Great stuff!` | eat.c:1109 | det | all | status_gain: op=status status=hallucination value=True  |
| eat_mimic | `You can't resist the temptation to mimic %s.` | eat.c:1028 | det | all | status_gain:   |
| eat_sick | `You feel %ssick.` | eat.c:1661 | det | all | status_gain:  Tainted corpse: food poisoning (FoodPois on status line). |
| hallu_start | `Oh wow!  Everything %s so cosmic!` | potion.c:367 | det | all | status_gain: op=status status=hallucination value=True  |
| levitate_lighter | `It feels as though you've lost some weight.` | trap.c:2877 | det | all | status_gain:  Levitation start while unable to rise (trapped/stuck). |
| levitate_start | `You start to float in the air!` | trap.c:2891 | det | all | status_gain: op=status status=levitation value=True  |
| sick_deathly | `You feel deathly sick.` | potion.c:131 | det | all | status_gain: op=status status=sick value=True  |
| sick_worse | `You feel %s worse.` | potion.c:135 | det | all | status_gain:   |
| sliming | `%s` | timeout.c:304 | det | n/a | status_gain: op=status status=slimed value=True  |
| stoning | `%s` | timeout.c:103 | det | n/a | status_gain: op=status status=stoned value=True Delayed stoning countdown (status 'Stone'). |
| strangling | `%s` | timeout.c:244 | det | n/a | status_gain: op=status status=strangled value=True  |
| unihorn_cursed | `You suddenly feel %s.` | apply.c:1931 | det | all | status_gain:   |
| vomiting | `You %s` | timeout.c:163 | det | n/a | status_gain:   |
| amulet_strangle_off | `You can breathe more easily!` | do_wear.c:834 | det | all | status_loss: op=status status=strangled value=False  |
| amulet_strangle_off2 | `Your %s is no longer constricted!` | do_wear.c:832 | det | not 3.4.3 | status_loss: op=status status=strangled value=False  |
| blind_end | `You can see again.` | do_wear.c:1193, potion.c:269 | det | all | status_loss: op=status status=blind value=False  |
| conf_end | `You feel less %s now.` | potion.c:72 | det | all | status_loss: op=status status=confusion value=False  |
| deaf_end | `You can hear again.` | potion.c:439 | det | not 3.4.3 | status_loss: op=status status=deaf value=False  |
| eat_acid_cure | `You have a very bad case of stomach acid.` | eat.c:1646 | det | all | status_loss:   |
| hallu_end | `Everything %s SO boring now.` | potion.c:366 | det | all | status_loss: op=status status=hallucination value=False  |
| land | `You land.` | timeout.c:666 | det | not 3.4.3,3.6.0,3.6.1 | status_loss:   [older: 3.4.3: You flounder.; 3.6.0: You flounder.] |
| legs_better | `Your %s %s better.` | do.c:2008 | det | not 3.4.3 | status_loss:  Wounded legs healed (hidden status). [older: 3.4.3: Your %s feel somewhat better.] |
| levitate_heavier | `You feel heavier.` | trap.c:3018 | det | all | status_loss:   |
| levitate_stop | `You float gently to the %s.` | trap.c:3045 | det | all | status_loss: op=status status=levitation value=False  |
| pray_fix_sick | `You feel in good health again.` | pray.c:518 | det | all | status_loss: op=status status=sick value=False  |
| sick_cured | `You feel cured.  What a relief!` | potion.c:149 | det | not 3.4.3 | status_loss: op=status status=sick value=False  |
| sick_cured_poly | `You no longer feel sick.` | polyself.c:682 | det | all | status_loss:   |
| sick_cured_spell | `You are no longer ill.` | spell.c:1178 | det | all | status_loss: op=status status=sick value=False  |
| slime_gone | `The slime disappears%s` | spell.c:1180, pray.c:348 | det | all | status_loss: op=status status=slimed value=False  |
| stoning_cured | `You feel limber!` | eat.c:753 | det | all | status_loss: op=status status=stoned value=False  |
| stoning_cured2 | `You feel more limber.` | pray.c:345 | det | all | status_loss: op=status status=stoned value=False  |
| stun_end | `You feel %s now.` | potion.c:92 | det | all | status_loss: op=status status=stun value=False  |
| unihorn_fix | `This makes you feel %s!` | apply.c:2078 | det | all | status_loss:  Unicorn horn fixed attributes ('better'/'great'). |
| vomit_cured | `You feel much less nauseated now.` | potion.c:239 | det | all | status_loss:   |
| speed_potion | `You are suddenly moving %sfaster.` | potion.c:945 | det | all | timed_gain: op=timed prop=FAST value=True Potion/spell of speed: TEMPORARY very fast (no intrinsic in 3.6). 'much' = was not Fast. |
| speed_potion_legs | `Your %s get new energy.` | potion.c:947 | det | all | timed_gain:   |
| invis_timeout | `You are no longer invisible.` | timeout.c:627 | det | all | timed_loss: op=timed prop=INVIS value=False  |
| invis_timeout2 | `You can no longer see through yourself.` | timeout.c:627 | det | all | timed_loss: op=timed prop=INVIS value=False  |
| passes_walls_end | `You feel hemmed in again.` | timeout.c:684 | det | not 3.4.3,3.6.0 | timed_loss:   |
| speed_timeout | `You feel yourself slowing down%s.` | timeout.c:595 | det | all | timed_loss: op=timed prop=FAST value=False Timed speed (potion/spell of speed) ran out; " a bit" when intrinsic speed remains. |
| warning_timeout | `You are no longer warned about %s.` | timeout.c:675 | det | not 3.4.3,3.6.0,3.6.1 | timed_loss:   |

### sync (35 entries)

| id | message | src | det | versions | effect / note |
|---|---|---|---|---|---|
| ctrlx_background | `Background:` | cmd.c:1846 | det | not 3.4.3 | attributes_window:  ^X window (3.6.x): role/race/align/deity, HP/Pw/AC/gold, attributes, status lines. |
| loot_prompt | `Do what with %s?` | pickup.c:2645 | det | not 3.4.3 | container:   |
| contents_of | `Contents of %s:` | end.c:1661 | det | all | container_listing:  Container listing (also a dumplog section). |
| discoveries_row | `%s %s` | o_init.c:462, o_init.c:644 | det | all | discoveries:  '\' window rows under class headings: '* ' = pre-discovered (role knowledge). name includes 'called X' for user-named types; descr = unidentified appearance. Gi... |
| discoveries_title | `Discoveries` | o_init.c:429 | det | all | discoveries:   |
| dumplog_section | `Inventory:` | end.c:771 | det | not 3.4.3,3.6.0 | dumplog:  NAO dumplog sections (3.6.x). 'Inventory:' at death is fully identified (DYWYPI). |
| enl_header | `%s Attributes:` | cmd.c:enlightenment | det | all | enlightenment:  Enlightenment window (potion/wand/fountain/throne/^X in wizard mode) or dumplog 'Final Attributes:'. Lines below map to properties via catalog_meta.enlightenmen... |
| enl_line | `You are %s.` | cmd.c:1625 | det | n/a | enlightenment_line: op=enlightenment enl_msg(): present tense in-game, past tense in the dumplog. A wizard/explore-mode suffix ' because of <item>' / ' (from <source>)' names the source. |
| here_one | `You %s here %s.` | invent.c:3518 | det | all | floor:  Single floor object (not inventory). |
| things_here | `Things that are here:` | invent.c:3531 | det | n/a | floor:  Floor listing window (not inventory). |
| dywypi | `Do you want your possessions identified?` | end.c:806 | det | all | game_end:  End-of-game disclosure; 'y' to possessions shows the fully identified final inventory (same content as the dumplog Inventory section). |
| not_carrying | `Not carrying anything.` | invent.c:2615 | det | n/a | inv_empty: op=inventory_empty  |
| you_arent_carrying | `You aren't carrying anything.` | invent.c:3147 | det | all | inv_empty:   |
| menu_class_header | `%s` | invent.c:3924 | det | n/a | inv_menu_header:  Class heading in inventory menus/dumplog (gem class reads 'Gems/Stones'). |
| menu_row | `%c - %s` | invent.c:2488 | det | n/a | inv_menu_row: op=slot_set Row of i / I<class> / pickup/drop/loot menus (tty: 'x - item', '+' selected, '#' count-selected; curses menus and the curses perm_invent side window: 'x) item')... |
| menu_row_cost | `%c - %-45s %6ld %s` | invent.c:2481 | det | all | inv_menu_row:  Iu (unpaid) / Ix (used-up) listing with price. |
| menu_page | `(%d of %d)` | ../win/tty/wintty.c:2008 | det | n/a | menu_footer:   |
| drop_menu | `What would you like to drop?` | do.c:888 | det | all | menu_title:  D menu; each dropped item then gets 'You drop X.' |
| pickup_menu | `Pick up what?` | pickup.c:584 | det | all | menu_title:  Menu; rows 'x - item' with '+' or '#' marking selections; results printed as inv_line. |
| put_in_menu | `Put in what?` | pickup.c:2808, pickup.c:2850 | det | n/a | menu_title:   |
| take_out_menu | `Take out what?` | pickup.c:2808, pickup.c:2850 | det | n/a | menu_title:   |
| floor_item_prompt | `There %s %s here; %s %s?` | eat.c:3165 | det | all | select_floor:  Floor object offered before the inventory prompt; 'y' means the floor item is used (no inventory change). |
| count_prompt | `Count: %d` | cmd.c:5765 | det | all | select_item:  Number typed before a letter: split count (drop/throw/quiver). |
| getobj_none | `You don't have anything %sto %s.` | invent.c:1643 | det | all | select_item:  No eligible inventory for this verb (negative evidence). |
| getobj_prompt | `What do you want to %s? [%s or ?*]` | invent.c:1654, invent.c:1670 | det | all | select_item: op=select getobj(): tty echoes the answer key after the prompt ('... [abc or ?*] b'). answer is the inventory letter acted on (or '-' hands/nothing, ESC = cancelled, '?'/... |
| enhance_row | ` %s %-*s [%s]` | weapon.c:1258 | det | all | skills:  #enhance menu rows: letter = can advance now, '*' = could with more XP/slots, '#' = maxed. |
| spell_menu_header | `%-20s     Level %-12s Fail Retention` | spell.c:1655 | det | not 3.4.3 | spells:  '+' menu header (Retention column 3.6.0+; 3.4.3 has 'Name Level Category Fail'). [older: 3.4.3: %-20s     Level  %-12s Fail] |
| spell_menu_row | `%-20s  %2d   %-12s %3d%% %9s` | spell.c:1657 | det | not 3.4.3 | spells: op=spell_set  [older: 3.4.3: %-20s  %2d%s   %-12s %3d%%] |
| botl1 | `%s the %s  St:%s Dx:%-1d Co:%-1d In:%-1d Wi:%-1d Ch:%-1d  %s` | botl.c:82 | det | n/a | status_line1: op=status1 Bottom-2 row (tty) or first row of the curses status box ('[Name the Title   ]  St:..', borders stripped). St 18/xx and 18/** are exceptional strength (19+ show... |
| botl2 | `Dlvl:%-2d $:%-2ld HP:%d(%d) Pw:%d(%d) AC:%-2d Xp:%d/%-1ld T:%ld` | botl.c:136, botl.c:143, botl.c:403 | det | n/a | status_line2: op=status2 Bottom row. Gold glyph may be '$' or the gold symbol ('*' with some symsets); tty shows Xp:L/pts with showexp and Exp:L without, curses shows Xp:L/pts or Xp:L; ... |
| not_using_tools | `You are not using any tools.` | invent.c:3854 | det | all | worn_none:   |
| not_wearing_amulet | `You are not wearing an amulet.` | invent.c:2044, invent.c:3823 | det | all | worn_none: op=worn_none slot=amulet  |
| not_wearing_anything | `You are not wearing or wielding anything.` | invent.c:3874 | det | all | worn_none: op=worn_none slot=all  |
| not_wearing_armor | `You are not wearing any armor.` | invent.c:3745 | det | all | worn_none: op=worn_none slot=armor  |
| not_wearing_rings | `You are not wearing any rings.` | invent.c:3803 | det | all | worn_none: op=worn_none slot=rings  |

