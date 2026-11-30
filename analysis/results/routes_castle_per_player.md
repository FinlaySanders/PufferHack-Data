# Where the kit at castle came from

4,705 states. 8,091 tracked games, tracker 1f91399; each player counts once (shares and medians weighted by 1 / that player's states).

How each item was obtained is inferred from the hero's state at the step it first appears (routes.py); validation.md measures it against the messages.

## Weapon: by route

| route | % |
|---|---|
| altar gift | 40 |
| fountain dip | 24 |
| found | 18 |
| wish | 6 |
| starting kit | 4 |
| none yet | 3 |
| the quest | 2 |
| crowning | 2 |
| held when the recording starts | 1 |

## Weapon: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| Excalibur | fountain dip | 24 | 4964 |
| Magicbane | altar gift | 18 | 10748 |
| pick-axe | found | 7 | 3268 |
| Mjollnir | altar gift | 6 | 11952 |
| none yet |  | 3 |  |
| Grayswandir | wish | 3 | 13857 |
| Stormbringer | altar gift | 3 | 15888 |
| Grayswandir | altar gift | 3 | 16372 |
| Cleaver | altar gift | 2 | 9849 |
| Frost Brand | altar gift | 2 | 20357 |
| Vorpal Blade | altar gift | 2 | 15700 |
| Magicbane | found | 2 | 11821 |

## Magic resistance: by route

| route | % |
|---|---|
| wish | 27 |
| none yet | 22 |
| found | 17 |
| starting kit | 10 |
| altar gift | 9 |
| the quest | 7 |
| dragon scales enchanted | 6 |
| held when the recording starts | 1 |
| intrinsic | 1 |

## Magic resistance: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| none yet |  | 22 |  |
| gray dragon scale mail | wish | 22 | 9480 |
| cloak of magic resistance | found | 13 | 7608 |
| cloak of magic resistance | starting kit | 10 | 1 |
| Magicbane | altar gift | 8 | 9689 |
| gray dragon scale mail | dragon scales enchanted | 6 | 26824 |
| gray dragon scale mail | found | 3 | 17669 |
| cloak of magic resistance | wish | 3 | 11231 |
| The Eye of the Aethiopica | the quest | 2 | 35425 |
| The Platinum Yendorian Express Card | the quest | 2 | 34024 |
| The Magic Mirror of Merlin | the quest | 1 | 28281 |
| Magicbane | found | 1 | 11695 |

## Reflection: by route

| route | % |
|---|---|
| wish | 26 |
| found | 26 |
| Sokoban prize | 22 |
| none yet | 16 |
| dragon scales enchanted | 6 |
| Medusa's island | 3 |
| the quest | 1 |

## Reflection: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| silver dragon scale mail | wish | 23 | 7686 |
| amulet of reflection | Sokoban prize | 22 | 12182 |
| amulet of reflection | found | 17 | 12306 |
| none yet |  | 16 |  |
| silver dragon scale mail | dragon scales enchanted | 6 | 27332 |
| shield of reflection | found | 4 | 16936 |
| silver dragon scale mail | found | 3 | 9294 |
| shield of reflection | Medusa's island | 2 | 26273 |
| amulet of reflection | wish | 2 | 12140 |
| shield of reflection | wish | 2 | 10196 |
| silver dragon scales | found | 1 | 22946 |
| amulet of reflection | the quest | 1 | 28702 |

## By role

| role | states | weapon | magic resistance | reflection |
|---|---|---|---|---|
| Wiz | 892 | Magicbane (altar gift) 69%, pick-axe (found) 8% | cloak of magic resistance (starting kit) 46%, Magicbane (altar gift) 30% | silver dragon scale mail (wish) 45%, amulet of reflection (Sokoban prize) 15% |
| Val | 719 | Excalibur (fountain dip) 64%, Mjollnir (altar gift) 19% | none yet 34%, gray dragon scale mail (wish) 33% | amulet of reflection (Sokoban prize) 27%, none yet 23% |
| Tou | 344 | Magicbane (altar gift) 15%, Vorpal Blade (altar gift) 10% | The Platinum Yendorian Express Card (the quest) 23%, gray dragon scale mail (wish) 20% | silver dragon scale mail (wish) 25%, amulet of reflection (Sokoban prize) 19% |
| Bar | 343 | Cleaver (altar gift) 34%, pick-axe (found) 8% | none yet 33%, gray dragon scale mail (wish) 29% | amulet of reflection (Sokoban prize) 26%, amulet of reflection (found) 20% |
| Pri | 331 | Stormbringer (altar gift) 11%, Excalibur (fountain dip) 11% | gray dragon scale mail (wish) 29%, none yet 21% | amulet of reflection (Sokoban prize) 28%, amulet of reflection (found) 19% |
| Sam | 295 | Excalibur (fountain dip) 59%, Snickersnee (altar gift) 10% | none yet 33%, gray dragon scale mail (wish) 28% | amulet of reflection (Sokoban prize) 24%, amulet of reflection (found) 20% |
| Arc | 295 | Grayswandir (altar gift) 18%, Excalibur (fountain dip) 17% | gray dragon scale mail (wish) 22%, cloak of magic resistance (found) 22% | amulet of reflection (found) 20%, silver dragon scale mail (wish) 19% |
| Hea | 279 | The Staff of Aesculapius (the quest) 22%, Magicbane (altar gift) 14% | none yet 22%, gray dragon scale mail (wish) 20% | silver dragon scale mail (wish) 23%, amulet of reflection (found) 20% |
| Kni | 258 | Excalibur (fountain dip) 66%, Grayswandir (altar gift) 11% | gray dragon scale mail (wish) 24%, none yet 23% | silver dragon scale mail (wish) 24%, amulet of reflection (Sokoban prize) 23% |
| Rog | 255 | Stormbringer (altar gift) 30%, pick-axe (found) 7% | none yet 31%, gray dragon scale mail (wish) 28% | amulet of reflection (Sokoban prize) 27%, none yet 20% |
| Ran | 240 | Stormbringer (altar gift) 20%, pick-axe (found) 6% | gray dragon scale mail (wish) 30%, cloak of magic resistance (found) 24% | amulet of reflection (Sokoban prize) 20%, amulet of reflection (found) 17% |
| Mon | 232 | none yet 47%, Excalibur (fountain dip) 10% | none yet 34%, cloak of magic resistance (found) 11% | amulet of reflection (Sokoban prize) 30%, none yet 22% |
| Cav | 222 | The Sceptre of Might (the quest) 20%, Excalibur (fountain dip) 15% | gray dragon scale mail (wish) 36%, none yet 26% | none yet 23%, amulet of reflection (Sokoban prize) 19% |

