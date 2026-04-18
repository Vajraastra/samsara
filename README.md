# Samsara

An audio-reactive fractal visualizer. It listens to whatever is playing on your system and uses the sound — not the beats, but the overall mood — to drive an ever-changing visual landscape of fractals, attractors, and procedural shaders.

The design philosophy: the audio influences the visuals like a wave, not like a trigger. Features are smoothed over long windows (5–10 seconds) so the image feels the texture of the music rather than twitching to every hit.

---

## What it generates

**Fractal attractors** — point-cloud systems that evolve continuously:
- Clifford, De Jong, Bedhead, Gumowski-Mira (23 presets)
- Symmetric attractors of order n=3–7 (8 presets)
- IFS fractals: Barnsley fern, Sierpinski, tree, crystal, dragon, Lévy C, galaxy, and more (11 presets)
- Julia sets via inverse iteration (8 presets)
- Kaleidoscope post-processing with dihedral symmetry D_n

**Procedural shaders** — fullscreen GLSL-style visuals:
- Aurora borealis with FBM noise
- Plasma (classic demoscene organic plasma)
- Lissajous / Spirograph figures
- Geometric mandala with N-fold rotation
- Star warp tunnel
- Geometric bloom
- Voronoi, Neon grid, and more

All visuals cycle automatically with smooth morphing transitions (ease quintic interpolation, ~25 second crossfades).

---

## How audio drives the visuals

Five features are extracted from system audio in real time, each smoothed with a slow EMA:

| Feature | What it affects |
|---|---|
| `rms` — overall energy | Scale, brightness, intensity |
| `centroid` — spectral brightness | Color palette shifts |
| `bass_energy` — low frequencies | Movement amplitude, depth |
| `treble_energy` — high frequencies | Detail density, speed |
| `spectral_variance` — complexity | Fractal variation, pattern changes |

The same piece of music always produces the same visuals — the audio snapshot at transition time seeds the next fractal deterministically.

---

## Requirements

- Linux with PipeWire (audio capture uses the system monitor)
- Python 3.10+
- GPU recommended (auto-detected; falls back to CPU renderer)

```bash
git clone https://github.com/Vajraastra/samsara.git
cd samsara
chmod +x run.sh && ./run.sh
```

`run.sh` creates the virtual environment and installs dependencies automatically.

---

## Controls

| Key | Action |
|---|---|
| `F` | Toggle fullscreen |
| `Space` | Force shader change now |
| `D` | Show / hide debug overlay |
| `ESC` / `Q` | Quit |

---

## License

Business Source License 1.1 — free for non-commercial use.  
Commercial use requires a separate license. See [LICENSE](LICENSE) for details.  
Converts to MIT on 2030-04-18.
