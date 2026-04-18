"""
shaders/tunnel.py — Túnel procedural infinito.

Técnica clásica de demoscene: coordenadas polares de la pantalla mapeadas
a UV de túnel (u=ángulo, v=1/radio). Un patrón de ondas sobre (u,v) da
la textura de las paredes. El tiempo avanza v → sensación de vuelo.

Parámetros que evolucionan con el tiempo y el audio:
  _velocidad   : velocidad de avance (bajos la aceleran)
  _twist       : cuánto rota el patrón en profundidad (geo_drift lo mueve)
  _freq_u      : frecuencia angular del patrón
  _freq_v      : frecuencia de profundidad del patrón
  _radio_base  : radio del túnel (bajos lo pulsan)
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class TunnelShader(ShaderBase):

    NOMBRE          = 'tunnel'
    PALETA_SUGERIDA = 'plasma'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_velocidad;
uniform float u_twist;
uniform float u_freq_u;
uniform float u_freq_v;
uniform float u_radio_base;
uniform float u_curva_x;    // desplazamiento de curvatura X (audio)
uniform float u_curva_y;    // desplazamiento de curvatura Y (audio)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Radio puro — se usa SOLO para la coordenada de profundidad.
    // Así u_velocidad siempre empuja hacia adelante sin interferencia del audio.
    float r = length(uv);

    // Curvatura: el audio desplaza el origen del ángulo → el túnel se curva.
    // Afecta qué parte de la pared vemos pero NO la velocidad de avance.
    vec2 uv_curva = uv - vec2(u_curva_x, u_curva_y);
    float a = atan(uv_curva.y, uv_curva.x);

    // Expansión/contracción de las paredes (afecta textura, no profundidad)
    float r_pared = length(uv_curva) / (u_radio_base + u_bajos * 0.40);

    // Coordenada de profundidad: solo depende de r puro → siempre avanza
    float t_v = 0.28 / max(r, 0.01) + u_time * u_velocidad;
    float t_u = a / (2.0 * PI) + u_twist * log(max(r_pared, 0.001));

    // Patrón multi-capa en las paredes
    float p1 = sin(t_u * u_freq_u + u_time * 0.80)
             * cos(t_v * u_freq_v + u_time * 0.35);
    float p2 = sin(t_u * u_freq_u * 1.73 - u_time * 0.55)
             * sin(t_v * u_freq_v * 1.41 + u_time * 0.45);
    float p3 = cos(t_u * u_freq_u * 0.62 + t_v * 0.31 + u_time * 0.25);

    float varianza_w = 0.3 + u_varianza * 0.7;
    float patron = p1 * 0.50 + p2 * 0.30 * varianza_w + p3 * 0.20;

    float t_col = mod(abs(patron)
                    + t_v * 0.04
                    + u_centroide * 0.25
                    + u_pal_offset, 1.0);
    vec3 col = paleta(t_col);

    vec3 col2 = paleta(mod(t_col + 0.5, 1.0));
    col = mix(col, col2, abs(patron) * 0.3 * u_varianza);

    col *= 0.80 + u_rms * 0.70;

    // Solo ocultar el punto singular del centro
    col *= smoothstep(0.0, 0.08, r);

    // Flash de bajo en las paredes cercanas (r_pared pequeño = pared cerca)
    col += paleta(mod(t_col + 0.25, 1.0)) * u_bajos * 0.35
           * max(0.0, 1.0 - r_pared * 1.2);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._velocidad  = 0.65   # velocidad base alta → siempre avanza visiblemente
        self._twist      = 0.40
        self._freq_u     = 7.0
        self._freq_v     = 5.5
        self._radio_base = 1.0
        self._curva_x    = 0.0
        self._curva_y    = 0.0

        self._vel_twist  = 0.004
        self._vel_freq_u = 0.003
        self._vel_freq_v = 0.0025

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)

        geo = ent_out.geo_drift if ent_out else 0.0

        # Velocidad constante elevada: audio solo modula ligeramente (+10-20%)
        # No permitir que el audio reduzca la velocidad por debajo de 0.55
        vel_target = 0.60 + features.energia_bajos * 0.25 + geo * 0.08
        self._velocidad += (vel_target - self._velocidad) * 0.025 * dt * 60
        self._velocidad  = max(0.55, self._velocidad)

        # Curvatura: el bass desplaza el origen del túnel — curvas al ritmo
        curva_amp  = 0.28 + abs(geo) * 0.10
        self._curva_x = curva_amp * math.sin(self._t * 0.31 + features.energia_bajos * 3.0)
        self._curva_y = curva_amp * 0.65 * math.cos(self._t * 0.23 + features.energia_bajos * 2.2)
        # Escalar la amplitud con los propios bajos → curvas solo al golpear
        curva_w      = features.energia_bajos * 0.55 + abs(geo) * 0.20
        self._curva_x *= curva_w
        self._curva_y *= curva_w

        # Twist y frecuencias siguen derivando con entropía
        self._twist += geo * self._vel_twist * dt * 60
        self._twist  = max(-2.5, min(2.5, self._twist))

        self._freq_u += math.sin(self._t * 0.07 + geo) * self._vel_freq_u * dt * 60
        self._freq_v += math.cos(self._t * 0.05 + geo * 0.7) * self._vel_freq_v * dt * 60
        self._freq_u  = max(4.0, min(14.0, self._freq_u))
        self._freq_v  = max(3.0, min(11.0, self._freq_v))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_velocidad',  self._velocidad)
        _set(prog, 'u_twist',      self._twist)
        _set(prog, 'u_freq_u',     self._freq_u)
        _set(prog, 'u_freq_v',     self._freq_v)
        _set(prog, 'u_radio_base', self._radio_base)
        _set(prog, 'u_curva_x',    self._curva_x)
        _set(prog, 'u_curva_y',    self._curva_y)
