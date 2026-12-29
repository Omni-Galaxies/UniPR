"""UPR v2 module: 120 BPM four-bar 4/4 studio drum loop and step-sequencer diagram.

All timing, event timestamps, audio synthesis, and the rhythmic grid diagram are derived
from FACTS so the audio and visual representations share a single source of truth.
"""
import math
import bpy
import numpy as np
import upr_lib as L

SEED = 42

# Single source of truth for every quantity stated in the answer
FACTS = {
    "bpm": 120,
    "time_signature": "4/4",
    "bars": 4,
    "beats_per_bar": 4,
    "total_beats": 16,
    "quarter_note_s": 0.50,
    "eighth_note_s": 0.25,
    "bar_duration_s": 2.00,
    "total_duration_s": 8.00,
    "kick_beats": [1, 3],
    "snare_beats": [2, 4],
    "hihat_steps_per_bar": [0, 1, 2, 3, 4, 5, 6, 7],
    "kick_hits_per_bar": 2,
    "kick_hits_total": 8,
    "snare_hits_per_bar": 2,
    "snare_hits_total": 8,
    "hihat_hits_per_bar": 8,
    "hihat_hits_total": 32,
    "subdivision_labels": ["1", "&", "2", "&", "3", "&", "4", "&"],
}

TIMELINE = {"fps": 24, "duration": FACTS["total_duration_s"]}


def _build_events():
    events = []
    q = FACTS["quarter_note_s"]
    e = FACTS["eighth_note_s"]
    bar_dur = FACTS["bar_duration_s"]
    kick_idx = 0
    snare_idx = 0
    hihat_idx = 0

    for bar in range(FACTS["bars"]):
        bar_t0 = bar * bar_dur
        for beat in FACTS["kick_beats"]:
            kick_idx += 1
            t = round(bar_t0 + (beat - 1) * q, 4)
            events.append({
                "id": f"kick_{kick_idx}",
                "t": t,
                "type": "kick",
                "bar": bar + 1,
                "beat": beat,
                "velocity": 1.0 if beat == 1 else 0.94,
            })
        for beat in FACTS["snare_beats"]:
            snare_idx += 1
            t = round(bar_t0 + (beat - 1) * q, 4)
            events.append({
                "id": f"snare_{snare_idx}",
                "t": t,
                "type": "snare",
                "bar": bar + 1,
                "beat": beat,
                "velocity": 0.95 if beat == 2 else 1.0,
            })
        for step in FACTS["hihat_steps_per_bar"]:
            hihat_idx += 1
            t = round(bar_t0 + step * e, 4)
            events.append({
                "id": f"hihat_{hihat_idx}",
                "t": t,
                "type": "hihat",
                "bar": bar + 1,
                "step": step,
                "velocity": 0.95 if step % 2 == 0 else 0.66,
            })

    events.sort(key=lambda ev: (ev["t"], ev["type"]))
    return events


EVENTS = _build_events()

ENTITIES = {
    "kick_drum": {"category": "drum", "identity": "kick drum"},
    "snare_drum": {"category": "drum", "identity": "snare drum"},
    "hihat": {"category": "cymbal", "identity": "closed hi-hat"},
}

RELATIONS = [
    ["kick_1", "before", "snare_1"],
    ["snare_1", "before", "kick_2"],
    ["kick_2", "before", "snare_2"],
    ["hihat_1", "before", "hihat_2"],
]

APPEARANCE = {
    "style": "clean studio product illustration",
    "setting": "minimal acoustic drum studio",
    "lighting": "soft even studio lighting",
    "camera": "eye-level medium shot",
}


# ----------------------------------------------------------------- 3D scene (minimal representation of kit entities)
def build_scene():
    L.studio(subject=(0.0, 0.0, 0.45), key_power=160)

    bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=0.42, location=(0.0, 0.0, 0.28), rotation=(math.radians(90), 0.0, 0.0))
    kick = bpy.context.active_object
    kick.name = "kick_drum"
    L.assign(kick, L.glossy("kick_shell", color="#7a1c28", roughness=0.22))

    bpy.ops.mesh.primitive_cylinder_add(radius=0.18, depth=0.14, location=(-0.38, -0.18, 0.62))
    snare = bpy.context.active_object
    snare.name = "snare_drum"
    L.assign(snare, L.metal("snare_shell", color="#cfd4da", roughness=0.18))

    bpy.ops.mesh.primitive_cylinder_add(radius=0.17, depth=0.012, location=(-0.62, -0.05, 0.88))
    hihat = bpy.context.active_object
    hihat.name = "hihat"
    L.assign(hihat, L.metal("hihat_bronze", color="#c9a24b", roughness=0.22))

    cam = L.camera("cam_main", location=(0.0, -2.1, 1.05), target=(-0.18, 0.0, 0.52), lens=50)
    return {"kick_drum": kick, "snare_drum": snare, "hihat": hihat, "camera": cam}


# ----------------------------------------------------------------- procedural studio drum synthesis
def _fft_filter(x, sr, f_low=None, f_high=None, boost_freq=None, boost_db=0.0, boost_q=1.5):
    n = len(x)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    gain = np.ones_like(freqs)
    if f_low is not None and f_low > 0:
        gain *= (freqs ** 2) / (freqs ** 2 + f_low ** 2)
    if f_high is not None and f_high > 0:
        gain *= (f_high ** 2) / (freqs ** 2 + f_high ** 2)
    if boost_freq is not None and boost_db != 0.0:
        bw = boost_freq / boost_q
        bump = np.exp(-0.5 * ((freqs - boost_freq) / bw) ** 2)
        gain *= 10.0 ** ((boost_db * bump) / 20.0)
    return np.fft.irfft(spec * gain, n=n)


def _synth_kick(sr, rng, velocity=1.0):
    dur = 0.34
    n = int(round(dur * sr))
    t = np.arange(n) / sr

    # Punchy pitch sweep from 165 Hz down to a tight 50 Hz fundamental
    f0, f_drop, tau_p = 50.0, 115.0, 0.022
    phase = 2.0 * np.pi * (f0 * t + f_drop * tau_p * (1.0 - np.exp(-t / tau_p)))
    attack = np.minimum(1.0, t / 0.0012)
    body_env = attack * np.exp(-t / 0.125)
    body = np.sin(phase) * body_env

    # Subtle sub reinforcement and warm saturation
    sub_phase = 2.0 * np.pi * (50.0 * t + 35.0 * 0.015 * (1.0 - np.exp(-t / 0.015)))
    sub = 0.35 * np.sin(sub_phase) * attack * np.exp(-t / 0.16)
    warm = np.tanh((body + sub) * 1.45)

    # Acoustic beater click transient
    click_noise = _fft_filter(rng.standard_normal(n), sr, f_low=1200.0, f_high=5200.0)
    click = (click_noise * 0.32 + np.sin(2.0 * np.pi * 2400.0 * t) * 0.14) * np.exp(-t / 0.0038)

    sig = (0.95 * warm + click) * velocity
    return sig


def _synth_snare(sr, rng, velocity=1.0):
    dur = 0.28
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    attack = np.minimum(1.0, t / 0.0008)

    # Tuned snare shell body (fundamental ~188 Hz with slight pitch drop + overtone)
    f_shell, f_drop, tau_p = 188.0, 58.0, 0.014
    ph1 = 2.0 * np.pi * (f_shell * t + f_drop * tau_p * (1.0 - np.exp(-t / tau_p)))
    ph2 = 2.0 * np.pi * (332.0 * t)
    shell = (0.72 * np.sin(ph1) * np.exp(-t / 0.062) + 0.24 * np.sin(ph2) * np.exp(-t / 0.036)) * attack

    # Crisp snare wire rattle
    raw_noise = rng.standard_normal(n)
    wires = _fft_filter(raw_noise, sr, f_low=1100.0, f_high=11500.0, boost_freq=3400.0, boost_db=4.0, boost_q=1.2)
    wire_env = attack * (0.72 * np.exp(-t / 0.042) + 0.28 * np.exp(-t / 0.115))
    snare_wires = wires * wire_env * 0.68

    # Initial rim/stick crack
    crack = _fft_filter(rng.standard_normal(n), sr, f_low=2200.0, f_high=9000.0) * np.exp(-t / 0.0025) * 0.45

    sig = np.tanh((shell * 0.85 + snare_wires + crack) * 1.25) * velocity
    return sig


def _synth_hihat(sr, rng, velocity=1.0):
    dur = 0.085
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    attack = np.minimum(1.0, t / 0.0005)

    # Inharmonic metallic partials blended with crisp high-frequency shimmer
    partials = [312.0, 429.0, 561.0, 718.0, 895.0, 1143.0]
    metal = np.zeros(n)
    for idx, f in enumerate(partials):
        ph = 2.0 * np.pi * f * t + idx * 0.7
        metal += np.sign(np.sin(ph)) * (0.16 / len(partials))
    metal_hp = _fft_filter(metal, sr, f_low=6800.0, f_high=16500.0)

    shimmer = _fft_filter(rng.standard_normal(n), sr, f_low=7200.0, f_high=17500.0, boost_freq=10500.0, boost_db=3.5, boost_q=1.4)

    tau = 0.026 if velocity > 0.8 else 0.020
    env = attack * np.exp(-t / tau)
    sig = (0.35 * metal_hp + 0.65 * shimmer) * env * 0.48 * velocity
    return sig


def synth_audio(events, t0, t1, sr=48000):
    n = int(round((t1 - t0) * sr))
    y = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(SEED)

    for ev in events:
        etype = ev.get("type")
        if etype not in ("kick", "snare", "hihat"):
            continue
        i0 = int(round((ev["t"] - t0) * sr))
        if i0 >= n:
            continue
        vel = float(ev.get("velocity", 1.0))
        if etype == "kick":
            seg = _synth_kick(sr, rng, velocity=vel)
        elif etype == "snare":
            seg = _synth_snare(sr, rng, velocity=vel)
        else:
            seg = _synth_hihat(sr, rng, velocity=vel)

        if i0 < 0:
            seg = seg[-i0:]
            i0 = 0
        if len(seg) == 0:
            continue
        i1 = min(n, i0 + len(seg))
        y[i0:i1] += seg[: i1 - i0]

    # Tiny 2 ms fade-out at loop boundary for a click-free seamless loop
    fade_n = min(int(0.002 * sr), n)
    if fade_n > 0:
        y[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)

    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.88).astype(np.float32)


# ----------------------------------------------------------------- 2D SVG step-sequencer diagram
def _xml_escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _make_sequencer_svg():
    W, H = 1200, 540
    labels = FACTS["subdivision_labels"]
    n_cols = len(labels)

    # Derive one-bar active step sets directly from FACTS
    hihat_steps = set(FACTS["hihat_steps_per_bar"])
    snare_steps = {(b - 1) * 2 for b in FACTS["snare_beats"]}
    kick_steps = {(b - 1) * 2 for b in FACTS["kick_beats"]}

    rows = [
        ("Closed Hi-Hat", hihat_steps, "#F59E0B", "#B45309", "#FEF3C7", f'{FACTS["hihat_hits_per_bar"]} hits / bar'),
        ("Snare Drum", snare_steps, "#0EA5E9", "#0369A1", "#E0F2FE", f'{FACTS["snare_hits_per_bar"]} hits / bar'),
        ("Kick Drum", kick_steps, "#F43F5E", "#BE123C", "#FFE4E6", f'{FACTS["kick_hits_per_bar"]} hits / bar'),
    ]

    title = (
        f'{FACTS["time_signature"]} Drum Loop Pattern — {FACTS["bpm"]} BPM '
        f'(Repeats ×{FACTS["bars"]} Bars, {FACTS["total_duration_s"]:.1f}s Total)'
    )
    caption = (
        f'1 beat = {FACTS["quarter_note_s"]:.2f} s  |  '
        f'1 eighth note = {FACTS["eighth_note_s"]:.2f} s  |  '
        f'1 bar = {FACTS["bar_duration_s"]:.2f} s'
    )

    card_x, card_y, card_w, card_h = 28, 24, W - 56, H - 48
    grid_x = 248
    grid_y = 152
    col_w = 108
    grid_w = col_w * n_cols
    row_h = 92
    grid_h = row_h * len(rows)

    parts = [
        f'<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        '<defs>',
        '  <style>',
        '    .font { font-family: "Inter", "Segoe UI", -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; }',
        '    .title { font-size: 26px; font-weight: 700; fill: #0F172A; }',
        '    .beat-lbl { font-size: 20px; font-weight: 700; fill: #0F172A; }',
        '    .and-lbl { font-size: 18px; font-weight: 600; fill: #64748B; }',
        '    .time-lbl { font-size: 12px; font-weight: 500; fill: #94A3B8; }',
        '    .row-lbl { font-size: 19px; font-weight: 600; fill: #1E293B; }',
        '    .row-sub { font-size: 12px; font-weight: 500; fill: #64748B; }',
        '    .caption { font-size: 15px; font-weight: 500; fill: #475569; }',
        '    .beat-tag { font-size: 11px; font-weight: 600; fill: #64748B; letter-spacing: 0.8px; }',
        '  </style>',
        '  <filter id="cardShadow" x="-2%" y="-2%" width="104%" height="106%">',
        '    <feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#0F172A" flood-opacity="0.06"/>',
        '  </filter>',
        '</defs>',
        f'<rect width="{W}" height="{H}" fill="#F8FAFC"/>',
        f'<rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="18" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5" filter="url(#cardShadow)"/>',
        f'<text x="{W / 2:.1f}" y="72" text-anchor="middle" class="font title">{_xml_escape(title)}</text>',
    ]

    # Subtle alternating beat column bands (Beats 1, 2, 3, 4)
    for beat_i in range(FACTS["beats_per_bar"]):
        bx = grid_x + beat_i * 2 * col_w
        bw = 2 * col_w
        if beat_i % 2 == 1:
            parts.append(f'<rect x="{bx}" y="{grid_y - 46}" width="{bw}" height="{grid_h + 46}" rx="6" fill="#F8FAFC"/>')
        parts.append(
            f'<text x="{bx + bw / 2:.1f}" y="{grid_y - 52}" text-anchor="middle" class="font beat-tag">BEAT {beat_i + 1}</text>'
        )

    # Horizontal row separators
    for r_idx in range(len(rows) + 1):
        ry = grid_y + r_idx * row_h
        parts.append(f'<line x1="{card_x + 28}" y1="{ry}" x2="{grid_x + grid_w}" y2="{ry}" stroke="#E2E8F0" stroke-width="1"/>')

    # Subtle vertical grouping lines separating each beat
    for beat_i in range(FACTS["beats_per_bar"] + 1):
        vx = grid_x + beat_i * 2 * col_w
        stroke = "#CBD5E1" if 0 < beat_i < FACTS["beats_per_bar"] else "#E2E8F0"
        sw = "1.5" if 0 < beat_i < FACTS["beats_per_bar"] else "1"
        dash = ' stroke-dasharray="4 4"' if 0 < beat_i < FACTS["beats_per_bar"] else ""
        parts.append(f'<line x1="{vx}" y1="{grid_y - 44}" x2="{vx}" y2="{grid_y + grid_h}" stroke="{stroke}" stroke-width="{sw}"{dash}/>')

    # Column headers ("1", "&", "2", "&", "3", "&", "4", "&") and timestamps
    for c_idx, lbl in enumerate(labels):
        cx = grid_x + c_idx * col_w + col_w / 2
        cls = "beat-lbl" if c_idx % 2 == 0 else "and-lbl"
        t_val = c_idx * FACTS["eighth_note_s"]
        parts.append(f'<text x="{cx:.1f}" y="{grid_y - 22}" text-anchor="middle" class="font {cls}">{_xml_escape(lbl)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{grid_y - 6}" text-anchor="middle" class="font time-lbl">{t_val:.2f}s</text>')

    # Rows: labels and step cells
    cell_w, cell_h = 74, 52
    for r_idx, (name, active_set, fill_col, stroke_col, badge_bg, sub_txt) in enumerate(rows):
        ry = grid_y + r_idx * row_h
        cy = ry + row_h / 2

        # Left color bar + instrument name + hits per bar
        parts.append(f'<rect x="{card_x + 32}" y="{cy - 22:.1f}" width="6" height="44" rx="3" fill="{fill_col}"/>')
        parts.append(f'<text x="{card_x + 50}" y="{cy - 2:.1f}" class="font row-lbl">{_xml_escape(name)}</text>')
        parts.append(f'<text x="{card_x + 50}" y="{cy + 18:.1f}" class="font row-sub">{_xml_escape(sub_txt)}</text>')

        for c_idx in range(n_cols):
            cx = grid_x + c_idx * col_w + col_w / 2
            rx = cx - cell_w / 2
            ry_cell = cy - cell_h / 2
            if c_idx in active_set:
                parts.append(
                    f'<rect x="{rx:.1f}" y="{ry_cell:.1f}" width="{cell_w}" height="{cell_h}" rx="12" '
                    f'fill="{fill_col}" stroke="{stroke_col}" stroke-width="1.5"/>'
                )
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6.5" fill="#FFFFFF" fill-opacity="0.92"/>')
            else:
                parts.append(
                    f'<rect x="{rx:.1f}" y="{ry_cell:.1f}" width="{cell_w}" height="{cell_h}" rx="12" '
                    f'fill="#F1F5F9" stroke="#CBD5E1" stroke-width="1.2"/>'
                )

    # Bottom caption
    parts.append(f'<text x="{W / 2:.1f}" y="{H - 44}" text-anchor="middle" class="font caption">{_xml_escape(caption)}</text>')
    parts.append('</svg>')
    return "\n".join(parts)


# ----------------------------------------------------------------- interleaved multimodal response
ITEMS = [
    {"type": "text", "draft": 0},
    {"type": "audio", "t0": 0.0, "t1": FACTS["total_duration_s"]},
    {"type": "text", "draft": 1},
    {"type": "figure", "engine": "svg", "code": _make_sequencer_svg(), "width": 1200, "height": 540},
    {"type": "text", "draft": 2},
]
