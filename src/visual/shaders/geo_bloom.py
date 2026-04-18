"""
shaders/geo_bloom.py — Formas geométricas que nacen del centro y se expanden.

25 ondas simultáneas e independientes. Cada onda:
  1. Nace en el centro de pantalla
  2. Se expande como un contorno luminoso hacia los bordes
  3. Se desvanece al llegar al radio máximo

Las formas son aleatorias (determinadas por hash por onda):
  Tipos 0-5  → formas convexas: círculo, triángulo, cuadrado,
               pentágono, hexágono, octágono
  Tipos 6-8  → estrellas de 4, 5 y 6 puntas
  Tipos 9-10 → curvas rosas (4 pétalos / 3 pétalos)

Cada onda rota lentamente al expandirse. El color es único por onda
y deriva suavemente con la paleta activa.

Audio:
  RMS        → brillo general de los contornos
  bajos      → pulso central (como un latido) + realce de ondas activas
  centroide  → desplazamiento del color en la paleta
"""

import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class GeoBloomShader(ShaderBase):

    NOMBRE          = 'geo_bloom'
    PALETA_SUGERIDA = 'aurora'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_wave_speed;   // velocidad de expansión (lenta = relajante)
uniform float u_ring_width;   // grosor del contorno
uniform float u_max_radius;   // radio máximo de expansión

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

#define N_WAVES 25

float hash1(float n) { return fract(sin(n * 127.1) * 43758.5453); }
vec2  hash2(float n) {
    return fract(sin(vec2(n * 127.1, n * 311.7)) * 43758.5453);
}

// ---------------------------------------------------------------
// Radio normalizado de la forma en función del ángulo.
// Devuelve un valor en [0.1, 1.0] que se multiplica por wave_r
// para obtener el radio real del contorno en ese ángulo.
//
// shape_type:
//   0  = círculo
//   1  = triángulo    (3 lados)
//   2  = cuadrado     (4 lados)
//   3  = pentágono    (5 lados)
//   4  = hexágono     (6 lados)
//   5  = octágono     (8 lados)
//   6  = estrella-4   (4 puntas)
//   7  = estrella-5   (5 puntas)
//   8  = estrella-6   (6 puntas)
//   9  = rosa-2       (4 pétalos: r=|cos(2a)|)
//   10 = rosa-3       (3 pétalos: r=|cos(3a)|)
// ---------------------------------------------------------------
float shape_r(float a, int stype) {
    if (stype == 0) {
        // Círculo perfecto
        return 1.0;

    } else if (stype <= 5) {
        // Polígono regular de N lados (fórmula polar analítica)
        int sides = stype + 2;             // tipos 1-4 → 3,4,5,6 lados
        if (stype == 5) sides = 8;         // tipo 5 → octágono
        float fa      = float(sides);
        float sector  = 2.0 * PI / fa;
        float a_mod   = mod(a, sector);
        // cos(sector/2) / cos(a_mod - sector/2) → inradius=cos(π/N), circumradius=1
        return cos(sector * 0.5) / cos(a_mod - sector * 0.5);

    } else if (stype == 6) {
        // Estrella de 4 puntas: alterna punta (r=1) y hendidura (r=inner_r)
        float sector = PI * 0.5;
        float a_mod  = mod(a, sector);
        float t      = abs(a_mod - sector * 0.5) / (sector * 0.5);
        return mix(0.38, 1.0, t * t);

    } else if (stype == 7) {
        // Estrella de 5 puntas
        float sector = 2.0 * PI / 5.0;
        float a_mod  = mod(a, sector);
        float t      = abs(a_mod - sector * 0.5) / (sector * 0.5);
        return mix(0.42, 1.0, t * t);

    } else if (stype == 8) {
        // Estrella de 6 puntas
        float sector = PI / 3.0;
        float a_mod  = mod(a, sector);
        float t      = abs(a_mod - sector * 0.5) / (sector * 0.5);
        return mix(0.50, 1.0, t * t);

    } else if (stype == 9) {
        // Rosa de 4 pétalos: r = |cos(2a)| — pétalos a 0°, 90°, 180°, 270°
        return abs(cos(2.0 * a)) * 0.88 + 0.12;

    } else {
        // Rosa de 3 pétalos: r = |cos(3a)| — pétalos a 0°, 120°, 240°
        return abs(cos(3.0 * a)) * 0.88 + 0.12;
    }
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    float pixel_r = length(uv);
    float pixel_a = atan(uv.y, uv.x);

    vec3 col = vec3(0.0);

    for (int i = 0; i < N_WAVES; i++) {
        float fi = float(i);
        vec2 h   = hash2(fi * 1.73 + 5.31);

        // Cada onda tiene su propio periodo (4-9 segundos)
        float period = 4.0 + h.x * 5.0;

        // Fase temporal: donde está la onda en su ciclo vida
        float t_wave = mod(u_time * u_wave_speed + h.y * period, period);
        float age    = t_wave / period;   // 0=naciendo, 1=muriendo

        // Radio actual del contorno
        float wave_r = age * u_max_radius;

        // Fade suave: entra y sale con una senoide (0 → 1 → 0)
        float fade = sin(age * PI) * (0.65 + u_rms * 0.45 + u_bajos * 0.35);

        if (fade < 0.008) continue;

        // Tipo de forma determinado por hash (0-10)
        int stype = int(h.x * 11.0);

        // Rotación de la forma al expandirse (única por onda)
        float rot = hash1(fi * 2.11) * 2.0 * PI
                  + u_time * (hash1(fi * 3.17) - 0.5) * 0.55;

        // Ángulo del pixel en el sistema de referencia de la forma
        float a_local = pixel_a - rot;

        // Radio del contorno de la forma en este ángulo
        float sr = shape_r(a_local, stype) * wave_r;

        // Grosor ligeramente mayor para estrellas y rosas (más complejas)
        float w = u_ring_width * (1.0 + float(stype >= 6) * 0.45);

        // Distancia del pixel al contorno y glow
        float dist = abs(pixel_r - sr);
        float glow = exp(-dist / w) * fade;

        // Color único por onda, deriva lentamente con la paleta y el centroide
        float col_t = mod(h.x * 0.73 + h.y * 0.41
                        + u_pal_offset
                        + u_centroide * 0.18
                        + age * 0.07, 1.0);
        col += paleta(col_t) * glow;
    }

    // Latido central: pulso suave sincronizado con los bajos
    float heartbeat = exp(-pixel_r * 9.0) * u_bajos * 0.65;
    col += paleta(mod(u_pal_offset + 0.28, 1.0)) * heartbeat;

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._wave_speed = 0.18
        self._ring_width = 0.018
        self._max_radius = 1.65

    def on_activar(self):
        # Velocidades lentas — expansión meditativa
        self._wave_speed = random.choice([0.14, 0.18, 0.24, 0.30])
        # Contorno: fino (minimal) a grueso (glowy y suave)
        self._ring_width = random.choice([0.012, 0.018, 0.026, 0.036])
        # Radio máximo: formas que apenas llenan la pantalla
        self._max_radius = random.choice([1.40, 1.60, 1.85])

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_wave_speed', self._wave_speed)
        _set(prog, 'u_ring_width', self._ring_width)
        _set(prog, 'u_max_radius', self._max_radius)
