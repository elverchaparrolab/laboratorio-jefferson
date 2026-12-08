"""Filtros de audio sin modelo: señales sintéticas generadas con numpy."""
import numpy as np

from jefferson.transcribir import SR, canales_iguales, energia, filtrar_diafonia
from jefferson.turnos import Segmento


def tono(segundos, amplitud, frecuencia=220.0):
    t = np.arange(int(segundos * SR)) / SR
    return (amplitud * np.sin(2 * np.pi * frecuencia * t)).astype(np.float32)


def test_energia():
    a = np.concatenate([np.zeros(SR, dtype=np.float32), tono(1, 0.5)])
    assert energia(a, 0, 1) == 0.0
    assert abs(energia(a, 1, 2) - 0.5 / np.sqrt(2)) < 1e-3


def test_filtrar_diafonia():
    # Canal 1 habla fuerte en 0-1 s; en el canal 2 esa voz se filtra muy baja.
    c1 = np.concatenate([tono(1, 0.5), np.zeros(SR, dtype=np.float32)])
    c2 = np.concatenate([tono(1, 0.05), tono(1, 0.4, 330)])
    s1 = Segmento(0.0, 1.0, "H1", "hola")
    eco = Segmento(0.0, 1.0, "H2", "hola")
    s2 = Segmento(1.0, 2.0, "H2", "qué tal")
    resultado = filtrar_diafonia([[s1], [eco, s2]], [c1, c2])
    assert resultado == [s1, s2]


def test_canales_iguales():
    a = tono(1, 0.5)
    assert canales_iguales(a, a.copy())
    assert not canales_iguales(a, tono(1, 0.5, 330))
