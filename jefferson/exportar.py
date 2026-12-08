"""Exportación de la transcripción: .txt y .docx numerados, TSV y .eaf para ELAN.

- .txt: líneas numeradas en texto plano, listas para citar en el análisis.
- .docx: las mismas líneas en fuente monoespaciada, con el énfasis _así_ como
  subrayado real, metadatos de trazabilidad y la tabla de símbolos.
- .tsv: una fila por turno (hablante, inicio, fin, duración, texto). ELAN lo
  importa desde Archivo > Importar > Texto CSV / delimitado por tabulaciones.
- .eaf: documento ELAN básico con una capa (tier) por hablante. Solo se genera
  si los turnos tienen tiempos; nunca se inventan tiempos.
"""
import csv
import datetime as dt
import io
import re
from xml.sax.saxutils import escape

from .simbolos import REFERENCIA, tabla_simbolos
from .turnos import Turno, numerar

HERRAMIENTA = "Laboratorio Jefferson · Investiga Lab"
MIME = {"wav": "audio/x-wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "video/mp4", "ogg": "audio/ogg", "flac": "audio/flac"}


def _ahora():
    return dt.datetime.now().astimezone().replace(microsecond=0)


def cabecera(titulo="", version=""):
    fecha = _ahora().strftime("%Y-%m-%d %H:%M")
    lineas = [
        f"# {titulo or 'Transcripción con el sistema Jefferson'}",
        f"# Exportado: {fecha} · {HERRAMIENTA}{(' ' + version) if version else ''}",
        "# Transcripción asistida: revisa tiempos, pausas y solapamientos contra el audio.",
        "# Convenciones: Jefferson (2004). Énfasis en texto plano: _palabra_.",
    ]
    return lineas


def a_txt(turnos, titulo="", ancho=72, version=""):
    return "\n".join(cabecera(titulo, version) + [""] + numerar(turnos, ancho)) + "\n"


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------
ENFASIS = re.compile(r"_([^_\n]+)_")


def _parrafo_con_enfasis(doc, texto, fuente):
    from docx.shared import Pt

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    pos = 0
    for m in ENFASIS.finditer(texto):
        if m.start() > pos:
            r = p.add_run(texto[pos:m.start()])
            r.font.name, r.font.size = fuente, Pt(10)
        r = p.add_run(m.group(1))
        r.font.name, r.font.size = fuente, Pt(10)
        r.underline = True
        pos = m.end()
    if pos < len(texto):
        r = p.add_run(texto[pos:])
        r.font.name, r.font.size = fuente, Pt(10)
    return p


def a_docx(turnos, ruta, titulo="", ancho=72, version=""):
    """Guarda un .docx con líneas numeradas. El énfasis _así_ pasa a subrayado."""
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    fecha = _ahora()
    props = doc.core_properties
    props.title = titulo or "Transcripción con el sistema Jefferson"
    props.subject = "Transcripción para análisis de la conversación"
    props.comments = f"Generado con {HERRAMIENTA} {version}".strip()
    props.author = ""
    props.last_modified_by = ""

    doc.add_heading(props.title, level=1)
    meta = doc.add_paragraph()
    meta.add_run(f"Exportado: {fecha.strftime('%Y-%m-%d %H:%M')} · {HERRAMIENTA} {version}".strip()).italic = True
    doc.add_paragraph(
        "Transcripción asistida: los tiempos, las pausas y los solapamientos calculados "
        "automáticamente son aproximados y deben revisarse escuchando el audio."
    )

    fuente = "Courier New"
    for linea in numerar(turnos, ancho):
        _parrafo_con_enfasis(doc, linea, fuente)

    doc.add_heading("Símbolos usados", level=2)
    tabla = doc.add_table(rows=1, cols=2)
    tabla.style = "Table Grid"
    tabla.rows[0].cells[0].text = "Símbolo"
    tabla.rows[0].cells[1].text = "Qué registra"
    for simbolo, desc in tabla_simbolos():
        fila = tabla.add_row().cells
        fila[0].text = simbolo
        fila[1].text = desc
        for run in fila[0].paragraphs[0].runs:
            run.font.name, run.font.size = fuente, Pt(10)
    doc.add_paragraph()
    doc.add_paragraph(f"Referencia: {REFERENCIA}")
    doc.save(ruta)
    return ruta


# ---------------------------------------------------------------------------
# Tiempos y ELAN
# ---------------------------------------------------------------------------
def alinear_tiempos(turnos_texto, turnos_tiempo):
    """Copia los tiempos de los turnos calculados desde el audio a los del texto editado.

    Solo lo hace si la secuencia de hablantes coincide turno a turno (sin contar
    silencios). Si el texto cambió de estructura, devuelve (turnos, False) sin
    tiempos: así nunca se atribuyen tiempos a turnos que no corresponden.
    """
    habla_txt = [t for t in turnos_texto if not t.es_silencio]
    habla_tmp = [t for t in (turnos_tiempo or []) if not t.es_silencio]
    if not habla_tmp or len(habla_txt) != len(habla_tmp):
        return turnos_texto, False
    if any(a.hablante != b.hablante for a, b in zip(habla_txt, habla_tmp)):
        return turnos_texto, False
    resultado = []
    for a, b in zip(habla_txt, habla_tmp):
        resultado.append(Turno(a.hablante, a.texto, b.inicio, b.fin, a.linea))
    return resultado, True


def a_tsv(turnos):
    """Una fila por turno de habla. Los tiempos quedan vacíos si no se conocen."""
    salida = io.StringIO()
    w = csv.writer(salida, delimiter="\t", lineterminator="\n")
    w.writerow(["hablante", "inicio_s", "fin_s", "duracion_s", "texto"])
    for t in turnos:
        if t.es_silencio:
            continue
        if t.inicio is not None and t.fin is not None:
            w.writerow([t.hablante, f"{t.inicio:.3f}", f"{t.fin:.3f}", f"{t.fin - t.inicio:.3f}", t.texto])
        else:
            w.writerow([t.hablante, "", "", "", t.texto])
    return salida.getvalue()


def tiene_tiempos(turnos):
    habla = [t for t in turnos if not t.es_silencio]
    return bool(habla) and all(t.inicio is not None and t.fin is not None for t in habla)


def a_eaf(turnos, medio=""):
    """Documento ELAN (EAF 3.0) con una capa por hablante.

    `medio` es el nombre del archivo de audio a vincular (opcional). Lanza
    ValueError si algún turno no tiene tiempos.
    """
    if not tiene_tiempos(turnos):
        raise ValueError("El .eaf necesita tiempos en todos los turnos; transcribe desde audio o exporta el TSV.")
    habla = [t for t in turnos if not t.es_silencio]
    hablantes = []
    for t in habla:
        if t.hablante not in hablantes:
            hablantes.append(t.hablante)

    slots, anotaciones = [], {h: [] for h in hablantes}
    for n, t in enumerate(habla, start=1):
        ini_ms = int(round(t.inicio * 1000))
        fin_ms = max(int(round(t.fin * 1000)), ini_ms + 1)
        s1, s2 = f"ts{2 * n - 1}", f"ts{2 * n}"
        slots.append((s1, ini_ms))
        slots.append((s2, fin_ms))
        anotaciones[t.hablante].append((f"a{n}", s1, s2, t.texto))

    fecha = _ahora().isoformat()
    x = ['<?xml version="1.0" encoding="UTF-8"?>']
    x.append(
        f'<ANNOTATION_DOCUMENT AUTHOR="" DATE="{fecha}" FORMAT="3.0" VERSION="3.0" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'xsi:noNamespaceSchemaLocation="http://www.mpi.nl/tools/elan/EAFv3.0.xsd">'
    )
    x.append('  <HEADER MEDIA_FILE="" TIME_UNITS="milliseconds">')
    if medio:
        nombre = escape(medio, {'"': "&quot;"})
        ext = medio.rsplit(".", 1)[-1].lower() if "." in medio else ""
        mime = MIME.get(ext, "audio/*")
        x.append(f'    <MEDIA_DESCRIPTOR MEDIA_URL="file:///{nombre}" '
                 f'RELATIVE_MEDIA_URL="./{nombre}" MIME_TYPE="{mime}"/>')
    x.append(f'    <PROPERTY NAME="lastUsedAnnotationId">{len(habla)}</PROPERTY>')
    x.append("  </HEADER>")
    x.append("  <TIME_ORDER>")
    for sid, ms in slots:
        x.append(f'    <TIME_SLOT TIME_SLOT_ID="{sid}" TIME_VALUE="{ms}"/>')
    x.append("  </TIME_ORDER>")
    for h in hablantes:
        hid = escape(h, {'"': "&quot;"})
        x.append(f'  <TIER LINGUISTIC_TYPE_REF="habla" PARTICIPANT="{hid}" TIER_ID="{hid}">')
        for aid, s1, s2, texto in anotaciones[h]:
            x.append("    <ANNOTATION>")
            x.append(f'      <ALIGNABLE_ANNOTATION ANNOTATION_ID="{aid}" TIME_SLOT_REF1="{s1}" TIME_SLOT_REF2="{s2}">')
            x.append(f"        <ANNOTATION_VALUE>{escape(texto)}</ANNOTATION_VALUE>")
            x.append("      </ALIGNABLE_ANNOTATION>")
            x.append("    </ANNOTATION>")
        x.append("  </TIER>")
    x.append('  <LINGUISTIC_TYPE GRAPHIC_REFERENCES="false" LINGUISTIC_TYPE_ID="habla" TIME_ALIGNABLE="true"/>')
    x.append('  <CONSTRAINT DESCRIPTION="Time subdivision of parent annotation\'s time interval, no time gaps allowed within this interval" STEREOTYPE="Time_Subdivision"/>')
    x.append('  <CONSTRAINT DESCRIPTION="Symbolic subdivision of a parent annotation. Annotations refering to the same parent are ordered" STEREOTYPE="Symbolic_Subdivision"/>')
    x.append('  <CONSTRAINT DESCRIPTION="1-1 association with a parent annotation" STEREOTYPE="Symbolic_Association"/>')
    x.append('  <CONSTRAINT DESCRIPTION="Time alignable annotations within the parent annotation\'s time interval, gaps are allowed" STEREOTYPE="Included_In"/>')
    x.append("</ANNOTATION_DOCUMENT>")
    return "\n".join(x) + "\n"
