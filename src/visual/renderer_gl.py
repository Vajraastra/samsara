"""
renderer_gl.py — Renderer GPU con moderngl.

Reemplaza el pipeline numpy/bincount del renderer CPU por uno completamente
en GPU usando additive blending sobre texturas flotantes.

Pipeline por frame (ping-pong de dos texturas float32 RGBA):
  1. FADE PASS    → quad fullscreen: acc_a * fade → acc_b
  2. POINTS PASS  → GL_POINTS con additive blend (ONE, ONE) → acc_b
                    acc_b = acc_a * fade + puntos_nuevos
  3. TONEMAP PASS → quad fullscreen: log+gamma sobre acc_b → pantalla
  4. SWAP         → acc_a ↔ acc_b

La misma matemática de tone mapping que el renderer CPU:
  mapped = log1p(acc * BRILLO) / log1p(BRILLO)
  output = clamp(mapped, 0, 1) ^ (1/GAMMA)

Expone exactamente la misma API pública que Renderer para ser
intercambiable en main.py sin modificar el loop principal.
"""

import math
import logging

import numpy as np
import pygame

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Shaders (inline para evitar dependencias de path en cualquier entorno)
# ---------------------------------------------------------------------------

_VERT_PUNTOS = """
#version 330 core

in vec2 in_pos;  // coordenadas del fractal en [-1, 1]

uniform float u_rot_cos;
uniform float u_rot_sin;
uniform float u_radio_x;      // escala NDC eje X (llena pantalla)
uniform float u_radio_y;      // escala NDC eje Y (llena pantalla)
uniform float u_punto_size;   // tamaño del punto en píxeles (reactivo al audio)

// Paleta coseno de Inigo Quilez — misma lógica que GestorColor.colorear_puntos()
// color(t) = a + b * cos(2π * (c*t + d))
uniform vec3 u_pal_a;
uniform vec3 u_pal_b;
uniform vec3 u_pal_c;
uniform vec3 u_pal_d;
uniform float u_offset;    // _offset de GestorColor (fase de respiración)

out vec3 v_color;

const float PI = 3.14159265358979323846;

void main() {
    // Rotación 2D
    float xr = in_pos.x * u_rot_cos - in_pos.y * u_rot_sin;
    float yr = in_pos.x * u_rot_sin + in_pos.y * u_rot_cos;

    // Proyección a NDC. Y negado: OpenGL Y+ arriba, pantalla Y+ abajo.
    gl_Position  = vec4(xr * u_radio_x, -yr * u_radio_y, 0.0, 1.0);
    gl_PointSize = u_punto_size;

    // Paleta coseno — coordenadas originales sin distorsión
    float angulo = atan(in_pos.y, in_pos.x) / (2.0 * PI) + 0.5;
    float r      = length(in_pos);
    float t      = mod(angulo * 0.65 + r * 0.35 + u_offset, 1.0);

    v_color = clamp(
        u_pal_a + u_pal_b * cos(2.0 * PI * (u_pal_c * t + u_pal_d)),
        0.0, 1.0
    );
}
"""

_FRAG_PUNTOS = """
#version 330 core

in vec3 v_color;
out vec4 f_color;

void main() {
    // gl_PointCoord va de (0,0) a (1,1) dentro del quad del punto.
    // Convertir a coordenadas [-1,1] relativas al centro.
    vec2 coord = gl_PointCoord * 2.0 - 1.0;
    float d2   = dot(coord, coord);   // distancia al cuadrado desde el centro

    // Clip circular — descarta la esquina del quad del GL_POINT
    if (d2 > 1.0) discard;

    // Falloff suave: 1.0 en el centro, 0.0 en el borde.
    // Con additive blend esto crea halos que se acumulan en regiones densas.
    float alpha = 1.0 - d2;
    f_color = vec4(v_color * alpha, 1.0);
}
"""

_VERT_QUAD = """
#version 330 core

in vec2 in_vert;
out vec2 v_uv;

void main() {
    gl_Position = vec4(in_vert, 0.0, 1.0);
    // UV: de [-1,1] a [0,1]
    v_uv = in_vert * 0.5 + 0.5;
}
"""

_FRAG_FADE = """
#version 330 core

uniform sampler2D acc_tex;
uniform float u_fade;

in vec2 v_uv;
out vec4 f_color;

void main() {
    f_color = texture(acc_tex, v_uv) * u_fade;
}
"""

_FRAG_TONEMAP = """
#version 330 core

uniform sampler2D acc_tex;
uniform float u_brillo;  // 8.0
uniform float u_gamma;   // 1.6

in vec2 v_uv;
out vec4 f_color;

void main() {
    vec3 acc = texture(acc_tex, v_uv).rgb;

    // Tone mapping logarítmico — idéntico al renderer CPU:
    //   mapped = log1p(acc * BRILLO) / log1p(BRILLO)
    // GLSL log() = logaritmo natural → log1p(x) = log(1 + x)
    float log_b = log(1.0 + u_brillo);
    vec3 mapped = log(1.0 + acc * u_brillo) / log_b;
    mapped = clamp(mapped, 0.0, 1.0);

    // Corrección gamma: pow(mapped, 1/gamma)
    mapped = pow(mapped, vec3(1.0 / u_gamma));

    f_color = vec4(mapped, 1.0);
}
"""


# ---------------------------------------------------------------------------
# Clase principal
# ---------------------------------------------------------------------------

class RendererGL:
    """
    Renderer GPU que expone la misma API que Renderer (pygame/CPU).
    Requiere moderngl instalado y un contexto OpenGL 3.3 Core.
    """

    BRILLO       = 6.0        # reducido: los halos suman más, evita saturación
    GAMMA        = 1.5
    PUNTO_SIZE   = 3.0        # píxeles de diámetro (se modula con el bajo)
    ALPHA_CAMARA = 0.006
    _MAX_PUNTOS  = 600_000    # headroom sobre el máximo esperado (500k)

    def __init__(self, ancho: int = 1280, alto: int = 720,
                 titulo: str = "Samsara", fullscreen: bool = False):
        self.ancho      = ancho
        self.alto       = alto
        self.titulo     = titulo
        self.fullscreen = fullscreen

        # pantalla es siempre None con OPENGL window — main.py lo verifica
        # antes de intentar blits de debug.
        self.pantalla   = None
        self.reloj      = None

        # Estado de cámara — mismos valores por defecto que Renderer
        self._fade_actual  = 0.97   # más lento → más historia → estructura más densa
        self._escala       = 0.92
        self._rotacion     = 0.0
        self._rotacion_vel = 0.0006
        self._fps_real     = 60.0

        # Objetos GL (se crean en iniciar())
        self._ctx              = None
        self._prog_puntos      = None
        self._prog_fade        = None
        self._prog_tonemap     = None
        self._vbo              = None
        self._vao_puntos       = None
        self._vbo_quad         = None
        self._vao_quad_fade    = None
        self._vao_quad_tonemap = None
        self._acc_a            = None
        self._acc_b            = None
        self._fbo_a            = None
        self._fbo_b            = None

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def iniciar(self):
        """Crea ventana OpenGL, contexto moderngl y todos los recursos GL."""
        import moderngl

        pygame.init()

        # Solicitar OpenGL 3.3 Core antes de crear la ventana
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_PROFILE_MASK,
            pygame.GL_CONTEXT_PROFILE_CORE)

        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN

        pygame.display.set_mode((self.ancho, self.alto), flags)
        pygame.display.set_caption(self.titulo)
        pygame.mouse.set_visible(False)

        # Crear contexto moderngl ligado a la ventana SDL activa
        self._ctx = moderngl.create_context()
        self._ctx.viewport = (0, 0, self.ancho, self.alto)
        # PROGRAM_POINT_SIZE permite que gl_PointSize en el vertex shader
        # controle el tamaño de los GL_POINTS (requerido en Core Profile)
        self._ctx.enable(moderngl.PROGRAM_POINT_SIZE)

        self._init_shaders()
        self._init_buffers()
        self.reloj = pygame.time.Clock()

        log.info(
            f"RendererGL iniciado — {self.ancho}×{self.alto} "
            f"| OpenGL {self._ctx.info.get('GL_VERSION', '?')} "
            f"| {self._ctx.info.get('GL_RENDERER', '?')}"
        )

    def cerrar(self):
        if self._ctx is not None:
            self._ctx.release()
            self._ctx = None
        pygame.mouse.set_visible(True)
        pygame.quit()

    # ------------------------------------------------------------------
    # Inicialización interna
    # ------------------------------------------------------------------

    def _init_shaders(self):
        ctx = self._ctx
        self._prog_puntos  = ctx.program(
            vertex_shader=_VERT_PUNTOS,
            fragment_shader=_FRAG_PUNTOS,
        )
        self._prog_fade    = ctx.program(
            vertex_shader=_VERT_QUAD,
            fragment_shader=_FRAG_FADE,
        )
        self._prog_tonemap = ctx.program(
            vertex_shader=_VERT_QUAD,
            fragment_shader=_FRAG_TONEMAP,
        )
        # Pre-fijar uniforms constantes del tone mapper
        self._prog_tonemap['u_brillo'].value    = self.BRILLO
        self._prog_tonemap['u_gamma'].value     = self.GAMMA
        # Tamaño inicial del punto (se modula con audio cada frame en dibujar())
        self._prog_puntos['u_punto_size'].value = self.PUNTO_SIZE

    def _init_buffers(self):
        import moderngl
        ctx = self._ctx
        W, H = self.ancho, self.alto

        # --- VBO dinámico para puntos ---
        # Solo posición (x, y): colores calculados en el vertex shader.
        # 2 floats × 4 bytes × MAX_PUNTOS
        self._vbo = ctx.buffer(reserve=self._MAX_PUNTOS * 2 * 4)
        self._vao_puntos = ctx.vertex_array(
            self._prog_puntos,
            [(self._vbo, '2f', 'in_pos')],
        )

        # --- Quad de pantalla completa (NDC -1..1) como TRIANGLE_STRIP ---
        quad = np.array([
            -1.0, -1.0,
             1.0, -1.0,
            -1.0,  1.0,
             1.0,  1.0,
        ], dtype=np.float32)
        self._vbo_quad = ctx.buffer(quad.tobytes())

        # Dos VAOs para el quad: uno por programa (ligar in_vert por nombre)
        self._vao_quad_fade = ctx.vertex_array(
            self._prog_fade,
            [(self._vbo_quad, '2f', 'in_vert')],
        )
        self._vao_quad_tonemap = ctx.vertex_array(
            self._prog_tonemap,
            [(self._vbo_quad, '2f', 'in_vert')],
        )

        # --- Texturas de acumulación (ping-pong, float32 RGBA) ---
        self._acc_a = ctx.texture((W, H), components=4, dtype='f4')
        self._acc_b = ctx.texture((W, H), components=4, dtype='f4')
        for tex in (self._acc_a, self._acc_b):
            # NEAREST: sin interpolación en el quad de tone mapping
            tex.filter = (moderngl.NEAREST, moderngl.NEAREST)

        # --- Framebuffers ligados a cada textura ---
        self._fbo_a = ctx.framebuffer(color_attachments=[self._acc_a])
        self._fbo_b = ctx.framebuffer(color_attachments=[self._acc_b])

        # Limpiar ambas texturas a negro
        self.limpiar_buffer()

    # ------------------------------------------------------------------
    # Loop principal
    # ------------------------------------------------------------------

    def dibujar(self, xs: np.ndarray, ys: np.ndarray,
                gestor_color, features=None):
        """
        Pipeline GPU completo para un frame.
        Misma firma que Renderer.dibujar().
        """
        import moderngl

        if features is not None:
            self._actualizar_camara(features)

        if len(xs) == 0:
            return

        ctx = self._ctx
        W, H = self.ancho, self.alto
        n = min(len(xs), self._MAX_PUNTOS)

        # ----------------------------------------------------------
        # 1. VBO: solo (x, y) — colores calculados en el vertex shader
        # ----------------------------------------------------------
        # np.stack es más rápido que column_stack para arrays ya contiguos
        xy = np.ascontiguousarray(
            np.stack([xs[:n], ys[:n]], axis=1), dtype=np.float32
        )
        self._vbo.write(xy.tobytes())

        # ----------------------------------------------------------
        # 2. Uniforms de paleta coseno (GestorColor → shader)
        # ----------------------------------------------------------
        paleta = gestor_color.paleta_interpolada()
        p = self._prog_puntos
        p['u_pal_a'].value = tuple(float(v) for v in paleta.a)
        p['u_pal_b'].value = tuple(float(v) for v in paleta.b)
        p['u_pal_c'].value = tuple(float(v) for v in paleta.c)
        p['u_pal_d'].value = tuple(float(v) for v in paleta.d)
        p['u_offset'].value = float(gestor_color._offset)

        # Tamaño de punto reactivo al bajo — pulsa visualmente en golpes de batería
        energia_bajos = features.energia_bajos if features is not None else 0.0
        p['u_punto_size'].value = self.PUNTO_SIZE + energia_bajos * 2.5

        # ----------------------------------------------------------
        # 3. Uniforms de cámara para el vertex shader
        # ----------------------------------------------------------
        cos_r  = math.cos(self._rotacion)
        sin_r  = math.sin(self._rotacion)
        # Escala NDC directa por eje: llena ancho y alto de pantalla
        # independientemente. Los fractales están normalizados por eje en [-1,1]
        # por sus generadores, así que esta proyección es correcta para 16:9.
        margin  = 0.05  # margen del 5% en cada borde
        radio_x = (1.0 - margin) * self._escala
        radio_y = (1.0 - margin) * self._escala

        self._prog_puntos['u_rot_cos'].value = cos_r
        self._prog_puntos['u_rot_sin'].value = sin_r
        self._prog_puntos['u_radio_x'].value = radio_x
        self._prog_puntos['u_radio_y'].value = radio_y

        # ----------------------------------------------------------
        # 4. FADE PASS: acc_a × fade → acc_b
        # ----------------------------------------------------------
        self._fbo_b.use()
        ctx.viewport = (0, 0, W, H)
        ctx.disable(moderngl.BLEND)
        self._acc_a.use(location=0)
        self._prog_fade['acc_tex'].value  = 0
        self._prog_fade['u_fade'].value   = self._fade_actual
        self._vao_quad_fade.render(moderngl.TRIANGLE_STRIP)

        # ----------------------------------------------------------
        # 5. POINTS PASS: acumular puntos sobre acc_b (additive blend)
        # ----------------------------------------------------------
        ctx.enable(moderngl.BLEND)
        ctx.blend_equation = moderngl.FUNC_ADD       # GL_FUNC_ADD
        ctx.blend_func = (moderngl.ONE, moderngl.ONE)  # src=ONE, dst=ONE
        self._vao_puntos.render(moderngl.POINTS, vertices=n)
        ctx.disable(moderngl.BLEND)

        # ----------------------------------------------------------
        # 6. TONEMAP PASS: acc_b → framebuffer por defecto (ventana)
        # ----------------------------------------------------------
        ctx.screen.use()
        ctx.viewport = (0, 0, W, H)
        self._acc_b.use(location=0)
        self._prog_tonemap['acc_tex'].value = 0
        self._vao_quad_tonemap.render(moderngl.TRIANGLE_STRIP)

        # ----------------------------------------------------------
        # 7. SWAP ping-pong
        # ----------------------------------------------------------
        self._acc_a, self._acc_b = self._acc_b, self._acc_a
        self._fbo_a, self._fbo_b = self._fbo_b, self._fbo_a

    def avanzar_rotacion(self, dt: float):
        self._rotacion += self._rotacion_vel * dt * 60

    def flip(self):
        pygame.display.flip()

    def tick(self, fps: int = 60) -> float:
        ms = self.reloj.tick(fps)
        self._fps_real = 1000.0 / max(ms, 1)
        return ms / 1000.0

    def fps(self) -> float:
        return self._fps_real

    def procesar_eventos(self) -> bool:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    return False
                if event.key == pygame.K_f:
                    self._toggle_fullscreen()
        return True

    def limpiar_buffer(self):
        """Reinicia ambas texturas de acumulación a negro."""
        if self._acc_a is None:
            return
        zeros = np.zeros((self.alto, self.ancho, 4), dtype=np.float32)
        data = zeros.tobytes()
        self._acc_a.write(data)
        self._acc_b.write(data)

    # ------------------------------------------------------------------
    # Cámara (idéntica al renderer CPU)
    # ------------------------------------------------------------------

    def _actualizar_camara(self, features):
        a = self.ALPHA_CAMARA
        escala_t = 0.88 + features.energia_bajos * 0.16
        self._escala = self._escala * (1 - a) + escala_t * a
        vel_t = 0.0004 + features.centroide * 0.0008
        self._rotacion_vel = self._rotacion_vel * (1 - a) + vel_t * a
        # fade oscila entre 0.94 (audio fuerte, trail corto) y 0.98 (silencio, trail largo)
        fade_t = 0.94 + (1.0 - features.rms) * 0.04
        self._fade_actual = self._fade_actual * 0.98 + fade_t * 0.02

    # ------------------------------------------------------------------
    # Fullscreen
    # ------------------------------------------------------------------

    def _toggle_fullscreen(self):
        """
        Cambiar fullscreen con contexto GL requiere recrear la ventana
        y todos los recursos GL ligados a ella.
        """
        import moderngl

        self.fullscreen = not self.fullscreen

        # Liberar contexto GL actual antes de destruir la ventana
        if self._ctx is not None:
            self._ctx.release()
            self._ctx = None

        # Recrear ventana
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN
        pygame.display.set_mode((self.ancho, self.alto), flags)
        pygame.mouse.set_visible(not self.fullscreen)

        # Recrear contexto y recursos GL
        self._ctx = moderngl.create_context()
        self._ctx.viewport = (0, 0, self.ancho, self.alto)
        self._ctx.enable(moderngl.PROGRAM_POINT_SIZE)
        self._init_shaders()
        self._init_buffers()
        # limpiar_buffer() ya es llamado dentro de _init_buffers()
