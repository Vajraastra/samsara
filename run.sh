#!/usr/bin/env bash
# run.sh — Script de lanzamiento de Samsara
# Verifica entorno virtual, instala dependencias, y lanza la aplicación.

set -e

PROYECTO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$PROYECTO_DIR/.venv"
REQS="$PROYECTO_DIR/requirements.txt"
MAIN="$PROYECTO_DIR/src/main.py"

echo "============================================"
echo "  Samsara — Visualizador de Fractales"
echo "============================================"
echo ""

# 1. Verificar Python
# Se prefiere Python 3.13 porque moderngl tiene wheels precompilados para esa
# versión — no requiere headers del sistema para compilar extensiones C.
echo "[1/4] Verificando Python..."
if command -v python3.13 &>/dev/null; then
    PYTHON_BIN="python3.13"
elif command -v python3 &>/dev/null; then
    PYTHON_BIN="python3"
else
    echo "ERROR: Python3 no encontrado. Instala Python 3.13 o superior."
    exit 1
fi
PY_VER=$($PYTHON_BIN -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "      Python $PY_VER encontrado ($PYTHON_BIN)."

# 2. Verificar / crear entorno virtual
echo "[2/4] Verificando entorno virtual..."
if [ ! -d "$VENV_DIR" ]; then
    echo "      Creando entorno virtual en $VENV_DIR ..."
    $PYTHON_BIN -m venv "$VENV_DIR"
    echo "      Entorno virtual creado."
else
    echo "      Entorno virtual existente: $VENV_DIR"
fi

# Activar venv
source "$VENV_DIR/bin/activate"

# 3. Verificar / instalar dependencias
echo "[3/4] Verificando dependencias..."
FALTANTES=0

while IFS= read -r linea || [ -n "$linea" ]; do
    # Saltar líneas vacías y comentarios
    [[ -z "$linea" || "$linea" == \#* ]] && continue

    # Extraer nombre del paquete pip (sin versión)
    PKG_NOMBRE=$(echo "$linea" | sed 's/[>=<].*//' | tr '[:upper:]' '[:lower:]')

    # Mapeo nombre-pip → nombre-import (para paquetes que difieren)
    case "$PKG_NOMBRE" in
        pygame-ce)   IMPORT_NAME="pygame" ;;
        sounddevice) IMPORT_NAME="sounddevice" ;;
        numpy)       IMPORT_NAME="numpy" ;;
        *)           IMPORT_NAME="$PKG_NOMBRE" ;;
    esac

    if ! python3 -c "import $IMPORT_NAME" &>/dev/null 2>&1; then
        echo "      Instalando: $linea ..."
        pip install "$linea" --quiet
        FALTANTES=$((FALTANTES + 1))
    fi
done < "$REQS"

if [ "$FALTANTES" -eq 0 ]; then
    echo "      Todas las dependencias están instaladas."
else
    echo "      $FALTANTES dependencia(s) instalada(s)."
fi

# 3b. Intentar instalar dependencias GPU (moderngl — opcional)
GPU_REQS="$PROYECTO_DIR/requirements-gpu.txt"
if [ -f "$GPU_REQS" ]; then
    if ! python3 -c "import moderngl" &>/dev/null 2>&1; then
        echo "[GPU] Intentando instalar moderngl..."
        if pip install -r "$GPU_REQS" --quiet 2>/dev/null; then
            echo "[GPU] moderngl instalado."
        else
            echo "[GPU] moderngl no pudo instalarse — renderer CPU activo."
        fi
    fi
fi

# 3c. Symlinks de libGL/libEGL para moderngl
# moderngl busca "libGL.so" (sin versión); en runtime solo existe "libGL.so.1".
# Creamos symlinks dentro del venv para no tocar el sistema.
GL_LINKS="$VENV_DIR/lib/gl-links"
mkdir -p "$GL_LINKS"
_LINKED=0
for _LIB in GL EGL; do
    _LINK="$GL_LINKS/lib${_LIB}.so"
    if [ ! -e "$_LINK" ]; then
        _SRC=$(ldconfig -p 2>/dev/null \
            | grep "lib${_LIB}\.so\.1 (libc6,x86-64)" \
            | awk -F'=> ' '{print $2}' | head -1)
        if [ -n "$_SRC" ]; then
            ln -sf "$_SRC" "$_LINK"
            _LINKED=$((_LINKED + 1))
        fi
    fi
done
[ "$_LINKED" -gt 0 ] && echo "[GPU] Symlinks GL creados en $GL_LINKS"
export LD_LIBRARY_PATH="$GL_LINKS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

# 4. Lanzar aplicación
echo "[4/4] Iniciando Samsara..."
echo ""
echo "  Controles:"
echo "    ESC / Q  : Salir"
echo "    F        : Fullscreen"
echo "    SPACE    : Cambiar fractal ahora"
echo "    D        : Debug overlay"
echo ""
echo "  Para cambiar la fuente de audio:"
echo "    ./run.sh --reset"
echo ""
echo "============================================"
echo ""

cd "$PROYECTO_DIR"
python3 "$MAIN" "$@"
