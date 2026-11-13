# Catalogue spec, part 5: full-state displays (sync points) and prompts that
# carry the selected inventory letter. These are window/menu lines or
# top-line prompts rather than ordinary messages.
from spec_common import E as _E


def E(*a, **k):
    k.setdefault("scope", "window")
    return _E(*a, **k)

GETOBJ_VERBS = {
    "eat": "eat", "drink": "quaff", "read": "read", "zap": "zap", "wear": "wear",
    "take off": "takeoff", "put on": "puton", "remove": "remove", "wield": "wield",
    "ready": "quiver", "throw": "throw", "use or apply": "apply", "rub": "rub",
    "dip": "dip", "write with": "engrave", "write on": "write", "charge": "charge",
    "invoke": "invoke", "name": "name", "call": "call", "adjust": "adjust",
    "drop": "drop", "sacrifice": "offer", "open": "open_tin", "grease": "grease",
    "tip": "tip", "stash": "stash", "untrap with": "untrap", "identify": "identify",
    "force": "force", "feed": "feed",
}

ENTRIES = [
    # ---------------- prompts carrying the selected letter -------------------
    E("getobj_prompt", "sync", "select_item", "What do you want to %s? [%s or ?*]",
      fields=["verb", "letters"], det="det", src=["invent.c:1654", "invent.c:1670"],
      regex=r"^What do you want to (?P<verb>.+?)\? \[(?P<letters>[^\]]*?)(?: or \?\*)?\](?: (?P<answer>\S))?$",
      note="getobj(): tty echoes the answer key after the prompt ('... [abc or ?*] b'). answer is "
           "the inventory letter acted on (or '-' hands/nothing, ESC = cancelled, '?'/'*' opens a "
           "menu whose highlighted row gives the letter). letters lists the legal candidates, which "
           "also tells the tracker which slots currently hold eligible objects. Verbs map to "
           "actions via catalog_meta.getobj_verbs; 'dip %s into' / 'rub on the stone' are "
           "composed.", effect={"op": "select", "verb": "$verb", "letter": "$answer"}),
    E("getobj_none", "sync", "select_item", "You don't have anything %sto %s.", fields=["else", "verb"],
      det="det", src=["invent.c:1643"], note="No eligible inventory for this verb (negative evidence)."),
    E("floor_item_prompt", "sync", "select_floor", "There %s %s here; %s %s?", fields=["is", "item", "verb", "pron"],
      det="det", src=["eat.c:3165"],
      regex=r"^There (?:is|are) (?P<item>.+?) here; (?P<verb>eat|sacrifice|feed|loot|tip) (?:it|one|them)\? \[ynq\] \((?:y|n)\)(?: (?P<answer>[ynq]))?$",
      note="Floor object offered before the inventory prompt; 'y' means the floor item is used "
           "(no inventory change)."),
    E("count_prompt", "sync", "select_item", "Count: %d", fields=["n"], det="det", src=["cmd.c:5765"],
      regex=r"^Count: (?P<n>\d+)$", note="Number typed before a letter: split count (drop/throw/quiver)."),
    E("pickup_menu", "sync", "menu_title", "Pick up what?", det="det", src=["pickup.c:584"],
      note="Menu; rows 'x - item' with '+' or '#' marking selections; results printed as inv_line."),
    E("drop_menu", "sync", "menu_title", "What would you like to drop?", det="det", src=["do.c:888"],
      note="D menu; each dropped item then gets 'You drop X.'"),
    E("take_out_menu", "sync", "menu_title", "Take out what?", det="det", src=["pickup.c:2808", "pickup.c:2850"],
      regex=r"^Take out what(?: type of objects)?\?$"),
    E("put_in_menu", "sync", "menu_title", "Put in what?", det="det", src=["pickup.c:2808", "pickup.c:2850"],
      regex=r"^Put in what(?: type of objects)?\?$"),
    E("loot_prompt", "sync", "container", "Do what with %s?", fields=["container"], det="det",
      src=["pickup.c:2645"], regex=r"^(?:Do what with (?P<container>.+?)\?|(?P<container2>.+?) is empty\.  Do what with it\?) \[.*\]"),

    # ---------------- inventory windows --------------------------------------
    E("menu_row", "sync", "inv_menu_row", "%c - %s", fields=["letter", "item"], det="det",
      src=["invent.c:2488"],
      regex=r"^(?P<letter>[a-zA-Z$#])(?: (?P<mark>[-+#]) |\) )(?P<item>.+?[^.])$",
      note="Row of i / I<class> / pickup/drop/loot menus (tty: 'x - item', '+' selected, '#' "
           "count-selected; curses menus and the curses perm_invent side window: 'x) item'). In an 'i' display every row is an authoritative slot := item; slots "
           "absent from a COMPLETE i listing are empty. Rows are laid out in a right-side window "
           "or full-screen; page footer '(1 of 2)' means more rows follow.",
      effect={"op": "slot_set"}),
    E("menu_row_cost", "sync", "inv_menu_row", "%c - %-45s %6ld %s", fields=["letter", "item", "cost", "currency"],
      det="det", src=["invent.c:2480"],
      regex=r"^(?P<letter>[a-zA-Z$#*]) - (?P<item>.+?)\s+(?P<cost>\d+) (?P<currency>zorkmids?)$",
      note="Iu (unpaid) / Ix (used-up) listing with price."),
    E("menu_class_header", "sync", "inv_menu_header", "%s", fields=["cls"], det="det",
      src=["invent.c:3924"],
      regex=r"^(?P<cls>Coins|Amulets|Weapons|Armor|Comestibles|Tools|Scrolls|Spellbooks|Potions|Rings|Wands|Gems/Stones|Boulders/Statues|Iron Balls|Chains|Venoms)(?: \(.*\))?$",
      note="Class heading in inventory menus/dumplog (gem class reads 'Gems/Stones')."),
    E("menu_page", "sync", "menu_footer", "(%d of %d)", fields=["page", "pages"], det="det",
      src=["../win/tty/wintty.c:2008"], regex=r"^\((?:(?P<page>\d+) of (?P<pages>\d+)|end)\)\s*$"),
    E("not_carrying", "sync", "inv_empty", "Not carrying anything.", det="det", src=["invent.c:2615"],
      regex=r"^Not carrying anything\.?$", effect={"op": "inventory_empty"}),
    E("you_arent_carrying", "sync", "inv_empty", "You aren't carrying anything.", det="det"),
    E("not_wearing_armor", "sync", "worn_none", "You are not wearing any armor.", det="det",
      effect={"op": "worn_none", "slot": "armor"}),
    E("not_wearing_rings", "sync", "worn_none", "You are not wearing any rings.", det="det",
      effect={"op": "worn_none", "slot": "rings"}),
    E("not_wearing_amulet", "sync", "worn_none", "You are not wearing an amulet.", det="det",
      effect={"op": "worn_none", "slot": "amulet"}),
    E("not_using_tools", "sync", "worn_none", "You are not using any tools.", det="det"),
    E("not_wearing_anything", "sync", "worn_none", "You are not wearing or wielding anything.", det="det",
      effect={"op": "worn_none", "slot": "all"}),
    E("here_one", "sync", "floor", "You %s here %s.", fields=["see", "item"], det="det",
      src=["invent.c:3518"], note="Single floor object (not inventory)."),
    E("things_here", "sync", "floor", "Things that are here:", det="det", src=["invent.c:3531"],
      regex=r"^(?:Other things|Things) that (?:are|you feel) here:$",
      note="Floor listing window (not inventory)."),
    E("contents_of", "sync", "container_listing", "Contents of %s:", fields=["container"], det="det",
      src=["invent.c:4397", "end.c:1665"], regex=r"^Contents of (?P<container>.+):$",
      note="Container listing (also a dumplog section)."),

    # ---------------- status lines --------------------------------------------
    E("botl1", "sync", "status_line1", "%s the %s  St:%s Dx:%-1d Co:%-1d In:%-1d Wi:%-1d Ch:%-1d  %s",
      fields=["name", "title", "St", "Dx", "Co", "In", "Wi", "Ch", "align"], det="det", src=["botl.c:82"],
      regex=r"^\[?(?P<name>.+?) the (?P<title>.+?)\s*\]?\s+St:(?P<St>\d+(?:/(?:\d\d|\*\*))?)\s+Dx:(?P<Dx>\d+)\s+Co:(?P<Co>\d+)\s+In:(?P<In>\d+)\s+Wi:(?P<Wi>\d+)\s+Ch:(?P<Ch>\d+)\s+(?P<align>Lawful|Neutral|Chaotic|Unaligned)(?:\s+(?:S:)?(?P<score>\d+))?\s*$",
      note="Bottom-2 row (tty) or first row of the curses status box ('[Name the Title   ]  St:..', "
           "borders stripped). St 18/xx and 18/** are exceptional strength (19+ shown plainly). Title "
           "is the rank title, or the capitalised monster name while polymorphed. 3.6.2+ tty may "
           "squeeze spaces when the line is too long.",
      effect={"op": "status1"}),
    E("botl2", "sync", "status_line2", "Dlvl:%-2d $:%-2ld HP:%d(%d) Pw:%d(%d) AC:%-2d Xp:%d/%-1ld T:%ld",
      fields=["dlvl"], det="det", src=["botl.c:136", "botl.c:143", "botl.c:403"],
      regex=r"^(?P<where>Dlvl:\s*(?P<dlvl>\d+)|Home (?P<home>\d+)|Fort Ludios|End Game|Astral Plane|Astral|Earth|Air|Fire|Water|Plane of \w+|[A-Za-z' ]+?)\s+(?:\$|\S):(?P<gold>\d+)\s+HP:(?P<hp>-?\d+)\((?P<hpmax>\d+)\)\s+Pw:(?P<pw>-?\d+)\((?P<pwmax>\d+)\)\s+AC:(?P<ac>-?\d+)\s+(?:Xp:(?P<xl>\d+)(?:/(?P<exp>\d+))?|Exp:(?P<xl2>\d+)|HD:(?P<hd>\d+))(?:\s+T:(?P<turn>\d+))?(?P<conds>(?:\s+[A-Z][A-Za-z]+)*)\s*$",
      note="Bottom row. Gold glyph may be '$' or the gold symbol ('*' with some symsets); tty "
           "shows Xp:L/pts with showexp and Exp:L without, curses shows Xp:L/pts or Xp:L; HD:n "
           "while polymorphed; curses separates fields by two spaces; T: with the time option. conds = hunger "
           "(Satiated/Hungry/Weak/Fainting/Fainted), encumbrance (Burdened..Overloaded or "
           "abbreviations) and conditions (Stone Slime Strngl FoodPois TermIll Blind Deaf Stun "
           "Conf Hallu Lev Fly Ride, with 3.6.2+ abbreviations, see catalog_meta.status_tokens).",
      effect={"op": "status2"}),

    # ---------------- enlightenment / ^X / dumplog -----------------------------
    E("enl_header", "sync", "enlightenment", "%s Attributes:", fields=["when"], det="det",
      src=["cmd.c:enlightenment"], regex=r"^(?P<when>Current|Final) Attributes:$",
      note="Enlightenment window (potion/wand/fountain/throne/^X in wizard mode) or dumplog "
           "'Final Attributes:'. Lines below map to properties via catalog_meta.enlightenment."),
    E("enl_line", "sync", "enlightenment_line", "You are %s.", fields=["attr"], det="det",
      src=["cmd.c:1625"],
      regex=r"^\s*(?P<subj>You|Your [a-z ]+|Bad luck|Good luck|[A-Z][a-z]+) (?P<verb>are|were|have|had|can|could|do|did|will|would|aggravate|aggravated|cause|caused|regenerate|regenerated|resist|resisted|see|saw|fall|fell|fumble|fumbled|hunger|hungered|is|was|has|had been|could be|could have been|will see|would have seen|take|took)\b(?P<rest>.*?)\.$",
      note="enl_msg(): present tense in-game, past tense in the dumplog. A wizard/explore-mode "
           "suffix ' because of <item>' / ' (from <source>)' names the source.",
      effect={"op": "enlightenment"}),
    E("ctrlx_background", "sync", "attributes_window", "Background:", det="det", src=["cmd.c:background_enlightenment"],
      regex=r"^(?:Background|Basics|Characteristics|Final Characteristics|Status|Final Status|Current Status|Current Attributes):$",
      note="^X window (3.6.x): role/race/align/deity, HP/Pw/AC/gold, attributes, status lines."),
    E("dumplog_section", "sync", "dumplog", "Inventory:", det="det", src=["end.c:dump_everything"],
      regex=r"^(?:Inventory|Latest messages|Background|Basics|Final Characteristics|Final Status|Final Attributes|Vanquished creatures|Genocided or extinct species|Genocided species|Extinct species|Voluntary challenges|Dungeon overview|Contents of .+):$",
      note="NAO dumplog sections (3.6.x). 'Inventory:' at death is fully identified (DYWYPI)."),
    E("discoveries_row", "sync", "discoveries", "%s %s", fields=["pre", "name"], det="det",
      src=["o_init.c:458"],
      regex=r"^(?P<pre>[* ]) (?P<name>.+?)(?: \((?P<descr>[^()]+)\))?$",
      note="'\\' window rows under class headings: '* ' = pre-discovered (role knowledge). "
           "name includes 'called X' for user-named types; descr = unidentified appearance. "
           "Gives the appearance->type map for every discovered type."),
    E("discoveries_title", "sync", "discoveries", "Discoveries", det="det", src=["o_init.c:429"],
      regex=r"^(?:Discoveries|Unique items|Artifacts)$"),
    E("spell_menu_header", "sync", "spells", "%-20s     Level %-12s Fail Retention", fields=["name", "cat"],
      det="det", src=["spell.c:1655"],
      regex=r"^\s*Name\s+Level\s+Category\s+Fail(?:\s+Retention)?\s*$",
      note="'+' menu header (Retention column 3.6.0+; 3.4.3 has 'Name Level Category Fail')."),
    E("spell_menu_row", "sync", "spells", "%-20s  %2d   %-12s %3d%% %9s",
      fields=["name", "level", "school", "fail", "retention"], det="det", src=["spell.c:1657"],
      regex=r"^(?P<letter>[a-zA-Z]) - (?P<name>.+?)\s+(?P<level>\d+)\s+(?P<school>attack|healing|divination|enchantment|clerical|escape|matter)\s+(?P<fail>\d+)%(?:\s+(?P<retention>\d+%(?:-\d+%)?|\(gone\)))?\s*$",
      effect={"op": "spell_set"}),
    E("enhance_row", "sync", "skills", " %s %-*s [%s]", fields=["prefix", "skill", "level"], det="det",
      src=["weapon.c:1250"],
      regex=r"^(?:(?P<letter>[a-zA-Z]) - )?\s*(?P<flag>[*#])?\s*(?P<skill>[a-z][a-z -]*?)\s+\[(?P<level>Unskilled|Basic|Skilled|Expert|Master|Grand Master|Restricted)\]$",
      note="#enhance menu rows: letter = can advance now, '*' = could with more XP/slots, "
           "'#' = maxed."),

    E("dywypi", "sync", "game_end", "Do you want your possessions identified?", det="det", scope="prompt",
      src=["end.c:dump_everything"], regex=r"^Do you want (?:your possessions identified|to see your attributes|to see your conduct|an account of creatures vanquished|a list of species genocided(?: and extinct)?|a list of extinct species|to see the dungeon overview)\? \[yn[aq]*\] \([yn]\)(?: (?P<answer>[ynaq]))?$",
      note="End-of-game disclosure; 'y' to possessions shows the fully identified final "
           "inventory (same content as the dumplog Inventory section)."),
]

_SCOPE = {
    "getobj_prompt": "prompt", "floor_item_prompt": "prompt", "count_prompt": "prompt",
    "loot_prompt": "prompt", "getobj_none": "message", "not_carrying": "message",
    "you_arent_carrying": "message", "not_wearing_armor": "message", "not_wearing_rings": "message",
    "not_wearing_amulet": "message", "not_using_tools": "message", "not_wearing_anything": "message",
    "here_one": "message", "botl1": "status", "botl2": "status",
}
for _e in ENTRIES:
    _e["scope"] = _SCOPE.get(_e["id"], _e["scope"])
