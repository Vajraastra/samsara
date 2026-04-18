"""
shaders/plasma.py — Plasma clásico de demoscene.

Suma de 4 ondas sinusoidales con frecuencias irracionales que produce
patrones orgánicos fluidos — nunca se repite, nunca es agresivo.

Técnica: la mezcla de sin(x*f + t), sin(y*g + t), sin((x+y)*h + t)
y sin(sqrt(x²+y²)*k + t) crea un campo de valores suaves que se
mapea directamente a la paleta de colores.

La frecuencia de tiempo es muy lenta para mantener la experiencia
relajante. Las 4 ondas tienen velocidades ligeramente distintas
(ratios irracionales) para evitar la periodicidad visible.

Audio:
  RMS        → brillo del campo
  centroide  → desplazamiento del offset de paleta (colores cálidos/fríos)
  varianza   → mezcla de componentes simples vs complejos
  geo_drift  → desplazamiento espacial del campo (como corrientes de agua)
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class PlasmaShader(ShaderBase):

    NOMBRE          = 'plasma'
    PALETA_SUGERIDA = 'plasma'

    FRAG = """
#version 330 core
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_freq;      // escala de frecuencia espacial (blobs grandes vs pequeños)
uniform float u_tspeed;    // velocidad de evolución temporal
uniform vec2  u_offset;    // desplazamiento del campo (geo_drift)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Desplazamiento suave por entropía (como corrientes en el plasma)
    vec2 p = uv + u_offset;

    float t = u_time * u_tspeed;

    // 4 ondas con ratios de frecuencia irracionales → nunca hay periodicidad visible
    float v  = 0.0;
    v += sin(p.x * u_freq           + t * 0.700);
    v += sin(p.y * u_freq * 1.3100  + t * 0.530);
    v += sin((p.x * 0.707 + p.y * 0.707) * u_freq * 0.890 + t * 0.610);
    v += sin(sqrt(p.x*p.x + p.y*p.y) * u_freq * 1.170 + t * 0.430);

    // Componente adicional modulada por varianza espectral:
    // con mucha varianza (música compleja) aparece una quinta onda de detalle
    float detail = sin(p.x * u_freq * 2.150 - p.y * u_freq * 1.610 + t * 0.250);
    v = v * 0.25 + detail * 0.07 * u_varianza;

    // Normalizar a [0, 1] y mapear a paleta
    float t_col = mod(v + 0.5
                    + u_pal_offset
                    + u_centroide * 0.18, 1.0);
    vec3 col = paleta(t_col) * (0.75 + u_rms * 0.45);

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._freq    = 2.5
        self._tspeed  = 0.28
        self._off_x   = 0.0
        self._off_y   = 0.0

    def on_activar(self):
        # Frecuencias bajas = blobs grandes y fluidos (más relajante)
        # Frecuencias altas = textura fina y activa
        self._freq   = random.choice([1.5, 2.0, 2.8, 3.8, 5.0])
        # Velocidad temporal: siempre lenta
        self._tspeed = random.choice([0.18, 0.24, 0.32, 0.40])
        self._off_x  = 0.0
        self._off_y  = 0.0

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0
        # Corrientes suaves que desplazan el campo — nunca brusco
        self._off_x += math.sin(self._t * 0.09 + geo * 1.2) * 0.005 * dt * 60
        self._off_y += math.cos(self._t * 0.07)              * 0.004 * dt * 60
        # Mantener acotado para que el campo no derive infinitamente
        self._off_x = max(-1.5, min(1.5, self._off_x))
        self._off_y = max(-1.5, min(1.5, self._off_y))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)
        _set(prog, 'u_freq',   self._freq)
        _set(prog, 'u_tspeed', self._tspeed)
        _set(prog, 'u_offset', (self._off_x, self._off_y))
