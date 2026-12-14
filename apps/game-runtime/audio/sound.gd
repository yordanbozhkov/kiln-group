extends Node
## Sound for the play scene. Every sound is made here, in code, from short tones and filtered noise: there are no
## recorded or licensed audio files in the runtime and none in a package. The results are simple on purpose.
## The same input always gives the same bytes (a fixed integer noise generator, no clock, no random seed).
##
## Buses: Master, Music (the ambience loop), SFX (footsteps, pick-ups, hits) and UI (menu clicks). The layout is
## in res://default_bus_layout.tres; ensure_buses() adds any bus that is missing, so a damaged layout file cannot
## make a sound fail. Nothing here runs in headless mode: main.gd only creates this node for interactive play.

const RATE := 22050
const BUS_MUSIC := &"Music"
const BUS_SFX := &"SFX"
const BUS_UI := &"UI"
const BUSES: Array[StringName] = [BUS_MUSIC, BUS_SFX, BUS_UI]
## Every effect the game can ask for. The unit tests generate each one.
const SOUNDS: Array[String] = ["step", "pickup", "craft", "objective", "hit", "hurt", "win", "fail", "use", "deny",
	"warn", "heal", "alert", "ui"]
## One ambience loop per biome the runtime can draw.
const AMBIENCE := {"forest": "ambience_forest", "island": "ambience_island", "industrial": "ambience_industrial"}
const AMBIENCE_SECONDS := 4.0
const VOICES := 6
const STEP_PITCHES: Array[float] = [0.94, 1.0, 1.07, 0.97, 1.03]
const CREDIT := "Sounds are simple generated tones and noise made by the runtime. No recorded audio is used."

var _players: Array[AudioStreamPlayer] = []
var _ui_player: AudioStreamPlayer
var _ambience: AudioStreamPlayer
var _streams: Dictionary = {}
var _next := 0
var _steps := 0


## False where there is nothing to play through (headless runs). Callers do not create this node then.
static func available() -> bool:
	return DisplayServer.get_name() != "headless"


## Makes sure the Music, SFX and UI buses exist and send to Master. Safe to call more than once.
static func ensure_buses() -> void:
	for bus: StringName in BUSES:
		if AudioServer.get_bus_index(bus) >= 0:
			continue
		AudioServer.add_bus()
		var index := AudioServer.bus_count - 1
		AudioServer.set_bus_name(index, bus)
		AudioServer.set_bus_send(index, &"Master")


## Bus volumes from 0 (silent) to 1 (full). Values outside that range are clamped.
static func apply_volumes(master: float, music: float, sfx: float, ui: float) -> void:
	ensure_buses()
	var levels := {&"Master": master, BUS_MUSIC: music, BUS_SFX: sfx, BUS_UI: ui}
	for bus: StringName in levels.keys():
		var index := AudioServer.get_bus_index(bus)
		if index < 0:
			continue
		var level := clampf(float(levels[bus]), 0.0, 1.0)
		AudioServer.set_bus_mute(index, level <= 0.001)
		AudioServer.set_bus_volume_db(index, linear_to_db(maxf(level, 0.001)))


# ---- synthesis (pure: no nodes, no audio device) ---------------------------------------------------------------

static func _buffer(seconds: float) -> PackedFloat32Array:
	var buf := PackedFloat32Array()
	buf.resize(int(seconds * RATE))
	buf.fill(0.0)
	return buf


## Adds a sine tone that glides from `f0` to `f1`, with a short attack and a smooth fall to silence.
static func _tone(buf: PackedFloat32Array, start_s: float, seconds: float, f0: float, f1: float, amp: float, harmonic := 0.0) -> void:
	var first := int(start_s * RATE)
	var count := mini(int(seconds * RATE), buf.size() - first)
	var phase := 0.0
	var attack := maxi(1, int(0.006 * RATE))
	for i in count:
		var t := float(i) / float(maxi(count, 1))
		phase += TAU * lerpf(f0, f1, t) / RATE
		var env := minf(1.0, float(i) / attack) * (1.0 - t) * (1.0 - t)
		buf[first + i] += (sin(phase) + harmonic * sin(phase * 2.0)) * amp * env


## Adds low-passed noise. `swell` > 0 fades it in over that share of its length (a whoosh), otherwise it starts at
## once and falls away (a thud or a click).
static func _noise(buf: PackedFloat32Array, start_s: float, seconds: float, amp: float, cutoff_hz: float, seed_value: int, swell := 0.0) -> void:
	var first := int(start_s * RATE)
	var count := mini(int(seconds * RATE), buf.size() - first)
	var state := (seed_value * 2654435 + 12345) & 0x7fffffff
	var alpha := 1.0 - exp(-TAU * cutoff_hz / RATE)
	var low := 0.0
	for i in count:
		state = (state * 1103515245 + 12345) & 0x7fffffff
		low += alpha * ((float(state) / 1073741823.5 - 1.0) - low)
		var t := float(i) / float(maxi(count, 1))
		var env := (1.0 - t) * (1.0 - t)
		if swell > 0.0:
			env = minf(1.0, t / swell) * (1.0 - t)
		buf[first + i] += low * amp * env


## A loop of low-passed noise shaped by `envelope` (called with the position in the loop from 0 to 1). The end is
## cross-faded into the start, so the loop repeats without a click.
static func _noise_loop(buf: PackedFloat32Array, amp: float, cutoff_hz: float, seed_value: int, envelope: Callable) -> void:
	var count := buf.size()
	var fade := int(0.3 * RATE)
	var raw := PackedFloat32Array()
	raw.resize(count + fade)
	var state := (seed_value * 2654435 + 12345) & 0x7fffffff
	var alpha := 1.0 - exp(-TAU * cutoff_hz / RATE)
	var low := 0.0
	for i in count + fade:
		state = (state * 1103515245 + 12345) & 0x7fffffff
		low += alpha * ((float(state) / 1073741823.5 - 1.0) - low)
		raw[i] = low
	for i in count:
		var v := raw[i]
		if i < fade:
			var w := float(i) / fade
			v = raw[i] * w + raw[count + i] * (1.0 - w)
		buf[i] += v * amp * float(envelope.call(float(i) / count))


## Adds a steady sine that fits the loop a whole number of times (so it also repeats without a click).
static func _hum(buf: PackedFloat32Array, cycles_per_loop: int, amp: float) -> void:
	var count := buf.size()
	for i in count:
		buf[i] += sin(TAU * cycles_per_loop * float(i) / count) * amp


static func _samples(sound: String) -> PackedFloat32Array:
	var buf: PackedFloat32Array
	match sound:
		"step":
			buf = _buffer(0.12)
			_noise(buf, 0.0, 0.11, 0.9, 700.0, 11)
			_tone(buf, 0.0, 0.07, 95.0, 60.0, 0.35)
		"pickup":
			buf = _buffer(0.22)
			_tone(buf, 0.0, 0.09, 660.0, 660.0, 0.3, 0.2)
			_tone(buf, 0.07, 0.15, 990.0, 990.0, 0.3, 0.2)
		"craft":
			buf = _buffer(0.42)
			_noise(buf, 0.0, 0.04, 0.8, 3000.0, 23)
			_tone(buf, 0.03, 0.12, 523.0, 523.0, 0.28, 0.25)
			_tone(buf, 0.12, 0.12, 659.0, 659.0, 0.28, 0.25)
			_tone(buf, 0.21, 0.2, 784.0, 784.0, 0.3, 0.25)
		"objective":
			buf = _buffer(0.6)
			_tone(buf, 0.0, 0.2, 784.0, 784.0, 0.3, 0.3)
			_tone(buf, 0.13, 0.46, 1047.0, 1047.0, 0.32, 0.3)
		"hit":
			buf = _buffer(0.16)
			_noise(buf, 0.0, 0.09, 0.6, 2500.0, 31)
			_tone(buf, 0.0, 0.14, 220.0, 110.0, 0.32)
		"hurt":
			buf = _buffer(0.3)
			_tone(buf, 0.0, 0.28, 180.0, 85.0, 0.55, 0.4)
			_noise(buf, 0.0, 0.12, 0.7, 700.0, 37)
		"win":
			buf = _buffer(1.1)
			_tone(buf, 0.0, 0.2, 523.0, 523.0, 0.26, 0.3)
			_tone(buf, 0.14, 0.2, 659.0, 659.0, 0.26, 0.3)
			_tone(buf, 0.28, 0.2, 784.0, 784.0, 0.26, 0.3)
			_tone(buf, 0.42, 0.66, 1047.0, 1047.0, 0.3, 0.3)
		"fail":
			buf = _buffer(1.0)
			_tone(buf, 0.0, 0.26, 392.0, 392.0, 0.26, 0.2)
			_tone(buf, 0.2, 0.26, 330.0, 330.0, 0.26, 0.2)
			_tone(buf, 0.4, 0.58, 262.0, 247.0, 0.3, 0.2)
		"use":
			buf = _buffer(0.5)
			_noise(buf, 0.0, 0.45, 0.9, 1500.0, 41, 0.4)
			_tone(buf, 0.05, 0.4, 330.0, 495.0, 0.2)
		"deny":
			buf = _buffer(0.2)
			_tone(buf, 0.0, 0.09, 196.0, 196.0, 0.32, 0.3)
			_tone(buf, 0.09, 0.1, 175.0, 175.0, 0.32, 0.3)
		"warn":
			buf = _buffer(0.36)
			_tone(buf, 0.0, 0.12, 880.0, 880.0, 0.28)
			_tone(buf, 0.2, 0.14, 880.0, 880.0, 0.28)
		"heal":
			buf = _buffer(0.4)
			_tone(buf, 0.0, 0.38, 440.0, 880.0, 0.26, 0.2)
		"alert":
			buf = _buffer(0.5)
			_tone(buf, 0.0, 0.48, 210.0, 520.0, 0.3, 0.6)
		"ui":
			buf = _buffer(0.05)
			_tone(buf, 0.0, 0.045, 1200.0, 1100.0, 0.22)
		"ambience_forest":
			# Wind in trees, rising and falling twice in the loop, and three short bird-like chirps.
			buf = _buffer(AMBIENCE_SECONDS)
			_noise_loop(buf, 1.1, 480.0, 53, func(p: float) -> float: return 0.55 + 0.3 * sin(TAU * p) + 0.15 * sin(TAU * 2.0 * p))
			_tone(buf, 1.3, 0.09, 2500.0, 3300.0, 0.05)
			_tone(buf, 1.45, 0.09, 2700.0, 3400.0, 0.05)
			_tone(buf, 3.1, 0.12, 2300.0, 3000.0, 0.04)
		"ambience_island":
			# Surf: one long swell that breaks and draws back, over a quiet wash.
			buf = _buffer(AMBIENCE_SECONDS)
			_noise_loop(buf, 1.2, 1300.0, 59, func(p: float) -> float:
				var swell := 0.5 - 0.5 * cos(TAU * p)
				return 0.12 + 0.88 * swell * swell)
		"ambience_industrial":
			# A low electrical hum over a steady rumble.
			buf = _buffer(AMBIENCE_SECONDS)
			_hum(buf, 200, 0.1)       # 50 Hz over the four-second loop
			_hum(buf, 400, 0.06)
			_hum(buf, 600, 0.025)
			_noise_loop(buf, 0.9, 260.0, 61, func(p: float) -> float: return 0.8 + 0.2 * sin(TAU * 3.0 * p))
		_:
			buf = PackedFloat32Array()
	return buf


## The sound as signed 16-bit little-endian mono PCM at RATE. Unknown names give an empty array.
static func pcm(sound: String) -> PackedByteArray:
	var samples := _samples(sound)
	var out := PackedByteArray()
	out.resize(samples.size() * 2)
	for i in samples.size():
		out.encode_s16(i * 2, clampi(roundi(samples[i] * 32767.0), -32768, 32767))
	return out


static func make_stream(sound: String) -> AudioStreamWAV:
	var data := pcm(sound)
	if data.is_empty():
		return null
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = RATE
	wav.stereo = false
	wav.data = data
	if sound.begins_with("ambience_"):
		wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
		wav.loop_begin = 0
		wav.loop_end = data.size() / 2
	return wav


# ---- playback ----------------------------------------------------------------------------------------------

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS     # menu clicks still sound while the game is paused
	ensure_buses()
	for i in VOICES:
		var player := AudioStreamPlayer.new()
		player.bus = BUS_SFX
		add_child(player)
		_players.append(player)
	_ui_player = AudioStreamPlayer.new()
	_ui_player.bus = BUS_UI
	add_child(_ui_player)
	_ambience = AudioStreamPlayer.new()
	_ambience.bus = BUS_MUSIC
	add_child(_ambience)


func _stream(sound: String) -> AudioStreamWAV:
	if not _streams.has(sound):
		_streams[sound] = make_stream(sound)
	return _streams[sound]


## Starts the ambience loop for a biome. A biome without one plays nothing.
func start_ambience(biome: String) -> void:
	var wav := _stream(String(AMBIENCE.get(biome, "")))
	if wav == null or _ambience == null:
		return
	_ambience.stream = wav
	_ambience.volume_db = -8.0
	_ambience.play()


func play(sound: String, pitch: float = 1.0) -> void:
	var wav := _stream(sound)
	if wav == null or _players.is_empty():
		return
	var player := _players[_next % _players.size()]
	_next += 1
	player.stream = wav
	player.pitch_scale = clampf(pitch, 0.5, 2.0)
	player.play()


func play_ui() -> void:
	var wav := _stream("ui")
	if wav == null or _ui_player == null:
		return
	_ui_player.stream = wav
	_ui_player.play()


## One footstep. The pitch walks through a short fixed pattern so steps do not sound identical.
func footstep() -> void:
	play("step", STEP_PITCHES[_steps % STEP_PITCHES.size()])
	_steps += 1


## Applies the person's volume settings (core/player_settings.gd).
func apply_settings(settings: RefCounted) -> void:
	apply_volumes(float(settings.volume_master), float(settings.volume_music), float(settings.volume_sfx), float(settings.volume_ui))
