"""Transcripción automática con marcas temporales (faster-whisper).

Tres modos de entrada:
- "un_canal": un audio con todas las voces. Whisper no separa hablantes: todos
  los segmentos salen como H1 y tú asignas el hablante en la tabla editable.
- "estereo": un audio estéreo con una voz por canal (izquierdo = H1, derecho = H2),
  como el que producen algunas grabadoras de llamadas o dos micrófonos de solapa.
- "archivos": varios audios sincronizados, uno por hablante (H1, H2, H3…), como
  las pistas separadas que exportan algunas plataformas de videollamada.

En los modos con una voz por canal o por archivo, los tiempos de todas las voces
comparten el mismo reloj y por eso se pueden detectar solapamientos.

Privacidad: el audio se procesa en memoria; esta función no guarda copias.
"""
import numpy as np

from .turnos import Palabra, Segmento, quitar_puntuacion

SR = 16000
MODOS = {
    "Un canal: asigno los hablantes a mano": "un_canal",
    "Estéreo: una voz por canal": "estereo",
    "Varios archivos: uno por hablante": "archivos",
}
MODELOS = ["tiny", "base", "small", "medium"]

_cache = {}


def cargar_modelo(tamano="small"):
    if tamano not in MODELOS:
        raise ValueError(f"Modelo no disponible: {tamano}")
    if tamano not in _cache:
        from faster_whisper import WhisperModel

        _cache[tamano] = WhisperModel(tamano, device="cpu", compute_type="int8")
    return _cache[tamano]


def _decodificar(ruta, estereo=False):
    from faster_whisper import decode_audio

    return decode_audio(ruta, sampling_rate=SR, split_stereo=estereo)


def energia(audio, inicio, fin, sr=SR):
    """Energía RMS de un tramo del audio (en segundos)."""
    a = audio[max(int(inicio * sr), 0):max(int(fin * sr), 0)]
    if a.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(a, dtype=np.float64))))


def canales_iguales(izq, der, tolerancia=0.98):
    """True si los dos canales están tan correlacionados que no separan voces."""
    n = min(len(izq), len(der))
    if n == 0:
        return True
    a, b = izq[:n].astype(np.float64), der[:n].astype(np.float64)
    if np.allclose(a, b, atol=1e-4):
        return True
    sa, sb = a.std(), b.std()
    if sa == 0 or sb == 0:
        return False
    return float(np.corrcoef(a, b)[0, 1]) >= tolerancia


def filtrar_diafonia(segmentos_por_canal, audios, proporcion=0.5, sr=SR):
    """Descarta segmentos que en realidad son la voz de otro canal que se filtró.

    Si el mismo tramo suena bastante más fuerte en otro canal, el segmento se
    considera diafonía y se elimina. Devuelve la lista plana de segmentos.
    """
    resultado = []
    for c, segs in enumerate(segmentos_por_canal):
        for s in segs:
            propia = energia(audios[c], s.inicio, s.fin, sr)
            otras = [energia(audios[o], s.inicio, s.fin, sr) for o in range(len(audios)) if o != c]
            if otras and propia < proporcion * max(otras):
                continue
            resultado.append(s)
    return resultado


def _a_segmentos(resultado, hablante, sin_puntuacion):
    segmentos = []
    for seg in resultado:
        palabras = []
        for w in seg.words or []:
            texto = quitar_puntuacion(w.word) if sin_puntuacion else w.word.strip()
            if texto:
                palabras.append(Palabra(float(w.start), float(w.end), texto))
        texto = quitar_puntuacion(seg.text) if sin_puntuacion else seg.text.strip()
        if not texto:
            continue
        segmentos.append(Segmento(float(seg.start), float(seg.end), hablante, texto, palabras or None))
    return segmentos


def transcribir_audio(modelo, audio, hablante, idioma="es", sin_puntuacion=True):
    resultado, _info = modelo.transcribe(
        audio,
        language=None if idioma in ("", "auto", None) else idioma,
        word_timestamps=True,
        vad_filter=True,
        condition_on_previous_text=False,
    )
    return _a_segmentos(list(resultado), hablante, sin_puntuacion)


def transcribir(rutas, modo="un_canal", tamano="small", idioma="es", sin_puntuacion=True,
                diafonia=True, max_minutos=0):
    """Transcribe y devuelve la lista de segmentos ordenada por tiempo."""
    if not rutas:
        raise ValueError("Sube al menos un archivo de audio.")
    if modo == "archivos":
        audios = [_decodificar(r) for r in rutas]
    elif modo == "estereo":
        if len(rutas) != 1:
            raise ValueError("En modo estéreo sube un solo archivo con dos canales.")
        audios = list(_decodificar(rutas[0], estereo=True))
        if canales_iguales(*audios):
            raise ValueError("Los dos canales suenan igual (audio mono o estéreo sin separar voces). "
                             "Usa el modo de un canal y asigna los hablantes en la tabla.")
    else:
        if len(rutas) != 1:
            raise ValueError("En modo de un canal sube un solo archivo. Para varias pistas usa el modo de varios archivos.")
        audios = [_decodificar(rutas[0])]

    if max_minutos and max(len(a) for a in audios) / SR > max_minutos * 60:
        raise ValueError(f"El audio supera el límite de {max_minutos} minutos de esta instancia. "
                         "Recórtalo o corre el laboratorio en tu equipo, donde no hay límite.")

    modelo = cargar_modelo(tamano)
    por_canal = [transcribir_audio(modelo, a, f"H{i + 1}", idioma, sin_puntuacion) for i, a in enumerate(audios)]
    if len(audios) > 1 and diafonia:
        segmentos = filtrar_diafonia(por_canal, audios)
    else:
        segmentos = [s for canal in por_canal for s in canal]
    return sorted(segmentos, key=lambda s: (s.inicio, s.fin))
