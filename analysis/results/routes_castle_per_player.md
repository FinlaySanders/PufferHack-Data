# Where the kit at castle came from

4,701 states. 8,090 tracked games, tracker e77cc14; each player counts once (shares and medians weighted by 1 / that player's states).

How each item was obtained is inferred from the hero's state at the step it first appears (routes.py); validation.md measures it against the messages.

## Weapon: by route

| route | % |
|---|---|
| altar gift | 39 |
| fountain dip | 24 |
| found | 18 |
| wish | 6 |
| starting kit | 3 |
| none yet | 3 |
| the quest | 2 |
| crowning | 2 |
| held when the recording starts | 2 |

## Weapon: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| Excalibur | fountain dip | 24 | 5044 |
| Magicbane | altar gift | 18 | 10795 |
| pick-axe | found | 8 | 3340 |
| Mjollnir | altar gift | 6 | 11952 |
| none yet |  | 3 |  |
| Grayswandir | wish | 3 | 13857 |
| Stormbringer | altar gift | 3 | 17708 |
| Grayswandir | altar gift | 3 | 16372 |
| Cleaver | altar gift | 2 | 9849 |
| Frost Brand | altar gift | 2 | 21710 |
| Magicbane | found | 2 | 11821 |
| Vorpal Blade | altar gift | 2 | 15700 |

## Magic resistance: by route

| route | % |
|---|---|
| wish | 27 |
| none yet | 22 |
| found | 18 |
| starting kit | 10 |
| altar gift | 9 |
| the quest | 7 |
| dragon scales enchanted | 6 |
| held when the recording starts | 2 |
| intrinsic | 1 |

## Magic resistance: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| none yet |  | 22 |  |
| gray dragon scale mail | wish | 21 | 9480 |
| cloak of magic resistance | found | 13 | 7647 |
| cloak of magic resistance | starting kit | 10 | 1 |
| Magicbane | altar gift | 8 | 9767 |
| gray dragon scale mail | dragon scales enchanted | 6 | 26627 |
| gray dragon scale mail | found | 3 | 20451 |
| cloak of magic resistance | wish | 3 | 11231 |
| The Platinum Yendorian Express Card | the quest | 2 | 34024 |
| The Eye of the Aethiopica | the quest | 2 | 35244 |
| The Magic Mirror of Merlin | the quest | 1 | 28903 |
| Magicbane | found | 1 | 11983 |

## Reflection: by route

| route | % |
|---|---|
| wish | 26 |
| found | 26 |
| Sokoban prize | 21 |
| none yet | 16 |
| dragon scales enchanted | 6 |
| Medusa's island | 2 |
| the quest | 1 |
| held when the recording starts | 1 |

## Reflection: the commonest items

| item | route | % | median turn obtained |
|---|---|---|---|
| silver dragon scale mail | wish | 22 | 7973 |
| amulet of reflection | Sokoban prize | 21 | 12147 |
| amulet of reflection | found | 17 | 12306 |
| none yet |  | 16 |  |
| silver dragon scale mail | dragon scales enchanted | 6 | 27332 |
| shield of reflection | found | 4 | 18618 |
| silver dragon scale mail | found | 3 | 11638 |
| shield of reflection | Medusa's island | 2 | 26546 |
| amulet of reflection | wish | 2 | 12140 |
| shield of reflection | wish | 2 | 10196 |
| silver dragon scales | found | 1 | 22946 |
| amulet of reflection | the quest | 1 | 28702 |

## By role

| role | states | weapon | magic resistance | reflection |
|---|---|---|---|---|
| Wiz | 889 | Magicbane (altar gift) 68%, pick-axe (found) 7% | cloak of magic resistance (starting kit) 45%, Magicbane (altar gift) 30% | silver dragon scale mail (wish) 45%, amulet of reflection (Sokoban prize) 15% |
| Val | 721 | Excalibur (fountain dip) 64%, Mjollnir (altar gift) 19% | none yet 34%, gray dragon scale mail (wish) 33% | amulet of reflection (Sokoban prize) 27%, none yet 23% |
| Tou | 344 | Magicbane (altar gift) 15%, Vorpal Blade (altar gift) 10% | The Platinum Yendorian Express Card (the quest) 23%, gray dragon scale mail (wish) 18% | silver dragon scale mail (wish) 25%, amulet of reflection (Sokoban prize) 19% |
| Bar | 343 | Cleaver (altar gift) 33%, pick-axe (found) 8% | none yet 33%, gray dragon scale mail (wish) 28% | amulet of reflection (Sokoban prize) 25%, amulet of reflection (found) 20% |
| Pri | 332 | Stormbringer (altar gift) 11%, Excalibur (fountain dip) 11% | gray dragon scale mail (wish) 28%, none yet 21% | amulet of reflection (Sokoban prize) 28%, amulet of reflection (found) 19% |
| Sam | 295 | Excalibur (fountain dip) 58%, Snickersnee (altar gift) 10% | none yet 33%, gray dragon scale mail (wish) 28% | amulet of reflection (Sokoban prize) 24%, silver dragon scale mail (wish) 19% |
| Arc | 294 | Grayswandir (altar gift) 18%, Excalibur (fountain dip) 17% | cloak of magic resistance (found) 22%, gray dragon scale mail (wish) 21% | amulet of reflection (found) 20%, silver dragon scale mail (wish) 19% |
| Hea | 279 | The Staff of Aesculapius (the quest) 22%, Magicbane (altar gift) 13% | none yet 21%, gray dragon scale mail (wish) 19% | silver dragon scale mail (wish) 23%, amulet of reflection (found) 19% |
| Kni | 258 | Excalibur (fountain dip) 65%, Grayswandir (altar gift) 11% | gray dragon scale mail (wish) 24%, none yet 22% | amulet of reflection (Sokoban prize) 23%, silver dragon scale mail (wish) 23% |
| Rog | 254 | Stormbringer (altar gift) 29%, pick-axe (found) 7% | none yet 31%, gray dragon scale mail (wish) 28% | amulet of reflection (Sokoban prize) 27%, none yet 20% |
| Ran | 238 | Stormbringer (altar gift) 20%, pick-axe (found) 6% | gray dragon scale mail (wish) 31%, cloak of magic resistance (found) 23% | amulet of reflection (Sokoban prize) 19%, amulet of reflection (found) 17% |
| Mon | 232 | none yet 47%, Excalibur (fountain dip) 10% | none yet 34%, cloak of magic resistance (found) 11% | amulet of reflection (Sokoban prize) 30%, none yet 22% |
| Cav | 222 | The Sceptre of Might (the quest) 20%, Excalibur (fountain dip) 15% | gray dragon scale mail (wish) 35%, none yet 26% | none yet 22%, amulet of reflection (Sokoban prize) 19% |

