"""
shaders/newton.py — Fractal de Newton: cuencas de atracción de z^n − 1.

El método de Newton para encontrar las n raíces de z^n = 1 divide el plano
complejo en n cuencas de atracción, una por raíz. Los bordes entre cuencas
tienen estructura fractal infinita.

A diferencia de los fractales de escape (Mandelbrot, Julia), TODOS los píxeles
convergen — no hay zonas negras posibles. El interior es tan colorido como el
borde. El grado n cicla entre 3, 4 y 5 cada ~50s, cambiando la simetría del
fractal (triangular → cuadrada → pentagonal).
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class NewtonShader(ShaderBase):

    NOMBRE          = 'newton'
    PALETA_SUGERIDA = 'aurora'

    FRAG = """
#version 330 core
#define MAX_ITER 80
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_zoom;
uniform float u_rot;
uniform int   u_grado;   // 3, 4 o 5 — simetría del fractal

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// --- Aritmética compleja ---
vec2 cmul(vec2 a, vec2 b) {
    return vec2(a.x*b.x - a.y*b.y, a.x*b.y + a.y*b.x);
}
vec2 cdiv(vec2 a, vec2 b) {
    float d = dot(b, b);
    return vec2(dot(a, b), a.y*b.x - a.x*b.y) / max(d, 1e-12);
}
// z^n para n entero 1..7 (unrolled con break)
vec2 cpow(vec2 z, int n) {
    vec2 r = vec2(1.0, 0.0);
    for (int i = 0; i < 7; i++) {
        if (i >= n) break;
        r = cmul(r, z);
    }
    return r;
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Rotación lenta del plano complejo
    float cr = cos(u_rot), sr = sin(u_rot);
    uv = vec2(uv.x*cr - uv.y*sr, uv.x*sr + uv.y*cr);

    vec2 z  = uv / u_zoom;
    int  n  = u_grado;
    float fn = float(n);

    int iters = MAX_ITER;
    for (int i = 0; i < MAX_ITER; i++) {
        // Newton: z_{k+1} = ((n-1)·z^n + 1) / (n·z^{n-1})
        vec2 zn   = cpow(z, n);
        vec2 znm1 = cpow(z, n - 1);
        vec2 num  = (fn - 1.0) * zn + vec2(1.0, 0.0);
        vec2 den  = fn * znm1;
        vec2 z_new = cdiv(num, den);

        float dz = length(z_new - z);
        z = z_new;

        if (dz < 1e-5) {
            iters = i;
            break;
        }
    }

    // Qué raíz: ángulo del z convergido → cicla entre las n cuencas
    float ang   = atan(z.y, z.x);
    float which = fract(ang / (2.0*PI) + 1.0);

    // Velocidad de convergencia → modulación de brillo y banding
    float speed = float(iters) / float(MAX_ITER);

    float t_col = mod(
        which + speed * 0.15 + u_pal_offset + u_centroide * 0.25,
        1.0
    );
    vec3 col = paleta(t_col);

    // Bordes (speed alto) → oscurecer para revelar la estructura fractal
    col *= 1.0 - speed * 0.50;
    col *= 0.65 + u_rms * 0.85;
    col += paleta(mod(t_col + 0.4, 1.0)) * u_bajos * 0.30 * (1.0 - speed);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._zoom        = 1.0
        self._zoom_phase  = 0.0
        self._rot         = 0.0
        self._grado_phase = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        # Zoom oscila: 0.6× (vista completa) → 4× (detalle de bordes fractales)
        self._zoom_phase += (0.038 + features.energia_bajos * 0.020 + abs(geo) * 0.010) * dt
        zoom_norm = 0.5 + 0.5 * math.sin(self._zoom_phase)
        self._zoom = 0.6 + 3.4 * zoom_norm

        # Rotación muy lenta — variedad sin mareo
        self._rot = (self._rot + 0.000055 * dt * 60) % (2 * math.pi)

        # Grado cicla 3→4→5 cada 50s (cambio de simetría)
        self._grado_phase += dt

    @property
    def _grado(self):
        return 3 + int(self._grado_phase / 50.0) % 3

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_zoom',  self._zoom)
        _set(prog, 'u_rot',   self._rot)
        _set(prog, 'u_grado', self._grado)
