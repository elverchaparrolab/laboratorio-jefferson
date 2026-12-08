---
title: Laboratorio Jefferson
emoji: 🎙️
colorFrom: red
colorTo: gray
sdk: gradio
sdk_version: 6.33.0
python_version: "3.12"
app_file: app.py
pinned: false
license: mit
suggested_hardware: cpu-basic
short_description: Transcripción Jefferson para análisis de la conversación
---

# Laboratorio Jefferson · v1.0

Transcripción de entrevistas con el sistema Jefferson para el análisis de la conversación. Parte de los laboratorios abiertos de Investiga Lab.

- **Presentación:** https://investigalab.com/laboratorios/jefferson/
- **Taller de transcripción Jefferson:** https://investigalab.com/cursos/entrevistas/#taller-jefferson
- **App en Hugging Face (pendiente de crear):** https://huggingface.co/spaces/Elvervisual/laboratorio-jefferson

## Qué hace

1. **Transcribe audio con marcas temporales** (Whisper mediante `faster-whisper`) y convierte los silencios medidos a notación Jefferson: pausas `(0.5)`, micropausas `(.)` y, cuando hay una voz por canal o por archivo, solapamientos `[ ]` aproximados. Los segmentos quedan en una tabla editable donde asignas o renombras hablantes.
2. **Editor con paleta de símbolos**: inserta `[ ]`, `=`, `(0.5)`, `(.)`, `:`, `↑ ↓`, `_énfasis_`, `°bajo°`, `>rápido<`, `<lento>`, `.hh`, `hh`, `( )` y `((comentario))` en el cursor o alrededor del texto seleccionado.
3. **Validación de la notación**: corchetes sin pareja, `°` impares, `> <` desbalanceados, pausas mal formadas como `(0,5)` o `(.5)`, paréntesis sin cerrar, enganches `=` sin pareja, solapamientos sin correlato en el turno vecino, líneas sin hablante. Cada hallazgo indica la línea y si es error o aviso.
4. **Exportación**: `.txt` y `.docx` con líneas numeradas al estilo del análisis de la conversación (en Word el énfasis sale subrayado y se agrega la tabla de símbolos), `.tsv` importable en ELAN y `.eaf` con una capa por hablante cuando los turnos tienen tiempos.

## Privacidad

Las entrevistas son datos sensibles. Anonimiza antes de subir un audio o pegar un texto, y confirma que el consentimiento informado lo permite. La app no tiene base de datos ni registro de contenidos: borra el audio después de transcribirlo y elimina los archivos exportados del directorio temporal a los pocos minutos (Gradio limpia además su caché cada 10 minutos). En una instancia pública el procesamiento ocurre en un servidor ajeno; para material que no puede salir de tu equipo, corre la app localmente.

## Uso local

Requiere Python 3.10 a 3.12.

```bash
cd laboratorio-jefferson
python3 -m venv .venv            # o: uv venv -p 3.12 .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                    # abre http://127.0.0.1:7860
```

La primera transcripción descarga el modelo Whisper elegido desde Hugging Face; después funciona sin conexión. Variables opcionales:

- `JEFFERSON_MAX_MINUTOS`: límite de duración del audio (0 = sin límite; en un Space el valor por defecto es 20).
- `JEFFERSON_MODELO`: modelo por defecto (`tiny`, `base`, `small`, `medium`; `small` en local, `base` en un Space).

## Pruebas

```bash
python -m pytest tests
```

Las pruebas usan solo transcripciones inventadas y señales generadas con `numpy`; no incluyen audios ni datos reales.

## Limitaciones

- Las pausas salen de las marcas temporales por palabra de Whisper y son aproximadas; las que importen para el análisis se verifican escuchando el audio (por ejemplo en ELAN).
- Whisper no separa hablantes. Con un solo canal todos los segmentos salen como H1 y se asignan a mano; no se detectan solapamientos porque el reconocedor transcribe una sola voz a la vez.
- Con una voz por canal (estéreo) o por archivo, los solapamientos se marcan por tiempos y su ubicación es aproximada. El filtro de diafonía descarta segmentos que suenan mucho más fuertes en otro canal, pero no sustituye una grabación con buena separación.
- Alargamientos, entonación, volumen, velocidad, respiraciones y risas no se detectan automáticamente: se marcan escuchando, con la paleta del editor. Los enganches `=` tampoco se marcan solos.
- El `.eaf` solo se genera si el texto editado conserva la misma secuencia de hablantes que la transcripción del audio; nunca se inventan tiempos.

## Estructura

- `app.py`: interfaz Gradio.
- `jefferson/pausas.py`: conversión de silencios a `(0.5)` y `(.)`, y corrección de pausas mal escritas.
- `jefferson/turnos.py`: turnos desde segmentos con tiempos, lectura del texto y numeración de líneas.
- `jefferson/validador.py`: validación de la notación.
- `jefferson/exportar.py`: `.txt`, `.docx`, `.tsv` y `.eaf`.
- `jefferson/transcribir.py`: transcripción con `faster-whisper` y filtro de diafonía.
- `jefferson/simbolos.py`: paleta y tabla de símbolos.

## Referencia

Jefferson, G. (2004). Glossary of transcript symbols with an introduction. En G. H. Lerner (Ed.), *Conversation analysis: Studies from the first generation* (pp. 13-31). John Benjamins. https://doi.org/10.1075/pbns.125.02jef
