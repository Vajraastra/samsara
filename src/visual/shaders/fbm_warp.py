"""
shaders/fbm_warp.py — Domain Warping fractal con ruido fBm (Inigo Quilez).

Tres capas de fBm encadenadas crean estructuras orgánicas de complejidad fractal:
  q = fbm(pos + t)          ← primera deformación del dominio
  r = fbm(pos + 4·q + t)    ← segunda deformación, más retorcida
  f = fbm(pos + 4·r)        ← valor final con deformación máxima

Cada capa deforma el dominio de la siguiente → espirales dentro de espirales.
A diferencia del Mandelbrot, NO hay zonas negras: el ruido siempre tiene valor.

El zoom "respira" con el audio y el dominio se desplaza con los bajos,
haciendo que el patrón fluya al ritmo de la música.
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class FbmWarpShader(ShaderBase):

    NOMBRE          = 'fbm_warp'
    PALETA_SUGERIDA = 'fuego'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_zoom;
uniform vec2  u_push;   // desplazamiento reactivo al audio (respiración)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// --- Hash y ruido de valor para fBm ---
float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}
float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f*f*(3.0 - 2.0*f);   // suavizado cúbico
    return mix(
        mix(hash(i),              hash(i + vec2(1.0, 0.0)), u.x),
        mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
        u.y
    );
}
// fBm de 6 octavas con rotación entre capas para evitar alineación de artefactos
float fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    mat2  rot = mat2(cos(0.5), sin(0.5), -sin(0.5), cos(0.5));
    for (int i = 0; i < 6; i++) {
        v += a * vnoise(p);
        p  = rot * p * 2.0 + vec2(3.1, 1.7);
        a *= 0.5;
    }
    return v;
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;
    uv = uv * u_zoom + u_push;

    float t = u_time;

    // Primera capa: deforma el dominio con fBm animado
    vec2 q = vec2(
        fbm(uv                         + t * 0.09),
        fbm(uv + vec2(5.2, 1.3)        + t * 0.07)
    );
    // Segunda capa: usa q para deformar más el dominio
    vec2 r = vec2(
        fbm(uv + 4.0*q + vec2(1.7, 9.2) + t * 0.05),
        fbm(uv + 4.0*q + vec2(8.3, 2.8) + t * 0.06)
    );
    // Valor final con doble deformación acumulada
    float f = fbm(uv + 4.0*r);

    // Color: mezcla del valor f con la intensidad de la primera deformación
    float t_col = mod(
        f * 1.8 + u_pal_offset + u_centroide * 0.35 + length(q) * 0.20,
        1.0
    );
    vec3 col  = paleta(t_col);
    vec3 col2 = paleta(mod(t_col + 0.42, 1.0));

    // Mezcla según varianza espectral → más dinámico con música compleja
    col = mix(col, col2, smoothstep(0.3, 0.7, f) * 0.35 * u_varianza);

    col *= 0.65 + u_rms * 0.85;
    col += paleta(mod(t_col + 0.28, 1.0)) * u_bajos * 0.35;

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._zoom       = 1.2
        self._zoom_phase = 0.0
        self._push       = [0.0, 0.0]

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        # Zoom respira: 0.8× (macro) → 2.4× (micro) → 0.8×
        self._zoom_phase += (0.022 + features.varianza_esp * 0.012 + abs(geo) * 0.008) * dt
        zoom_norm = 0.5 + 0.5 * math.sin(self._zoom_phase)
        self._zoom = 0.8 + 1.6 * zoom_norm

        # Desplazamiento reactivo: los bajos mueven el dominio → patrón "late"
        push_amp = features.energia_bajos * 0.18 + abs(geo) * 0.08
        self._push = [
            push_amp * math.sin(self._t * 0.23),
            push_amp * math.cos(self._t * 0.19),
        ]

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_zoom', self._zoom)
        _set(prog, 'u_push', tuple(self._push))
