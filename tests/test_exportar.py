"""Exportación .txt, .docx, TSV y .eaf. Datos sintéticos inventados."""
import csv
import io
import xml.etree.ElementTree as ET

import pytest
from docx import Document

from jefferson.exportar import a_docx, a_eaf, a_tsv, a_txt, alinear_tiempos, tiene_tiempos
from jefferson.turnos import Turno, leer_transcripcion

TEXTO = "E: y entonces (0.6) qué pasó?\n(1.2)\nP1: fue _muy_ raro <lento> & ya"


def con_tiempos():
    return [Turno("E", "x", 0.0, 2.1), Turno("", "(1.2)", 2.1, 3.3), Turno("P1", "y", 3.3, 5.0)]


def test_txt_numerado():
    salida = a_txt(leer_transcripcion(TEXTO), titulo="Entrevista sintética")
    lineas = salida.splitlines()
    assert lineas[0] == "# Entrevista sintética"
    cuerpo = [l for l in lineas if l and not l.startswith("#")]
    assert cuerpo[0] == "01 E:  y entonces (0.6) qué pasó?"
    assert cuerpo[1] == "02     (1.2)"
    assert cuerpo[2].startswith("03 P1: fue _muy_ raro")


def test_docx(tmp_path):
    ruta = a_docx(leer_transcripcion(TEXTO), str(tmp_path / "t.docx"), titulo="Prueba")
    doc = Document(ruta)
    textos = [p.text for p in doc.paragraphs]
    assert "01 E:  y entonces (0.6) qué pasó?" in textos
    linea3 = next(p for p in doc.paragraphs if p.text.startswith("03 P1:"))
    subrayados = [r.text for r in linea3.runs if r.underline]
    assert subrayados == ["muy"]
    assert "_" not in linea3.text
    assert doc.tables and doc.tables[0].rows[0].cells[0].text == "Símbolo"
    assert doc.core_properties.title == "Prueba"


def test_tsv_sin_tiempos():
    filas = list(csv.reader(io.StringIO(a_tsv(leer_transcripcion(TEXTO))), delimiter="\t"))
    assert filas[0] == ["hablante", "inicio_s", "fin_s", "duracion_s", "texto"]
    assert filas[1] == ["E", "", "", "", "y entonces (0.6) qué pasó?"]
    assert len(filas) == 3  # el silencio no es una fila


def test_tsv_con_tiempos():
    filas = list(csv.reader(io.StringIO(a_tsv(con_tiempos())), delimiter="\t"))
    assert filas[2] == ["P1", "3.300", "5.000", "1.700", "y"]


def test_alinear_tiempos():
    texto = leer_transcripcion(TEXTO)
    turnos, ok = alinear_tiempos(texto, con_tiempos())
    assert ok and tiene_tiempos(turnos)
    assert turnos[1].texto.startswith("fue") and turnos[1].inicio == 3.3


def test_alinear_tiempos_rechaza_estructura_distinta():
    texto = leer_transcripcion("E: uno\nP1: dos\nE: tres")
    turnos, ok = alinear_tiempos(texto, con_tiempos())
    assert not ok and not tiene_tiempos(turnos)
    _, ok = alinear_tiempos(leer_transcripcion("P1: a\nE: b"), con_tiempos())
    assert not ok


def test_eaf_una_capa_por_hablante():
    turnos, _ = alinear_tiempos(leer_transcripcion(TEXTO), con_tiempos())
    raiz = ET.fromstring(a_eaf(turnos, medio="sintetica.wav"))
    assert raiz.tag == "ANNOTATION_DOCUMENT"
    capas = {t.get("TIER_ID"): t for t in raiz.findall("TIER")}
    assert set(capas) == {"E", "P1"}
    slots = {s.get("TIME_SLOT_ID"): int(s.get("TIME_VALUE")) for s in raiz.iter("TIME_SLOT")}
    ann = capas["P1"].find("ANNOTATION/ALIGNABLE_ANNOTATION")
    assert slots[ann.get("TIME_SLOT_REF1")] == 3300 and slots[ann.get("TIME_SLOT_REF2")] == 5000
    assert ann.find("ANNOTATION_VALUE").text == "fue _muy_ raro <lento> & ya"
    assert raiz.find("HEADER/MEDIA_DESCRIPTOR").get("RELATIVE_MEDIA_URL") == "./sintetica.wav"
    assert raiz.find("LINGUISTIC_TYPE").get("LINGUISTIC_TYPE_ID") == "habla"


def test_eaf_exige_tiempos():
    with pytest.raises(ValueError):
        a_eaf(leer_transcripcion(TEXTO))
