"""Laboratorio Jefferson · transcripción de entrevistas para el análisis de la conversación.

App Gradio para Hugging Face Spaces o para correr en el propio equipo:
  1. Transcribir audio con marcas temporales (faster-whisper) y convertir los
     silencios medidos a notación Jefferson: (0.5), (.) y solapamientos [ ].
  2. Editar la transcripción con una paleta de símbolos Jefferson.
  3. Validar la notación (corchetes, °, > <, pausas, enganches).
  4. Exportar a .txt y .docx con líneas numeradas, y a TSV y .eaf para ELAN.

Privacidad: no hay base de datos ni registro de contenidos. El audio subido se
borra después de transcribirlo y los archivos exportados se eliminan del
directorio temporal a los pocos minutos.
"""
import json
import os
import shutil
import tempfile
import time

import gradio as gr
import pandas as pd

# Si el Space usa hardware ZeroGPU, Hugging Face exige una función @spaces.GPU.
# La app corre en CPU: fuera de ZeroGPU esta importación simplemente se omite.
try:
    import spaces

    @spaces.GPU
    def _gpu_noop():
        return None
except ImportError:
    pass

from jefferson.exportar import a_docx, a_eaf, a_tsv, a_txt, alinear_tiempos, tiene_tiempos
from jefferson.pausas import MICROPAUSA, normalizar_pausas
from jefferson.simbolos import REFERENCIA, SIMBOLOS, tabla_simbolos
from jefferson.transcribir import MODELOS, MODOS, transcribir
from jefferson.turnos import Segmento, construir_turnos, leer_transcripcion, numerar, turnos_a_texto
from jefferson.validador import resumen, validar

VERSION = "1.0"
EN_SPACE = bool(os.environ.get("SPACE_ID"))
MAX_MINUTOS = int(os.environ.get("JEFFERSON_MAX_MINUTOS", "20" if EN_SPACE else "0"))
MODELO_DEFECTO = os.environ.get("JEFFERSON_MODELO", "base" if EN_SPACE else "small")
URL_PRESENTACION = "https://investigalab.com/laboratorios/jefferson/"
URL_TALLER = "https://investigalab.com/cursos/entrevistas/#taller-jefferson"
COLS_SEG = ["Inicio (s)", "Fin (s)", "Hablante", "Texto"]
COLS_HALLAZGOS = ["Tipo", "Línea", "Hablante", "Qué revisar"]
DIR_EXPORT = os.path.join(tempfile.gettempdir(), "laboratorio-jefferson")

EJEMPLO = """E: y cuando llegaste a la escuela (0.6) ¿qué encontraste?
(1.4)
P1: bueno (.) lo primero fue el pa:tio >todo estaba lleno< de [gente
E: [mhm
P1: y yo °no sabía para dónde ir° (0,8) la verdad
E: _nadie_ te recibió=
P1: =NADIE ((risas)) .hh fue raro"""

PRIVACIDAD = f"""
<div class="aviso-privacidad">
<strong>Las entrevistas son datos sensibles.</strong> Antes de subir un audio o pegar un texto,
anonimiza nombres, lugares e instituciones, y confirma que el consentimiento informado permite
procesarlo con herramientas digitales. Este laboratorio no guarda audios ni textos: no hay base de
datos, el audio se borra después de transcribirlo y los archivos exportados se eliminan a los pocos
minutos. Aun así, en una instancia pública el procesamiento ocurre en un servidor que no controlas.
Para material que no puede salir de tu equipo, <strong>corre el laboratorio en tu computador</strong>
(instrucciones en la pestaña “Guía y uso local”).{' Esta instancia acepta audios de hasta ' + str(MAX_MINUTOS) + ' minutos.' if MAX_MINUTOS else ''}
</div>
"""

CSS = """
.aviso-privacidad {border-left: 4px solid #992B25; background: #fbf3f2; padding: 12px 16px; border-radius: 6px; line-height: 1.5;}
#editor-jefferson textarea, #vista-numerada textarea {font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; font-size: 14px;}
.paleta button {font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; min-width: 0;}
"""


def _js_insertar(antes, despues):
    """Inserta un símbolo en la posición del cursor del editor, o envuelve la selección."""
    return f"""(...args) => {{
  const ta = document.querySelector('#editor-jefferson textarea');
  if (!ta) return args;
  const antes = {json.dumps(antes)}, despues = {json.dumps(despues)};
  const ini = ta.selectionStart, fin = ta.selectionEnd;
  const sel = ta.value.slice(ini, fin);
  ta.setRangeText(antes + sel + despues, ini, fin, 'end');
  if (!sel && despues) {{ ta.selectionStart = ta.selectionEnd = ini + antes.length; }}
  ta.dispatchEvent(new Event('input', {{bubbles: true}}));
  ta.focus();
  return args;
}}"""


# ---------------------------------------------------------------------------
# 1. Transcribir
# ---------------------------------------------------------------------------
def _rutas(archivos):
    if not archivos:
        return []
    return [a if isinstance(a, str) else a.name for a in archivos]


def _borrar(rutas):
    for r in rutas:
        try:
            os.remove(r)
        except OSError:
            pass


def accion_transcribir(archivos, modo, modelo, idioma, sin_puntuacion, diafonia, progress=gr.Progress()):
    rutas = _rutas(archivos)
    try:
        progress(0.1, desc="Cargando el modelo y transcribiendo…")
        segmentos = transcribir(rutas, MODOS[modo], modelo, idioma, sin_puntuacion, diafonia, MAX_MINUTOS)
    except ValueError as e:
        raise gr.Error(str(e))
    finally:
        _borrar(rutas)  # el audio no se conserva en el servidor
    if not segmentos:
        raise gr.Error("No se detectó habla en el audio.")
    filas = [[round(s.inicio, 2), round(s.fin, 2), s.hablante, s.texto] for s in segmentos]
    hablantes = sorted({s.hablante for s in segmentos})
    msg = (f"{len(segmentos)} segmentos de {len(hablantes)} canal(es). "
           "Revisa la columna Hablante y el texto antes de construir la transcripción.")
    if MODOS[modo] == "un_canal":
        msg += " En modo de un canal todos los segmentos salen como H1: cambia la etiqueta donde cambie quien habla."
    return pd.DataFrame(filas, columns=COLS_SEG), segmentos, None, msg


def accion_renombrar(df, reglas):
    if df is None or len(df) == 0:
        return df
    mapa = {}
    for parte in (reglas or "").replace(";", ",").split(","):
        if "=" in parte:
            viejo, nuevo = (x.strip() for x in parte.split("=", 1))
            if viejo and nuevo:
                mapa[viejo] = nuevo
    df = df.copy()
    df["Hablante"] = df["Hablante"].astype(str).map(lambda h: mapa.get(h.strip(), h.strip()))
    return df


def _segmentos_desde_tabla(df, originales):
    indice = {(round(s.inicio, 2), round(s.fin, 2), s.texto): s for s in (originales or [])}
    segmentos = []
    for _, fila in df.iterrows():
        texto = str(fila["Texto"] or "").strip()
        hablante = str(fila["Hablante"] or "").strip() or "?"
        try:
            ini, fin = float(fila["Inicio (s)"]), float(fila["Fin (s)"])
        except (TypeError, ValueError):
            raise gr.Error("Cada fila necesita inicio y fin en segundos.")
        if not texto:
            continue
        orig = indice.get((round(ini, 2), round(fin, 2), texto))
        # Si el texto no cambió se usan los tiempos por palabra; si lo editaste,
        # las pausas internas se pierden y el texto se toma tal cual.
        palabras = orig.palabras if orig else None
        segmentos.append(Segmento(ini, fin, hablante, texto, palabras))
    return segmentos


def accion_construir(df, originales, umbral, solapamientos):
    if df is None or len(df) == 0:
        raise gr.Error("Primero transcribe un audio.")
    segmentos = _segmentos_desde_tabla(df, originales)
    turnos = construir_turnos(segmentos, umbral=float(umbral), micropausa=MICROPAUSA, solapamientos=solapamientos)
    texto = turnos_a_texto(turnos)
    return texto, turnos, gr.Tabs(selected="editar")


# ---------------------------------------------------------------------------
# 2. Editar y validar
# ---------------------------------------------------------------------------
def accion_validar(texto):
    if not (texto or "").strip():
        return "Pega o genera una transcripción para validarla.", pd.DataFrame(columns=COLS_HALLAZGOS)
    hallazgos = validar(texto)
    filas = [h.como_fila() for h in hallazgos]
    return resumen(hallazgos), pd.DataFrame(filas, columns=COLS_HALLAZGOS)


def accion_pausas(texto):
    corregido, n = normalizar_pausas(texto or "")
    gr.Info(f"Pausas corregidas: {n}." if n else "No había pausas que corregir.")
    return corregido


def accion_vista(texto, ancho):
    turnos = leer_transcripcion(texto)
    return "\n".join(numerar(turnos, int(ancho)))


# ---------------------------------------------------------------------------
# 3. Exportar
# ---------------------------------------------------------------------------
def _limpiar_exportaciones(edad=600):
    if not os.path.isdir(DIR_EXPORT):
        return
    ahora = time.time()
    for nombre in os.listdir(DIR_EXPORT):
        ruta = os.path.join(DIR_EXPORT, nombre)
        try:
            if ahora - os.path.getmtime(ruta) > edad:
                shutil.rmtree(ruta, ignore_errors=True)
        except OSError:
            pass


def accion_exportar(texto, titulo, ancho, medio, turnos_tiempo):
    if not (texto or "").strip():
        raise gr.Error("No hay transcripción para exportar.")
    _limpiar_exportaciones()
    os.makedirs(DIR_EXPORT, exist_ok=True)
    carpeta = tempfile.mkdtemp(dir=DIR_EXPORT)
    turnos = leer_transcripcion(texto)
    ancho = int(ancho)

    rutas = []
    r_txt = os.path.join(carpeta, "transcripcion-jefferson.txt")
    with open(r_txt, "w", encoding="utf-8") as f:
        f.write(a_txt(turnos, titulo, ancho, f"v{VERSION}"))
    rutas.append(r_txt)
    rutas.append(a_docx(turnos, os.path.join(carpeta, "transcripcion-jefferson.docx"), titulo, ancho, f"v{VERSION}"))

    con_tiempos, alineado = alinear_tiempos(turnos, turnos_tiempo)
    r_tsv = os.path.join(carpeta, "transcripcion-elan.tsv")
    with open(r_tsv, "w", encoding="utf-8") as f:
        f.write(a_tsv(con_tiempos))
    rutas.append(r_tsv)

    notas = []
    if alineado and tiene_tiempos(con_tiempos):
        r_eaf = os.path.join(carpeta, "transcripcion.eaf")
        with open(r_eaf, "w", encoding="utf-8") as f:
            f.write(a_eaf(con_tiempos, (medio or "").strip()))
        rutas.append(r_eaf)
        notas.append("Se generó el .eaf con una capa por hablante y los tiempos del audio.")
    else:
        notas.append("No se generó .eaf: el texto no tiene tiempos (fue pegado o cambiaste el orden o el número "
                     "de turnos después de transcribir). El TSV sale sin tiempos; alinéalo en ELAN.")
    errores = [h for h in validar(texto) if h.tipo == "error"]
    if errores:
        notas.append(f"Atención: la notación tiene {len(errores)} error(es). Revísalos en la pestaña de validación.")
    return rutas, " ".join(notas)


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
GUIA_LOCAL = f"""
### Correr el laboratorio en tu equipo

Así el audio y el texto no salen de tu computador. Necesitas Python 3.10 a 3.12.

```bash
git clone <URL del repositorio del laboratorio>
cd laboratorio-jefferson
python3 -m venv .venv
source .venv/bin/activate        # en Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
python app.py
```

Abre la dirección que aparece en la terminal (por lo general http://127.0.0.1:7860).
La primera transcripción descarga el modelo Whisper elegido; después funciona sin conexión.
Localmente no hay límite de duración. Para fijar uno: `JEFFERSON_MAX_MINUTOS=30 python app.py`.

### Qué hace y qué no hace

- Las pausas salen de las marcas temporales de Whisper. Son aproximadas: verifica las que importen para el análisis escuchando el audio, por ejemplo en ELAN.
- Whisper no distingue hablantes. Con un solo canal asignas tú cada segmento; con una voz por canal o por archivo el laboratorio etiqueta H1, H2… y aproxima los solapamientos.
- Alargamientos, entonación, volumen, velocidad, respiraciones y risas se marcan escuchando, con la paleta del editor. El laboratorio no los detecta.
- Por defecto se quita la puntuación ortográfica de Whisper, porque en Jefferson el punto, la coma y la interrogación marcan entonación.

### Formato del texto

Un turno por línea con la etiqueta del hablante: `E: texto`. Las líneas sin etiqueta continúan el turno anterior.
Una línea con solo una pausa, como `(1.4)`, es un silencio entre turnos. El énfasis se escribe `_así_` y en Word sale subrayado.

### Más

- Presentación del laboratorio: {URL_PRESENTACION}
- Taller de transcripción Jefferson: {URL_TALLER}

**Referencia.** {REFERENCIA}
"""

with gr.Blocks(title="Laboratorio Jefferson · Investiga Lab", analytics_enabled=False,
               delete_cache=(600, 900)) as demo:
    gr.Markdown(
        f"# Laboratorio Jefferson · v{VERSION}\n"
        "Transcripción de entrevistas para el análisis de la conversación: del audio a una transcripción "
        "con pausas medidas, revisión de la notación y exportación con líneas numeradas."
    )
    gr.HTML(PRIVACIDAD)

    segmentos_originales = gr.State([])
    turnos_tiempo = gr.State([])

    with gr.Tabs() as pestanas:
        with gr.Tab("1. Transcribir audio", id="audio"):
            with gr.Row():
                with gr.Column(scale=1):
                    archivos = gr.File(label="Audio (wav, mp3, m4a, ogg, flac)", file_count="multiple",
                                       file_types=["audio", ".m4a", ".mp4"])
                    modo = gr.Radio(list(MODOS), value=list(MODOS)[0], label="Cómo está grabada la entrevista")
                    with gr.Row():
                        modelo = gr.Dropdown(MODELOS, value=MODELO_DEFECTO, label="Modelo Whisper",
                                             info="tiny y base son rápidos; small y medium, más precisos y lentos.")
                        idioma = gr.Dropdown([("Español", "es"), ("Detectar", "auto"), ("Inglés", "en"), ("Portugués", "pt")],
                                             value="es", label="Idioma")
                    sin_punt = gr.Checkbox(True, label="Quitar la puntuación ortográfica de Whisper")
                    diafonia = gr.Checkbox(True, label="Descartar voz filtrada de otro canal (modos estéreo y varios archivos)")
                    b_transcribir = gr.Button("Transcribir", variant="primary")
                with gr.Column(scale=2):
                    estado_tr = gr.Markdown("Sube un audio anonimizado o prueba el editor con el ejemplo inventado.")
                    tabla = gr.Dataframe(headers=COLS_SEG, datatype=["number", "number", "str", "str"],
                                         interactive=True, wrap=True, label="Segmentos (editables)",
                                         column_widths=["10%", "10%", "14%", "66%"])
                    with gr.Row():
                        reglas = gr.Textbox(label="Renombrar hablantes", placeholder="H1=E, H2=P1", scale=3)
                        b_renombrar = gr.Button("Aplicar", scale=1)
                    with gr.Row():
                        umbral = gr.Slider(0.05, 0.5, value=0.1, step=0.05, label="Pausa mínima que se marca (s)",
                                           info="Por debajo no se escribe nada; entre este valor y 0.2 s se escribe (.).")
                        solap = gr.Checkbox(True, label="Marcar solapamientos [ ] aproximados")
                    b_construir = gr.Button("Construir transcripción Jefferson →", variant="primary")

        with gr.Tab("2. Editar y validar", id="editar"):
            gr.Markdown("Coloca el cursor o selecciona texto y pulsa un símbolo. Los símbolos dobles envuelven la selección.")
            with gr.Row(elem_classes="paleta"):
                for boton, antes, despues, desc in SIMBOLOS:
                    b = gr.Button(boton, size="sm", min_width=60)
                    b.click(None, None, None, js=_js_insertar(antes, despues))
            editor = gr.Textbox(label="Transcripción (un turno por línea: E: texto)", lines=16,
                                elem_id="editor-jefferson", buttons=["copy"])
            with gr.Row():
                b_ejemplo = gr.Button("Cargar ejemplo inventado", size="sm")
                b_pausas = gr.Button("Corregir formato de pausas", size="sm")
                b_validar = gr.Button("Validar notación", variant="primary", size="sm")
                b_vista = gr.Button("Ver líneas numeradas", size="sm")
            res_val = gr.Markdown()
            hallazgos = gr.Dataframe(headers=COLS_HALLAZGOS, interactive=False, wrap=True, label="Hallazgos",
                                     column_widths=["10%", "8%", "12%", "70%"])
            vista = gr.Textbox(label="Vista numerada", lines=12, interactive=False, elem_id="vista-numerada")

        with gr.Tab("3. Exportar", id="exportar"):
            with gr.Row():
                titulo = gr.Textbox(label="Título del documento", placeholder="Entrevista 03 · fragmento 2 (anonimizada)")
                ancho = gr.Slider(50, 100, value=72, step=1, label="Caracteres por línea")
                medio = gr.Textbox(label="Nombre del archivo de audio para ELAN (opcional)", placeholder="entrevista03.wav",
                                   info="Solo se escribe en el .eaf para que ELAN encuentre el audio en tu equipo.")
            b_exportar = gr.Button("Generar .txt, .docx, .tsv y .eaf", variant="primary")
            nota_exp = gr.Markdown()
            salida = gr.File(label="Archivos", file_count="multiple")

        with gr.Tab("Guía y uso local", id="guia"):
            gr.Dataframe(value=pd.DataFrame(tabla_simbolos(), columns=["Símbolo", "Qué registra"]),
                         interactive=False, label="Símbolos básicos")
            gr.Markdown(GUIA_LOCAL)

    gr.Markdown(
        f"Laboratorio abierto de [Investiga Lab]({URL_PRESENTACION}). Transcripción asistida: la decisión sobre "
        "cada símbolo es del investigador."
    )

    b_transcribir.click(accion_transcribir, [archivos, modo, modelo, idioma, sin_punt, diafonia],
                        [tabla, segmentos_originales, archivos, estado_tr])
    b_renombrar.click(accion_renombrar, [tabla, reglas], tabla)
    b_construir.click(accion_construir, [tabla, segmentos_originales, umbral, solap], [editor, turnos_tiempo, pestanas])
    b_ejemplo.click(lambda: (EJEMPLO, []), None, [editor, turnos_tiempo])
    b_pausas.click(accion_pausas, editor, editor)
    b_validar.click(accion_validar, editor, [res_val, hallazgos])
    b_vista.click(accion_vista, [editor, ancho], vista)
    b_exportar.click(accion_exportar, [editor, titulo, ancho, medio, turnos_tiempo], [salida, nota_exp])


if __name__ == "__main__":
    demo.launch(theme=gr.themes.Soft(), css=CSS)
