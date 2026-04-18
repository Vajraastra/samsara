"""
audio/mood_selector.py — Selector interactivo de mood visual para Samsara.

Al iniciar, muestra los 5 moods disponibles con su descripción y paletas.
El mood guardado en config.json se pre-selecciona como opción por defecto
(Enter para aceptar sin escribir nada).

Cada mood agrupa paletas cromáticamente afines y define el rango de
micro-variación por audio — qué tanto pueden derivar los colores al ritmo
de la música dentro del grupo.
"""

import json
import logging
import os

log = logging.getLogger(__name__)

# Importar MOODS y PALETAS aquí para mantener la lógica de presentación
# separada de color.py
from src.visual.color import MOODS, LISTA_MOODS


def _linea(char='─', ancho=56):
    return char * ancho


def seleccionar(mood_previo: str = None) -> str:
    """
    Muestra el selector de mood en terminal y retorna el nombre del mood elegido.

    mood_previo: nombre del mood guardado en config.json (se pre-selecciona).
    Retorna siempre un nombre de mood válido (nunca None).
    """
    moods_lista = LISTA_MOODS   # orden estable: psicodelico, cosmico, calor, bosque, electrico

    print()
    print(_linea('═'))
    print('  Samsara — Selecciona el mood visual')
    print(_linea('═'))
    print()

    for idx, nombre in enumerate(moods_lista, start=1):
        mood    = MOODS[nombre]
        paletas = ', '.join(mood['paletas'])
        previo  = '  <-- ultimo usado' if nombre == mood_previo else ''
        print(f"  [{idx}]  {mood['nombre']:14s}  {mood['descripcion']}{previo}")
        print(f"        paletas: {paletas}")
        print()

    # Índice por defecto: el guardado, o 1 si no hay
    idx_default = 1
    if mood_previo and mood_previo in moods_lista:
        idx_default = moods_lista.index(mood_previo) + 1

    print(_linea())
    try:
        respuesta = input(
            f"  Seleccion [1-{len(moods_lista)}] (Enter = [{idx_default}] {MOODS[moods_lista[idx_default-1]]['nombre']}): "
        ).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return moods_lista[idx_default - 1]

    if respuesta == '':
        elegido = moods_lista[idx_default - 1]
    else:
        try:
            n = int(respuesta)
            if 1 <= n <= len(moods_lista):
                elegido = moods_lista[n - 1]
            else:
                print(f"  Opcion invalida — usando [{idx_default}]")
                elegido = moods_lista[idx_default - 1]
        except ValueError:
            print(f"  Entrada no reconocida — usando [{idx_default}]")
            elegido = moods_lista[idx_default - 1]

    print(f"\n  Mood seleccionado: {MOODS[elegido]['nombre']}")
    print(f"  Descripcion:       {MOODS[elegido]['descripcion']}")
    print(_linea('─'))
    print()

    log.info(f"Mood elegido: {elegido}")
    return elegido


def cargar_mood(config_path: str) -> str | None:
    """Lee el mood guardado en config.json. Retorna None si no existe."""
    try:
        with open(config_path) as f:
            data = json.load(f)
        return data.get('mood', None)
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return None


def guardar_mood(config_path: str, mood: str):
    """Escribe el mood en config.json, preservando las demás claves."""
    datos = {}
    try:
        with open(config_path) as f:
            datos = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    datos['mood'] = mood

    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    with open(config_path, 'w') as f:
        json.dump(datos, f, indent=2)
