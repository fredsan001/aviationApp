"""Pronunciation practice: Azure Speech pronunciation assessment + feedback in Spanish.

The student records a level phrase; Azure scores every word and phoneme against the
reference text. We turn that into word colours and concrete tips written for Spanish
speakers (sh vs ch, v vs b, the "e" before s+consonant…), and accept the ICAO radio
pronunciations (tree, fife, niner, tousand) as correct.

Needs AZURE_SPEECH_KEY and AZURE_SPEECH_REGION in the backend environment.
"""
import base64
import json
import os
import re
import subprocess
import tempfile

import requests

TIMEOUT = 30


def configured() -> bool:
    return bool(os.environ.get("AZURE_SPEECH_KEY") and os.environ.get("AZURE_SPEECH_REGION"))


# ---------------------------------------------------------------- audio

def to_wav16k(data: bytes, ext: str, ffmpeg: str) -> bytes:
    """Any recording (m4a, caf, webm, 3gp…) → 16 kHz mono PCM WAV, as Azure wants it."""
    ext = re.sub(r"[^a-z0-9]", "", (ext or "m4a").lower())[:5] or "m4a"
    with tempfile.NamedTemporaryFile(suffix="." + ext, delete=False) as f:
        f.write(data)
        src = f.name
    try:
        out = subprocess.run(
            [ffmpeg, "-v", "error", "-i", src, "-ac", "1", "-ar", "16000", "-acodec", "pcm_s16le", "-f", "wav", "pipe:1"],
            capture_output=True, timeout=30, check=True,
        ).stdout
    finally:
        try:
            os.unlink(src)
        except OSError:
            pass
    if len(out) < 16000:  # < ~0.5 s
        raise ValueError("Grabación demasiado corta")
    return out


# ---------------------------------------------------------------- reference text

# ICAO radio pronunciations: assess against the radio form, show the written word
ICAO_ALIAS = {"three": "tree", "five": "fife", "nine": "niner"}
# words whose "th" is said "t" on the radio (ICAO: TOU-SAND): ignore th errors there
TH_OK = {"thousand", "tree"}


def tokens(text: str):
    """Words of the phrase as shown, in order (keeps apostrophes and digits)."""
    return re.findall(r"[A-Za-z0-9']+", text)


def reference(text: str):
    shown = tokens(text)
    ref = [ICAO_ALIAS.get(w.lower(), w.lower()) for w in shown]
    return shown, ref


# ---------------------------------------------------------------- Azure

def assess(wav: bytes, ref_text: str) -> dict:
    key = os.environ.get("AZURE_SPEECH_KEY", "")
    region = os.environ.get("AZURE_SPEECH_REGION", "").strip().lower()
    params = {
        "ReferenceText": ref_text,
        "GradingSystem": "HundredMark",
        "Granularity": "Phoneme",
        "Dimension": "Comprehensive",
        "EnableMiscue": True,
        "PhonemeAlphabet": "IPA",
        "NBestPhonemeCount": 5,
    }
    r = requests.post(
        f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1",
        params={"language": "en-US", "format": "detailed"},
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
            "Accept": "application/json",
            "Pronunciation-Assessment": base64.b64encode(json.dumps(params).encode()).decode(),
        },
        data=wav,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------- phonemes and tips

LABEL = {
    "ʃ": "sh", "tʃ": "ch", "ʒ": "zh", "dʒ": "dj", "θ": "th", "ð": "th", "v": "v", "b": "b", "z": "z", "s": "s",
    "h": "h", "w": "w", "j": "y", "ŋ": "ng", "r": "r", "ɹ": "r", "l": "l", "m": "m", "n": "n", "p": "p", "t": "t",
    "d": "d", "k": "k", "g": "g", "ɡ": "g", "f": "f",
    "i": "ii", "ɪ": "i", "e": "e", "ɛ": "e", "æ": "a", "ɑ": "a", "ʌ": "a", "ɔ": "o", "o": "o", "ʊ": "u", "u": "uu",
    "ə": "ə", "ɚ": "er", "ɝ": "er", "eɪ": "ei", "aɪ": "ai", "ɔɪ": "oi", "aʊ": "au", "oʊ": "ou",
}


def label(p: str) -> str:
    return LABEL.get(p, p)


# (expected, heard) → specific tip; (expected, None) → general tip for that sound.
# Each tip: title, steps (how to make the sound), pairs (minimal pairs to listen to).
TIPS = {
    ("ʃ", "tʃ"): {"title": "sh, no ch", "steps": [
        "Saca un poco los labios hacia afuera, como cuando pides silencio.",
        "La lengua cerca del paladar, sin tocarlo.",
        "Deja salir el aire seguido: “shhh…”. En la ch la lengua golpea; en la sh el aire no se corta."],
        "pairs": ["share · chair", "shoes · choose"]},
    ("ʃ", None): {"title": "El sonido sh", "steps": [
        "Labios un poco hacia afuera, como para pedir silencio.",
        "Sopla el aire seguido, sin cortarlo: “shhh”."], "pairs": ["short", "shut down"]},
    ("v", "b"): {"title": "v, no b", "steps": [
        "Apoya los dientes de arriba sobre el labio de abajo.",
        "Sopla y deja que vibre: “vvv”. En español b y v suenan igual; en inglés no."],
        "pairs": ["very · berry", "vest · best"]},
    ("v", None): {"title": "El sonido v", "steps": [
        "Dientes de arriba sobre el labio de abajo.", "Sopla con vibración: “vvv”."], "pairs": ["Victor", "via"]},
    ("θ", "t"): {"title": "th, no t", "steps": [
        "Saca la punta de la lengua entre los dientes.", "Sopla suave sin vibrar. La lengua no golpea."],
        "pairs": ["thin · tin", "thank · tank"]},
    ("θ", "s"): {"title": "th, no s", "steps": [
        "La punta de la lengua va entre los dientes, no detrás.", "Sopla suave, como una s con la lengua afuera."],
        "pairs": ["think · sink", "thick · sick"]},
    ("θ", None): {"title": "El sonido th", "steps": [
        "Punta de la lengua entre los dientes.", "Sopla suave, sin vibrar."], "pairs": ["think", "north"]},
    ("ð", "d"): {"title": "th suave, no d", "steps": [
        "Lengua entre los dientes, sin golpear.", "Con vibración, como una d muy suave."],
        "pairs": ["then · den", "they · day"]},
    ("ð", None): {"title": "El sonido th suave", "steps": [
        "Lengua entre los dientes.", "Haz vibrar la voz: “ðððe”."], "pairs": ["the", "this"]},
    ("z", "s"): {"title": "z que zumba", "steps": [
        "Pon la boca como para decir s.", "Agrega vibración en la garganta: “zzz”, como una abeja."],
        "pairs": ["zoo · sue", "lose · loose"]},
    ("z", None): {"title": "El sonido z", "steps": ["Como una s, pero con vibración: “zzz”."], "pairs": ["zero", "Zulu"]},
    ("ɪ", "i"): {"title": "i corta", "steps": [
        "Es una i relajada y corta, casi entre i y e.", "No la alargues: “hit”, no “heat”."],
        "pairs": ["hit · heat", "ship · sheep"]},
    ("i", "ɪ"): {"title": "i larga", "steps": ["Estira los labios como para sonreír.", "Alarga la i: “iii”."],
        "pairs": ["sheep · ship", "leave · live"]},
    ("ʌ", None): {"title": "u que suena a", "steps": [
        "Esta vocal se dice como una a corta y relajada.", "“runway” suena “RAN-uei”, “number” suena “NAM-ber”."],
        "pairs": ["run · ran", "cut · cat"]},
    ("æ", None): {"title": "a abierta", "steps": [
        "Abre bien la boca y baja la mandíbula.", "Es un sonido entre a y e: “taxi” suena “tæksi”."],
        "pairs": ["cat · cut", "bad · bed"]},
    ("eɪ", None): {"title": "ei, no solo e", "steps": ["Empieza en e y desliza a i: “ei”.", "“way” suena “uéi”, “say” suena “séi”."],
        "pairs": ["way", "runway"]},
    ("oʊ", None): {"title": "ou, no solo o", "steps": ["Empieza en o y cierra los labios hacia u: “ou”.", "“hold” suena “jould”."],
        "pairs": ["hold", "go around"]},
    ("h", None): {"title": "h suave", "steps": [
        "La h inglesa es solo aire, como cuando empañas un vidrio.", "No raspes la garganta como la j española."],
        "pairs": ["hold", "heading"]},
    ("w", None): {"title": "w con labios redondos", "steps": ["Redondea los labios como para silbar.", "Empieza con “u” y abre: “uan” (one)."],
        "pairs": ["one", "wind"]},
    ("j", "dʒ"): {"title": "y suave", "steps": ["La y inglesa es suave, como la i de “hielo”.", "No la hagas “ll” fuerte ni “j”."],
        "pairs": ["yes · Jess", "yet · jet"]},
    ("dʒ", None): {"title": "El sonido dj", "steps": ["Como una ch, pero con vibración: “dj”."], "pairs": ["Juliett", "jet"]},
    ("ŋ", None): {"title": "ng final", "steps": ["La parte de atrás de la lengua toca el paladar.", "El sonido sale por la nariz y no sueltas una g al final."],
        "pairs": ["heading", "landing"]},
    ("r", None): {"title": "r inglesa", "steps": ["No hagas vibrar la lengua.", "Llévala un poco hacia atrás sin tocar nada: “rrr” suave."],
        "pairs": ["right", "runway"]},
    ("ɹ", None): {"title": "r inglesa", "steps": ["No hagas vibrar la lengua.", "Llévala un poco hacia atrás sin tocar nada."],
        "pairs": ["right", "runway"]},
    ("ɚ", None): {"title": "er sin vibrar", "steps": ["La lengua va hacia atrás, sin tocar nada.", "“number” termina en “-ber” suave, sin r fuerte."],
        "pairs": ["number", "center"]},
    ("ɝ", None): {"title": "er sin vibrar", "steps": ["La lengua va hacia atrás, sin tocar nada."], "pairs": ["turn", "first"]},
    ("ə", None): {"title": "Vocal débil", "steps": ["Esta vocal casi no se dice: es corta y relajada.", "No la pronuncies como una vocal clara."],
        "pairs": ["alpha", "approach"]},
}

FINAL_STOP = {"title": "La última consonante", "steps": [
    "No te comas el final de la palabra.", "Se tiene que oír la última consonante: “righT”, “holD”, “lefT”."], "pairs": []}
S_CLUSTER = {"title": "Sin “e” al inicio", "steps": [
    "No agregues una e antes de la s: es “squawk”, no “esquawk”.", "Empieza directo con un siseo: “sss-quawk”."],
    "pairs": ["squawk", "standby"]}
OMITTED = {"title": "No se escuchó", "steps": ["Esta palabra no se oyó en tu grabación.", "Dila completa y con un volumen claro."], "pairs": []}


def _tip(expected: str, heard, word: str, index: int, n: int):
    w = word.lower()
    if index == 0 and re.match(r"^s[ptkqcmnlw]", w) and expected == "s":
        return "s-cluster", S_CLUSTER
    if heard and (expected, heard) in TIPS:
        return f"{expected}>{heard}", TIPS[(expected, heard)]
    if (expected, None) in TIPS:
        return expected, TIPS[(expected, None)]
    if index == n - 1 and expected in ("t", "d", "k", "p", "g", "ɡ", "b"):
        return "final", FINAL_STOP
    return None, None


def _level(score: float) -> str:
    return "good" if score >= 80 else "ok" if score >= 60 else "bad"


# ---------------------------------------------------------------- feedback

def feedback(raw: dict, text: str) -> dict:
    """Azure's detailed result → what the app shows."""
    if raw.get("RecognitionStatus") not in (None, "Success"):
        return {"ok": False, "reason": "no_speech", "message": "No te escuchamos. Habla más cerca del micrófono."}
    nb = (raw.get("NBest") or [{}])[0]
    pa = nb.get("PronunciationAssessment", {})
    shown, ref = reference(text)

    az_words = [w for w in nb.get("Words", []) if w.get("PronunciationAssessment", {}).get("ErrorType") != "Insertion"]
    words, tips_seen = [], {}
    for i, disp in enumerate(shown):
        aw = az_words[i] if i < len(az_words) else None
        wa = (aw or {}).get("PronunciationAssessment", {})
        err = wa.get("ErrorType", "Omission" if aw is None else "None")
        phonemes, radio_ok = [], False
        for ph in (aw or {}).get("Phonemes", []) or []:
            ppa = ph.get("PronunciationAssessment", {})
            exp = ph.get("Phoneme", "")
            sc = float(ppa.get("AccuracyScore", 0))
            heard = None
            for alt in ppa.get("NBestPhonemes", []) or []:
                if alt.get("Phoneme") and alt.get("Phoneme") != exp:
                    heard = alt["Phoneme"]
                    break
                if alt.get("Phoneme") == exp:
                    break
            if exp in ("θ", "ð") and ref[i] in TH_OK:
                sc, heard, radio_ok = max(sc, 90.0), None, True
            phonemes.append({"p": exp, "label": label(exp), "score": round(sc), "heard": label(heard) if heard else None, "_heard": heard})
        score = float(wa.get("AccuracyScore", 0))
        if radio_ok and phonemes:  # ICAO "tousand": don't count the th against the student
            score = max(score, sum(p["score"] for p in phonemes) / len(phonemes))
        if err == "Omission":
            score = 0.0
        lvl = _level(score)
        tip_key, tip = None, None
        if err == "Omission":
            tip_key, tip = "omitted", OMITTED
        elif lvl != "good" and phonemes:
            worst = min(range(len(phonemes)), key=lambda k: phonemes[k]["score"])
            wp = phonemes[worst]
            tip_key, tip = _tip(wp["p"], wp["_heard"], disp, worst, len(phonemes))
            if tip:
                tip = dict(tip, focus=wp["label"], heard=wp["heard"], focus_index=worst)
        for p in phonemes:
            p.pop("_heard", None)
        words.append({"word": disp, "score": round(score), "level": lvl, "error": err, "phonemes": phonemes,
                      "tip_key": tip_key, "tip": tip})
        if tip_key and tip_key != "omitted":
            tips_seen.setdefault(tip_key, {"key": tip_key, "title": tip["title"], "words": []})["words"].append(disp)

    acc = sum(w["score"] for w in words) / max(1, len(words))
    fluency = float(pa.get("FluencyScore", acc))
    completeness = float(pa.get("CompletenessScore", 100 * sum(1 for w in words if w["error"] != "Omission") / max(1, len(words))))
    score = round(0.7 * acc + 0.15 * fluency + 0.15 * completeness)
    if any(w["level"] == "bad" for w in words):
        score = min(score, 79)  # a word to fix: never "great"
    return {
        "ok": True,
        "score": max(0, min(100, score)),
        "accuracy": round(acc), "fluency": round(fluency), "completeness": round(completeness),
        "heard_text": nb.get("Display") or raw.get("DisplayText") or "",
        "words": words,
        "tips": list(tips_seen.values()),
    }
