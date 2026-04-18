"""
shaders/base.py — Infraestructura común para todos los shaders de fractal.

Cada shader de fractal es un fragment shader fullscreen que recibe los mismos
uniforms base (audio, paleta, tiempo) más uniforms propios de la geometría.

API pública que cada subclase debe implementar:
  NOMBRE     : str   — identificador único
  FRAG       : str   — código GLSL del fragment shader
  actualizar(dt, features, ent_out)  — evoluciona parámetros internos
  bind_uniforms(prog, W, H, gestor_color, features, ent_out)  — asigna uniforms
"""

import math
import numpy as np

# ---------------------------------------------------------------------------
# Vertex shader compartido por todos los modos
# Un quad [-1,1] × [-1,1] cubre la pantalla completa.
# ---------------------------------------------------------------------------

VERT_QUAD = """
#version 330 core
in vec2 in_vert;
out vec2 v_uv;
void main() {
    gl_Position = vec4(in_vert, 0.0, 1.0);
    v_uv = in_vert * 0.5 + 0.5;   // [0, 1] para uso en shaders
}
"""

# ---------------------------------------------------------------------------
# Bloque GLSL inyectado en todos los fragment shaders:
# uniforms de audio, paleta, tiempo, resolución.
# ---------------------------------------------------------------------------

GLSL_UNIFORMS_COMUNES = """
uniform float u_time;
uniform float u_rms;
uniform float u_bajos;
uniform float u_centroide;
uniform float u_varianza;
uniform float u_geo_drift;
uniform vec3  u_pal_a, u_pal_b, u_pal_c, u_pal_d;
uniform float u_pal_offset;
uniform vec2  u_res;
"""

# Función de paleta coseno de Inigo Quilez + boost de saturación ácida.
GLSL_PALETA = """
const float PI = 3.14159265358979323846;

vec3 paleta(float t) {
    vec3 col = clamp(
        u_pal_a + u_pal_b * cos(2.0 * PI * (u_pal_c * t + u_pal_d)),
        0.0, 1.0
    );
    // Boost de saturación: empuja cada color hacia su primario más cercano.
    // Factor 1.9 (reducido de 2.6): colores vivos pero sin quemar la imagen.
    float grey = dot(col, vec3(0.333));
    col = clamp(mix(vec3(grey), col, 1.9), 0.0, 1.0);
    return col;
}
"""


# ---------------------------------------------------------------------------
# Clase base
# ---------------------------------------------------------------------------

class ShaderBase:
    """
    Base de todos los shaders de fractal.

    Subclases deben definir:
      NOMBRE : str  — nombre legible del shader
      FRAG   : str  — fragment shader GLSL completo

    Y sobreescribir:
      actualizar(dt, features, ent_out)      — evolución de parámetros
      bind_uniforms(prog, W, H, gc, f, eo)  — asignación de uniforms propios
    """

    NOMBRE           = 'base'
    FRAG             = ''     # subclases sobreescriben
    PALETA_SUGERIDA  = None   # nombre de paleta temática (str) o None

    def __init__(self):
        self._prog = None    # compilado por RendererShader
        self._t    = 0.0     # tiempo acumulado interno

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def compilar(self, ctx):
        """Compila el shader con el contexto moderngl dado."""
        self._prog = ctx.program(
            vertex_shader=VERT_QUAD,
            fragment_shader=self.FRAG,
        )

    def programa(self):
        return self._prog

    def on_activar(self):
        """Llamado cuando este shader es seleccionado como el activo.
        Las subclases lo sobreescriben para randomizar variantes visuales,
        garantizando que cada iteración del ciclo se vea distinta."""
        pass

    # ------------------------------------------------------------------
    # Métodos a sobreescribir
    # ------------------------------------------------------------------

    def actualizar(self, dt: float, features, ent_out):
        """Evoluciona parámetros internos cada frame."""
        self._t += dt

    def bind_uniforms(self, prog, W: int, H: int,
                      gestor_color, features, ent_out):
        """
        Asigna uniforms al programa GL.
        Llama a bind_base_uniforms() y luego asigna los propios.
        """
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

    # ------------------------------------------------------------------
    # Utilidad compartida
    # ------------------------------------------------------------------

    def _bind_base(self, prog, W, H, gestor_color, features, ent_out):
        """Asigna todos los uniforms comunes de audio, paleta, tiempo."""
        paleta = gestor_color.paleta_interpolada()

        # Escala 0.75 global: reduce brillo reactivo y movimientos bruscos en GLSL.
        _set(prog, 'u_time',       self._t)
        _set(prog, 'u_rms',        features.rms        * 0.75)
        _set(prog, 'u_bajos',      features.energia_bajos * 0.75)
        _set(prog, 'u_centroide',  features.centroide)
        _set(prog, 'u_varianza',   features.varianza_esp)
        _set(prog, 'u_geo_drift',  ent_out.geo_drift if ent_out else 0.0)
        _set(prog, 'u_pal_a',      tuple(float(v) for v in paleta.a))
        _set(prog, 'u_pal_b',      tuple(float(v) for v in paleta.b))
        _set(prog, 'u_pal_c',      tuple(float(v) for v in paleta.c))
        _set(prog, 'u_pal_d',      tuple(float(v) for v in paleta.d))
        _set(prog, 'u_pal_offset', float(gestor_color._offset))
        _set(prog, 'u_res',        (float(W), float(H)))


def _set(prog, nombre, valor):
    """Asigna un uniform ignorando silenciosamente si no existe en el shader."""
    try:
        prog[nombre].value = valor
    except KeyError:
        pass
