# Third-party art assets

The fighters, arenas and most effects are drawn in code. The sprite sheets in
`assets/sprites/` were built from free asset packs supplied by the project
owner. `tools/import_assets.py` converts them; `data/sprites.json` is its
manifest.

To rebuild after changing a pack, extract each archive into its own folder under one directory and run:

```
python3 tools/import_assets.py <packs_dir> <blonde_brawler_sheet.png>
```

| Pack (archive) | Author | Licence notes from the pack | Used for |
|---|---|---|---|
| `yellowman - animated character` | Ghofar Amin | Free for free and commercial projects; may be modified; credit appreciated. **No redistributing the assets on their own. "The assets can't be used in AI creations."** | The crash test dummy (Tutorial and Training opponent) |
| `NES_BRAWLER_Character_Renegade_FREE_FILES`, `SMS_BRAWLER_...` | not stated in the files | no licence file included | "Renegade Brawler" enemies (two palettes) |
| `Char_3` (with / without armour) | not stated | no licence file included | "Rogue Street Fighter" enemies |
| Blonde brawler sheet (uploaded image) | not stated | no licence file included | "Glades Brawler" enemy |
| `sci-fi_hero_asset_pack` | not stated | no licence file included | "Rogue D.E.O. Rifleman" enemy |
| `Free_Fantasy_Enemy_Pack_1` (Pumpkin, Cloud Monster, Cursed Spirit) | not stated | no licence file included | Halloween-special enemies in Control Freak's studio |
| `Effects`, `Thrust` | not stated | no licence file included | Pixel-art hit sparks, block cracks and dash streaks |
| `Fireballs_by_Weentermakesgames` | Weentermakesgames | no licence file included | Fireball projectiles (tinted per character) |
| `Split_animations` | Pixel Moon Studio | free template pack, no licence terms beyond the read-me | Not used yet: its body parts are colour-coded for recolouring |

## Things to check before sharing the game

- **This repository is public.** The converted sheets are committed under
  `assets/sprites/`. Some packs forbid redistributing their assets on their
  own. A public repository that anyone can download the sheets from may count
  as that, even though they ship inside the game. Making the repository
  private avoids the question.
- **Yellowman's "no AI creations" clause.** This game's code is written with
  an AI coding assistant. Whether that makes it an "AI creation" is the
  author's call to interpret, not ours. If in doubt, ask the author or remove
  the dummy: delete `assets/sprites/crash_dummy.png`, its entry in
  `data/sprites.json`, and `data/fighters/crash_dummy.json`. Then change
  `crash_dummy` in `data/roster.json` ("hidden") and in `Game.start_tutorial()`
  back to a regular fighter such as `citizen_steel`.
- Most packs name no author or licence in the files themselves. Check each
  pack's download page (usually itch.io) for its licence and credit wording,
  and update the table and the in-game Credits screen.
