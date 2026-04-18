"""
shaders/lissajous.py — Figuras de Lissajous / Spirograph animadas.

5 curvas de Lissajous superpuestas, cada una renderizada como un trail
luminoso que se "dibuja" continuamente: la punta avanza y la cola se
desvanece, creando la ilusión de un trazo en movimiento.

Técnica (sin estado persistente):
  Para cada píxel, se samplea la curva en N puntos hacia atrás en el
  tiempo. Los puntos recientes son brillantes, los más antiguos se
  apagan gradualmente. El resultado es un trail suave y orgánico.

Las 5 curvas tienen ratios de frecuencia distintos y un offset de
fase basado en el número áureo (φ) para máxima independencia visual.

La figura se estira para llenar la pantalla completa: el eje X se
escala por el aspect ratio para ocupar tanto espacio horizontal como
vertical (sin espacios muertos en las orillas).

Audio:
  RMS        → brillo del trail
  centroide  → fase δ que morphea la figura (0°=8, 90°=ojo, 180°=∞)
  varianza   → pequeño desvío en los ratios → figuras más complejas
  bajos      → pulso de brillo en el trail
  geo_drift  → velocidad de trazado (el lápiz corre o se detiene)
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class LissajousShader(ShaderBase):

    NOMBRE          = 'lissajous'
    PALETA_SUGERIDA = 'nebulosa'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_fa;         // frecuencia eje X (numerador del ratio)
uniform float u_fb;         // frecuencia eje Y (denominador del ratio)
uniform float u_omega;      // velocidad angular de trazado
uniform float u_phase;      // desfase δ entre ejes (0=8, π/2=ojo, π=plano)
uniform float u_scale;      // escala de la figura
uniform float u_line_w;     // ancho del trail (grosor de línea)
uniform float u_trace_step; // step temporal entre muestras del trail

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

#define N_TRACE 320
#define N_CURVES 5

// Posición de la curva de Lissajous en el tiempo t_curve.
// El eje X se estira por el aspect ratio para ocupar toda la pantalla;
// sin esto la figura queda centrada con espacios muertos en los bordes.
vec2 lissajous(float t_curve, float fa, float fb, float phase, float scale) {
    float asp = u_res.x / u_res.y;
    return vec2(sin(fa * t_curve + phase) * scale * asp,
                sin(fb * t_curve)         * scale);
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 col = vec3(0.0);

    // La fase deriva suavemente con el centroide — la figura morphea
    float phase_drift = u_phase + u_centroide * PI * 0.8;

    for (int c = 0; c < N_CURVES; c++) {
        float fc = float(c);

        // Cada curva tiene un ratio ligeramente distinto y un offset de fase
        // basado en φ (número áureo) para máxima separación visual.
        // Incrementos pequeños → curvas relacionadas pero visualmente distintas
        float fa_c    = u_fa + fc * 0.25;
        float fb_c    = u_fb + fc * 0.15;
        float phase_c = phase_drift + fc * 2.39996;  // 2π / φ ≈ 2.39996

        // Desplazamiento de color entre curvas
        float col_base = float(c) / float(N_CURVES);

        // Velocidad del trazado: geo_drift añade variación sutil
        float omega_c = u_omega * (1.0 + fc * 0.07);

        // Tiempo actual de la punta del trazo
        float t_tip = u_time * omega_c;

        for (int i = 0; i < N_TRACE; i++) {
            float fi = float(i);

            // Punto i está a (i * step) atrás en el tiempo respecto a la punta
            float t_pt = t_tip - fi * u_trace_step;

            vec2 pt = lissajous(t_pt, fa_c, fb_c, phase_c, u_scale);

            float d   = length(uv - pt);
            float age = fi / float(N_TRACE);

            // Brillo: máximo en la punta, decae con la edad.
            // Reducido ligeramente respecto a 3 curvas para que las 5 no saturen.
            float bright = exp(-d / u_line_w)
                         * (1.0 - age * age)
                         * (0.32 + u_rms * 0.42 + u_bajos * 0.20);

            // Color: varía a lo largo del trail y entre curvas
            float col_t = mod(t_pt / (2.0 * PI) * 0.4
                            + col_base * 0.35
                            + u_pal_offset
                            + u_centroide * 0.12, 1.0);
            col += paleta(col_t) * bright;
        }
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._fa         = 3.0
        self._fb         = 2.0
        self._omega      = 0.40
        self._phase      = 0.0
        self._scale      = 0.82
        self._line_w     = 0.010
        self._trace_step = 0.022

    def on_activar(self):
        # Ratios de Lissajous clásicos: dan figuras cerradas y elegantes
        ratios = [(1,2), (2,3), (3,4), (3,5), (4,5), (2,5), (1,3)]
        fa, fb = random.choice(ratios)
        self._fa         = float(fa)
        self._fb         = float(fb)
        # Velocidad de trazado: lenta para que se pueda apreciar la figura
        self._omega      = random.choice([0.28, 0.38, 0.50, 0.62])
        # Fase inicial aleatoria → figuras distintas del mismo ratio
        self._phase      = random.uniform(0.0, math.pi)
        # Escala: más grande ahora que el eje X se maneja con aspect ratio
        self._scale      = random.uniform(0.82, 0.94)
        # Grosor: desde hilo fino hasta línea suave
        self._line_w     = random.choice([0.007, 0.010, 0.014, 0.019])
        # Step: más pequeño = trail más denso (más muestras por radian)
        self._trace_step = random.choice([0.016, 0.022, 0.030])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0
        # La varianza espectral añade un pequeño jitter a los ratios
        # → la figura se "tuerce" ligeramente con música compleja
        # (solo en el bind_uniforms, no en el estado interno)
        self._geo = geo

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        # La varianza desvía levemente los ratios → morpheo sutil
        fa_live = self._fa + features.varianza_esp * 0.08
        fb_live = self._fb + features.varianza_esp * 0.05
        # La entropía varía el step → el lápiz se acelera o ralentiza
        geo = getattr(self, '_geo', 0.0)
        step_live = self._trace_step * (1.0 + abs(geo) * 0.15)
        _set(prog, 'u_fa',         fa_live)
        _set(prog, 'u_fb',         fb_live)
        _set(prog, 'u_omega',      self._omega)
        _set(prog, 'u_phase',      self._phase)
        _set(prog, 'u_scale',      self._scale)
        _set(prog, 'u_line_w',     self._line_w)
        _set(prog, 'u_trace_step', step_live)
