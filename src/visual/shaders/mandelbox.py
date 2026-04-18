"""
shaders/mandelbox.py — Vuelo a través de un Mandelbox 3D.

El Mandelbox es una extensión 3D del Mandelbrot con box-folding + sphere-folding.
Se renderiza vía ray marching usando el estimador de distancia (DE).

La cámara viaja por un corredor del Mandelbox, oscilando ligeramente para
revelar la arquitectura infinitamente detallada de sus paredes.

Parámetros clave:
  scale : [-3, -1.5] — controla la "apertura" de los corredores
          valores más negativos → más compacto y cavernoso
          valores más positivos → más abierto y arquitectónico
"""

import math
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MandelboxShader(ShaderBase):

    NOMBRE          = 'mandelbox'
    PALETA_SUGERIDA = 'portal'

    FRAG = """
#version 330 core
#define MAX_STEPS  60
#define MAX_DIST   15.0
#define SURF_DIST  0.004
#define FOLDS       7
""" + GLSL_UNIFORMS_COMUNES + """
uniform float u_scale;
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;   // forward vector
uniform vec3  u_cam_up;

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// ------------------------------------------------------------------
// Estimador de distancia del Mandelbox
// ------------------------------------------------------------------
float DE_mandelbox(vec3 pos) {
    vec3  z  = pos;
    float dr = 1.0;
    float minR = 0.5, fixR = 1.0;

    for (int i = 0; i < FOLDS; i++) {
        // Box fold: refleja componentes fuera de [-1, 1]
        z = clamp(z, -1.0, 1.0) * 2.0 - z;

        // Sphere fold
        float r2 = dot(z, z);
        if (r2 < minR * minR) {
            float t = (fixR * fixR) / (minR * minR);
            z  *= t;
            dr *= t;
        } else if (r2 < fixR * fixR) {
            float t = (fixR * fixR) / r2;
            z  *= t;
            dr *= t;
        }

        z  = z * u_scale + pos;
        dr = dr * abs(u_scale) + 1.0;
    }
    return length(z) / max(abs(dr), 1e-6);
}

// ------------------------------------------------------------------
// Normal por diferencias finitas (para iluminación)
// ------------------------------------------------------------------
vec3 normal_mb(vec3 p) {
    float e = 0.002;
    return normalize(vec3(
        DE_mandelbox(p + vec3(e,0,0)) - DE_mandelbox(p - vec3(e,0,0)),
        DE_mandelbox(p + vec3(0,e,0)) - DE_mandelbox(p - vec3(0,e,0)),
        DE_mandelbox(p + vec3(0,0,e)) - DE_mandelbox(p - vec3(0,0,e))
    ));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    // Construir base ortonormal de la cámara
    vec3 fwd   = normalize(u_cam_dir);
    vec3 right = normalize(cross(fwd, u_cam_up));
    vec3 up    = cross(right, fwd);

    // Dirección del rayo (FOV ~80°)
    vec3 rd = normalize(fwd * 1.3 + uv.x * right + uv.y * up);
    vec3 ro = u_cam_pos;

    // Ray march
    float t = 0.05;
    float d = 0.0;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        d = DE_mandelbox(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) {
            steps = i;
            break;
        }
        t += d * 0.60;   // step conservador: el DE del Mandelbox puede subestimar
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        // Sin colisión: fondo colorido con paleta para evitar pantalla negra
        float t_bg = mod(u_pal_offset + u_centroide * 0.4 + u_time * 0.02, 1.0);
        col = paleta(t_bg) * (0.25 + u_rms * 0.20);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_mb(p);

        // Color basado en la normal + profundidad
        float ao = 1.0 - float(steps) / float(MAX_STEPS);
        float diff = max(0.0, dot(n, -rd));

        // Mezcla de colores: normal como parámetro de paleta
        float t_col = mod(
            dot(n, vec3(0.5)) * 0.5 + 0.5
            + u_pal_offset
            + u_centroide * 0.35
            + t * 0.02,
            1.0
        );
        vec3 col_base = paleta(t_col);
        vec3 col_ao   = paleta(mod(t_col + 0.5, 1.0));
        col = mix(col_ao, col_base, diff) * ao;

        // Brillo reactivo al audio — respuesta suave para evitar pulseo agresivo
        col *= 0.80 + u_rms * 0.40;

        // Pulso de bajos: toque sutil, no flash
        col += paleta(mod(u_pal_offset + 0.25, 1.0)) * u_bajos * 0.12 * diff;

        // Niebla de distancia
        col = mix(col, vec3(0.0), smoothstep(4.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._scale    = -2.10   # escala del Mandelbox
        self._ang_h    = 0.0     # ángulo horizontal de órbita (avanza siempre)
        self._ang_v    = 0.0     # ángulo vertical de órbita (oscila)
        self._vel_orb  = 0.07    # velocidad angular orbital

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        geo = ent_out.geo_drift if ent_out else 0.0

        # Velocidad orbital suave — movimiento predecible alrededor del fractal
        vel_target = 0.035 + features.energia_bajos * 0.025
        self._vel_orb += (vel_target - self._vel_orb) * 0.015 * dt * 60

        # Órbita continua — vertical oscila suavemente (amplitud reducida)
        self._ang_h += self._vel_orb * dt
        self._ang_v  = 0.22 * math.sin(self._t * 0.05 + geo * 0.3)

        # Scale con influencia reducida de geo para evitar cambios bruscos
        scale_target = -2.10 + geo * 0.10 + features.varianza_esp * 0.10
        self._scale += (scale_target - self._scale) * 0.006 * dt * 60
        self._scale  = max(-2.6, min(-1.7, self._scale))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Radio 2.0: orbita en el exterior del fractal.
        # El Mandelbox con scale~-2.1 tiene sus estructuras en r<1.5; desde
        # r=2.0 la cámara siempre está en espacio abierto y ve el fractal
        # como una escultura arquitectónica con corredores visibles.
        r_orb = 2.0
        ch = math.cos(self._ang_h)
        sh = math.sin(self._ang_h)
        sv = math.sin(self._ang_v * 0.5)
        cv = math.sqrt(max(0.0, 1.0 - sv * sv))

        cam_pos = (r_orb * sh * cv, r_orb * sv, r_orb * ch * cv)

        # Mirar siempre al origen donde está el fractal
        mag = math.sqrt(sum(v*v for v in cam_pos))
        fwd = tuple(-v / mag for v in cam_pos)

        _set(prog, 'u_scale',   self._scale)
        _set(prog, 'u_cam_pos', cam_pos)
        _set(prog, 'u_cam_dir', fwd)
        _set(prog, 'u_cam_up',  (0.0, 1.0, 0.0))
