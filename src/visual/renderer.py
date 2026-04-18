"""
renderer.py — Renderizado con acumulación de densidad + tone mapping.

En lugar de pintar cada punto directamente, se acumula en un buffer
flotante y se aplica tone mapping logarítmico + gamma. Esto produce:
  - Regiones densas brillantes (glow natural)
  - Colores saturados con fondo negro profundo
  - Trail suave por desvanecimiento del buffer acumulado

Inspirado en el algoritmo de flame fractals (Electric Sheep / Apophysis).
"""

import numpy as np
import pygame


class Renderer:

    BRILLO = 8.0        # Escala antes del log — más alto = imagen más brillante
    GAMMA = 1.6         # Corrección de gamma — más alto = sombras más oscuras
    ALPHA_CAMARA = 0.006

    def __init__(self, ancho: int = 1280, alto: int = 720,
                 titulo: str = "Samsara", fullscreen: bool = False):
        self.ancho = ancho
        self.alto = alto
        self.titulo = titulo
        self.fullscreen = fullscreen

        self.pantalla = None
        self.reloj = None

        # Buffer de acumulación flotante (H, W, 3)
        self._acc = None
        self._fade_actual = 0.92    # Qué fracción del buffer persiste por frame

        # Cámara
        self._escala = 0.92
        self._rotacion = 0.0
        self._rotacion_vel = 0.0006

        self._fps_real = 60.0

    def iniciar(self):
        pygame.init()
        flags = pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN

        # Forzar 24-bit para compatibilidad con surfarray.pixels3d
        self.pantalla = pygame.display.set_mode(
            (self.ancho, self.alto), flags, 24
        )
        pygame.display.set_caption(self.titulo)
        pygame.mouse.set_visible(False)

        # Inicializar buffer de acumulación a cero
        self._acc = np.zeros((self.alto, self.ancho, 3), dtype=np.float32)

        self.reloj = pygame.time.Clock()

    def _proyectar(self, xs: np.ndarray, ys: np.ndarray):
        """Convierte coords [-1,1] a píxeles de pantalla con rotación y escala."""
        cos_r = np.cos(self._rotacion)
        sin_r = np.sin(self._rotacion)
        xr = xs * cos_r - ys * sin_r
        yr = xs * sin_r + ys * cos_r

        cx = self.ancho / 2
        cy = self.alto / 2
        # Escala por eje independiente: llena ancho y alto por separado.
        margin   = 0.05
        radio_x  = (self.ancho / 2) * (1.0 - margin) * self._escala
        radio_y  = (self.alto  / 2) * (1.0 - margin) * self._escala

        px = (xr * radio_x + cx).astype(np.int32)
        py = (yr * radio_y + cy).astype(np.int32)
        return px, py

    def dibujar(self, xs: np.ndarray, ys: np.ndarray,
                gestor_color, features=None):
        """
        Acumula la nube de puntos en el buffer y renderiza con tone mapping.
        """
        if features is not None:
            self._actualizar_camara(features)

        px, py = self._proyectar(xs, ys)

        # Filtrar puntos fuera de pantalla
        mask = (px >= 0) & (px < self.ancho) & (py >= 0) & (py < self.alto)
        px, py = px[mask], py[mask]
        if len(px) == 0:
            return

        # Colores en float [0,1]
        colores_f = (
            gestor_color.colorear_puntos(xs[mask], ys[mask])
            .astype(np.float64) / 255.0
        )

        # Índice lineal para bincount
        flat = py.astype(np.int64) * self.ancho + px.astype(np.int64)
        n = self.ancho * self.alto

        # Acumular densidad de color por canal
        frame = np.empty((n, 3), dtype=np.float64)
        for ch in range(3):
            frame[:, ch] = np.bincount(
                flat, weights=colores_f[:, ch], minlength=n
            )

        frame = frame.reshape(self.alto, self.ancho, 3).astype(np.float32)

        # Desvanecer buffer histórico y añadir el frame nuevo
        self._acc *= self._fade_actual
        self._acc += frame

        # Tone mapping: log + gamma
        mapped = np.log1p(self._acc * self.BRILLO) / np.log1p(self.BRILLO)
        mapped = np.power(np.clip(mapped, 0.0, 1.0), 1.0 / self.GAMMA)

        # Volcar al surface (pygame espera W,H,3)
        img_u8 = (mapped * 255).astype(np.uint8)
        pix = pygame.surfarray.pixels3d(self.pantalla)
        np.copyto(pix, img_u8.transpose(1, 0, 2))
        del pix  # Liberar lock

    def _actualizar_camara(self, features):
        a = self.ALPHA_CAMARA

        # Escala: los bajos la respiran levemente
        escala_t = 0.88 + features.energia_bajos * 0.16
        self._escala = self._escala * (1 - a) + escala_t * a

        # Velocidad de rotación: el centroide la modula
        vel_t = 0.0004 + features.centroide * 0.0008
        self._rotacion_vel = self._rotacion_vel * (1 - a) + vel_t * a

        # Fade del buffer: más energía = trail más corto
        fade_t = 0.88 + (1.0 - features.rms) * 0.09
        self._fade_actual = self._fade_actual * 0.98 + fade_t * 0.02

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

    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        flags = pygame.DOUBLEBUF
        if self.fullscreen:
            flags |= pygame.FULLSCREEN
        self.pantalla = pygame.display.set_mode(
            (self.ancho, self.alto), flags, 24
        )
        # Reinicializar acc buffer al cambiar modo
        self._acc = np.zeros((self.alto, self.ancho, 3), dtype=np.float32)
        pygame.mouse.set_visible(not self.fullscreen)

    def limpiar_buffer(self):
        """Reinicia el buffer de acumulación (usar al cambiar fractal)."""
        if self._acc is not None:
            self._acc[:] = 0.0

    def cerrar(self):
        pygame.mouse.set_visible(True)
        pygame.quit()
