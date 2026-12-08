"""Funciones de la interfaz con datos sintéticos (sin lanzar el servidor)."""
import os

import pandas as pd

import app
from jefferson.turnos import Palabra, Segmento


def test_renombrar_hablantes():
    df = pd.DataFrame([[0, 1, "H1", "a"], [1, 2, "H2", "b"]], columns=app.COLS_SEG)
    assert list(app.accion_renombrar(df, "H1=E; H2=P1")["Hablante"]) == ["E", "P1"]


def test_construir_usa_palabras_solo_si_el_texto_no_cambio():
    orig = Segmento(0.0, 2.0, "H1", "sí claro", [Palabra(0.0, 0.5, "sí"), Palabra(1.5, 2.0, "claro")])
    df = pd.DataFrame([[0.0, 2.0, "E", "sí claro"]], columns=app.COLS_SEG)
    texto, turnos, _ = app.accion_construir(df, [orig], 0.1, True)
    assert texto == "E: sí (1.0) claro"
    df.loc[0, "Texto"] = "sí claro que sí"
    texto, _, _ = app.accion_construir(df, [orig], 0.1, True)
    assert texto == "E: sí claro que sí"


def test_exportar_texto_pegado_sin_eaf():
    rutas, nota = app.accion_exportar(app.EJEMPLO, "Ejemplo", 72, "", [])
    nombres = sorted(os.path.basename(r) for r in rutas)
    assert nombres == ["transcripcion-elan.tsv", "transcripcion-jefferson.docx", "transcripcion-jefferson.txt"]
    assert "No se generó .eaf" in nota
    assert "error" in nota  # el ejemplo trae (0,8) a propósito
