extends RefCounted
## Sprite-sheet renderer for characters and effects drawn from imported asset
## packs (see tools/import_assets.py and data/sprites.json). Fighters whose
## look has a "sprite" key are drawn with this instead of the procedural rig;
## combat, hitboxes and AI are unchanged.

static var _tex := {}

## Fallback animations for each fighter state, in order of preference. A
## fighter's "sprite_anims" table maps states and move ids to animation names
## first.
const FALLBACK := {
	"idle": ["idle"], "walk_f": ["walk", "run", "idle"], "walk_b": ["walk_back", "walk", "idle"],
	"crouch": ["crouch", "idle"], "block": ["block", "idle"], "block_low": ["crouch_block", "crouch", "block", "idle"],
	"prejump": ["crouch", "jump", "idle"], "land": ["crouch", "idle"], "air": ["jump", "idle"],
	"dash_f": ["dash", "run", "walk", "idle"], "dash_b": ["walk_back", "walk", "idle"],
	"attack": ["punch", "punch1", "light", "jab", "idle"], "hitstun": ["hurt", "idle"],
	"airhit": ["airhit", "fall", "knockdown", "hurt", "idle"], "thrown": ["airhit", "fall", "hurt", "idle"],
	"knockdown": ["down", "knockdown", "death", "hurt"], "ko": ["death", "down", "knockdown", "hurt"],
	"getup": ["getup", "crouch", "idle"], "dizzy": ["daze", "stunned", "hurt", "idle"],
	"win": ["win", "idle"], "lose": ["hurt", "idle"], "intro": ["idle"], "cine": ["hurt", "idle"],
	"throwing": ["throw", "punch2", "punch", "idle"], "blockstun": ["block", "hurt", "idle"],
}
## Animations that play once and hold their last frame.
const ONCE := ["down", "knockdown", "death", "ko", "getup", "fall", "airhit"]


static func info(set_id: String) -> Dictionary:
	return Data.sprites.get(set_id, {})


static func texture(set_id: String) -> Texture2D:
	if not _tex.has(set_id):
		var path: String = info(set_id).get("texture", "")
		_tex[set_id] = load(path) if path != "" and ResourceLoader.exists(path) else null
	return _tex[set_id]


static func has_anim(set_id: String, anim: String) -> bool:
	return info(set_id).get("anims", {}).has(anim)


static func frames(set_id: String, anim: String) -> Array:
	return info(set_id).get("anims", {}).get(anim, [])


## Picks the first animation the set actually has for a state / move key.
static func resolve(set_id: String, key: String, table: Dictionary, fallback_state: String) -> String:
	var body_map: Dictionary = info(set_id).get("map", {})
	if not body_map.is_empty():
		var merged := body_map.duplicate()
		merged.merge(table, true)
		table = merged
	var cands: Array = []
	if table.has(key):
		cands.append(str(table[key]))
	cands.append(key)
	if table.has(fallback_state):
		cands.append(str(table[fallback_state]))
	cands += FALLBACK.get(fallback_state, ["idle"])
	for a in cands:
		if has_anim(set_id, a):
			return a
	return "idle"


## Draws frame `idx` of an animation with its feet (registration point) at
## `at`. Options: scale (multiplies the set's scale), modulate, flash (0..1
## white-out), alpha.
static func draw(ci: CanvasItem, set_id: String, anim: String, idx: int, at: Vector2, facing: int, o: Dictionary = {}) -> void:
	var inf := info(set_id)
	var tex := texture(set_id)
	var fr := frames(set_id, anim)
	if tex == null or fr.is_empty():
		return
	var f: int = fr[clampi(idx, 0, fr.size() - 1)]
	var cell: Array = inf["cell"]
	var cols: int = int(inf["cols"])
	var anchor: Array = inf["anchor"]
	var src := Rect2((f % cols) * float(cell[0]), (f / cols) * float(cell[1]), float(cell[0]), float(cell[1]))
	var s: float = float(inf.get("scale", 1.0)) * float(o.get("scale", 1.0))
	var mod: Color = o.get("modulate", Color.WHITE)
	var fl: float = float(o.get("flash", 0.0))
	if fl > 0.0:
		mod = Color(mod.r + fl * 1.5, mod.g + fl * 1.5, mod.b + fl * 1.5, mod.a)
	mod.a *= float(o.get("alpha", 1.0))
	# No draw_set_transform here: callers (previews, portraits) may have set
	# their own. A negative width flips the frame, as Sprite2D does.
	var w := float(cell[0]) * s
	var h := float(cell[1]) * s
	var ax := float(anchor[0]) * s
	var dest := Rect2(at.x - ax, at.y - float(anchor[1]) * s, w, h)
	if facing < 0:
		# Godot keeps the left edge and flips the texture for a negative width.
		dest = Rect2(at.x - (w - ax), dest.position.y, -w, h)
	ci.draw_texture_rect_region(tex, dest, src, mod)


## A still frame for menus, portraits and previews (used by Rig.draw when a
## look names a sprite set).
static func draw_still(ci: CanvasItem, origin: Vector2, facing: int, look: Dictionary, o: Dictionary = {}, H: float = 0.0) -> void:
	var set_id := str(look.get("sprite", ""))
	var anim := str(look.get("sprite_pose", "idle"))
	if not has_anim(set_id, anim):
		anim = "idle"
	var mod: Color = o.get("modulate", Color.WHITE)
	if o.has("tint"):
		var t: Color = o["tint"]
		mod = mod.lerp(Color(t.r, t.g, t.b, mod.a), t.a)
	if o.has("solid"):
		var sc: Color = o["solid"]
		mod = Color(sc.r * 3.0, sc.g * 3.0, sc.b * 3.0, sc.a)
	draw(ci, set_id, anim, 0, origin, facing, {"modulate": mod, "flash": o.get("flash", 0.0), "alpha": o.get("alpha", 1.0), "scale": fit_scale(set_id, H)})


## Extra scale that makes a set's idle frame `H` pixels tall (1.0 if H is 0).
static func fit_scale(set_id: String, H: float) -> float:
	var h := float(info(set_id).get("height", 0.0))
	if H <= 0.0 or h <= 0.0:
		return 1.0
	return H / h


## Height on screen of the set's first idle frame (for sizing fighters).
static func idle_height(set_id: String) -> float:
	var inf := info(set_id)
	if inf.is_empty():
		return 0.0
	return float(inf["anchor"][1]) * float(inf.get("scale", 1.0))
