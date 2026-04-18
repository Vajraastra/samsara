"""
shaders/menger.py — Vuelo a través de una esponja de Menger.

La esponja de Menger es un fractal 3D obtenido eliminando recursivamente
el centro de cada cara de un cubo. Con 4 iteraciones del DE se aprecia
una estructura arquitectónica de tubos y habitaciones infinitos.

Visualmente más geométrico y rígido que el Mandelbox —
excelente contraste visual cuando alternan en el ciclo.
"""

import math
import random
from .base import ShaderBase, GLSL_UNIFORMS_COMUNES, GLSL_PALETA, _set


class MengerShader(ShaderBase):

    NOMBRE          = 'menger'
    PALETA_SUGERIDA = 'dorado'

    FRAG = """
#version 330 core
#define MAX_STEPS  90
#define MAX_DIST   20.0
#define SURF_DIST  0.003
""" + GLSL_UNIFORMS_COMUNES + """
uniform vec3  u_cam_pos;
uniform vec3  u_cam_dir;
uniform float u_escala;    // escala global del Menger (modifica el zoom)

in vec2 v_uv;
out vec4 f_color;
""" + GLSL_PALETA + """
// ------------------------------------------------------------------
// Estimador de distancia de la esponja de Menger
// Basado en la formulación iterativa IFS estándar.
// ------------------------------------------------------------------
float DE_menger(vec3 z) {
    z *= u_escala;
    float s = 1.0 / u_escala;

    // 4 iteraciones dan suficiente detalle sin exceso de costo
    for (int n = 0; n < 4; n++) {
        z = abs(z);
        // Ordenar coordenadas de mayor a menor
        if (z.x < z.y) z.xy = z.yx;
        if (z.x < z.z) z.xz = z.zx;
        if (z.y < z.z) z.yz = z.zy;

        // IFS: escalar y desplazar
        z = z * 3.0 - vec3(2.0, 2.0, 0.0);
        if (z.z < -1.0) z.z += 2.0;
        s /= 3.0;
    }
    // DE de la caja resultante
    return length(max(abs(z) - vec3(1.0), 0.0)) * s;
}

vec3 normal_menger(vec3 p) {
    float e = 0.003;
    return normalize(vec3(
        DE_menger(p + vec3(e,0,0)) - DE_menger(p - vec3(e,0,0)),
        DE_menger(p + vec3(0,e,0)) - DE_menger(p - vec3(0,e,0)),
        DE_menger(p + vec3(0,0,e)) - DE_menger(p - vec3(0,0,e))
    ));
}

void main() {
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= u_res.x / u_res.y;

    vec3 fwd   = normalize(u_cam_dir);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up    = cross(right, fwd);

    vec3 rd = normalize(fwd * 1.4 + uv.x * right + uv.y * up);
    vec3 ro = u_cam_pos;

    // Ray march — paso conservador (0.55): el DE de Menger puede subestimar
    float t = 0.02;
    int steps = 0;
    for (int i = 0; i < MAX_STEPS; i++) {
        float d = DE_menger(ro + rd * t);
        if (d < SURF_DIST || t > MAX_DIST) { steps = i; break; }
        t += d * 0.55;
        steps = i;
    }

    vec3 col;
    if (t > MAX_DIST) {
        // Fondo colorido — evita pantalla negra cuando la cámara no toca nada
        float t_bg = mod(u_pal_offset + 0.5 + u_time * 0.015, 1.0);
        col = paleta(t_bg) * (0.30 + u_rms * 0.20);
    } else {
        vec3 p = ro + rd * t;
        vec3 n = normal_menger(p);

        // Iluminación: difusa + ambiental
        float diff = max(0.0, dot(n, normalize(vec3(1.0, 1.5, -1.0))));
        float ao   = 1.0 - float(steps) / float(MAX_STEPS);

        // Colores basados en la componente de normal dominante
        // El Menger tiene ejes claros → las caras tienen colores distintos
        float face = abs(n.x) * 0.33 + abs(n.y) * 0.33 + abs(n.z) * 0.34;
        float t_col = mod(
            face + u_pal_offset + u_centroide * 0.30 + t * 0.015,
            1.0
        );
        col = paleta(t_col) * (0.35 + diff * 0.65) * ao;

        // Líneas de aristas: oscurecimiento en ángulos rasantes
        float edge = 1.0 - max(abs(n.x), max(abs(n.y), abs(n.z)));
        col *= 1.0 - edge * 0.6;

        // Brillo reactivo
        col *= 0.55 + u_rms * 0.40;
        col += paleta(mod(t_col + 0.4, 1.0)) * u_bajos * 0.15 * diff;

        // Niebla
        col = mix(col, vec3(0.0), smoothstep(5.0, MAX_DIST, t));
    }

    f_color = vec4(col, 1.0);
}
"""

    def __init__(self):
        super().__init__()
        self._yaw      = 0.0    # rotación horizontal continua
        self._pitch    = 0.0    # inclinación vertical
        self._vel_yaw  = 0.07   # velocidad de giro (rad/s)
        self._yaw_dir  = 1.0    # sentido de giro (+1 o -1)
        self._escala   = 1.0

    def on_activar(self):
        # Ángulo inicial aleatorio — cada activación muestra una perspectiva distinta
        self._yaw     = random.uniform(0.0, 6.2832)
        self._yaw_dir = random.choice([-1.0, 1.0])

    def actualizar(self, dt, features, ent_out):
        super().actualizar(dt, features, ent_out)
        # Velocidad de giro reactiva a los bajos — suave
        vel_target = 0.06 + features.energia_bajos * 0.04
        self._vel_yaw += (vel_target - self._vel_yaw) * 0.010 * dt * 60
        self._vel_yaw  = max(0.04, min(0.12, self._vel_yaw))
        self._yaw    += self._yaw_dir * self._vel_yaw * dt
        # Pitch: cabeceo lento — no sobrepasar ±25°
        self._pitch   = 0.20 * math.sin(self._t * 0.055)
        # Escala oscila suavemente: acerca/aleja el nivel de detalle visible
        esc_target = 1.0 + math.sin(self._t * 0.07) * 0.10
        self._escala += (esc_target - self._escala) * 0.008 * dt * 60
        self._escala  = max(0.88, min(1.12, self._escala))

    def bind_uniforms(self, prog, W, H, gestor_color, features, ent_out):
        self._bind_base(prog, W, H, gestor_color, features, ent_out)

        # Cámara fija en el centro del corredor principal de la esponja de Menger.
        # Los tres corredores axiales se cruzan en el origen → siempre hay espacio abierto.
        # Sin translación = ningún rayo cruza una pared.
        cam_pos = (0.0, 0.0, 0.0)

        # Dirección de visión: esfera unitaria parametrizada por yaw + pitch
        cy = math.cos(self._yaw)
        sy = math.sin(self._yaw)
        cp = math.cos(self._pitch)
        sp = math.sin(self._pitch)
        fwd = (sy * cp, sp, cy * cp)

        _set(prog, 'u_cam_pos', cam_pos)
        _set(prog, 'u_cam_dir', fwd)
        _set(prog, 'u_escala',  self._escala)
