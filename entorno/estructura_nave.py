from typing import Dict, List, Tuple, Optional

SALAS = (
    "inicio",
    "cocina",
    "dormitorio",
    "pasillo_sur",
    "emergencia",
    "pasillo_central",
    "armeria",
    "entretencion",
    "pasillo_norte",
    "enfermeria",
    "ingenieria",
    "navegacion",
)

# Conexiones: sala -> {direccion: (sala_destino, tipo_puerta)}
CONEXIONES: Dict[str, Dict[str, Tuple[str, str]]] = {
    "inicio": {
        "norte": ("pasillo_central", "ABIERTA"),
        "sur": ("pasillo_sur", "ABIERTA"),
        "oeste": ("cocina", "ABIERTA"),
        "este": ("dormitorio", "ABIERTA"),
    },
    "cocina": {
        "este": ("inicio", "ABIERTA"),
    },
    "dormitorio": {
        "oeste": ("inicio", "ABIERTA"),
    },
    "pasillo_sur": {
        "norte": ("inicio", "ABIERTA"),
        "sur": ("emergencia", "AVERIADA"),
    },
    "emergencia": {
        "norte": ("pasillo_sur", "ABIERTA"),
    },
    "pasillo_central": {
        "sur": ("inicio", "ABIERTA"),
        "norte": ("pasillo_norte", "ABIERTA"),
        "oeste": ("armeria", "AVERIADA"),
        "este": ("entretencion", "AVERIADA"),
    },
    "armeria": {
        "este": ("pasillo_central", "ABIERTA"),
    },
    "entretencion": {
        "oeste": ("pasillo_central", "ABIERTA"),
    },
    "pasillo_norte": {
        "sur": ("pasillo_central", "ABIERTA"),
        "norte": ("navegacion", "FORZABLE"),
        "este": ("ingenieria", "ABIERTA"),
    },
    "enfermeria": {
        "este": ("pasillo_norte", "ABIERTA"),
    },
    "ingenieria": {
        "oeste": ("pasillo_norte", "ABIERTA"),
    },
    "navegacion": {
        "sur": ("pasillo_norte", "ABIERTA"),
    },
}

DIRECCIONES_DISPONIBLES = tuple(
    sorted({dir_ for salidas in CONEXIONES.values() for dir_ in salidas.keys()})
)

GRAMATICA_ACCIONES: Dict[str, Tuple[Tuple[str, ...], Optional[str]]] = {
    "ir": (DIRECCIONES_DISPONIBLES, "¿Ir adónde? Especifica una dirección (norte, sur, este, oeste)."),
    "observar": ((), None),
    "forzar": (SALAS, "¿Forzar qué puerta? Usa: forzar puerta (sala)."),
    "reparar": (SALAS, "¿Reparar qué puerta? Usa: reparar puerta (sala)."),
    "desbloquear": (SALAS, "¿Desbloquear qué puerta? Usa: desbloquear puerta (sala)."),
    "tomar": (
        ("objeto", "cuchillo", "kit_reparacion", "datapad_maestro", "rifle_atomico", "kit_regeneracion"),
        "¿Tomar qué? Especifica el objeto.",
    ),
    "usar": (("capsula", "pantalla", "cuchillo"), "¿Usar qué? Especifica capsula, pantalla o cuchillo."),
    "esperar": ((), None),
    "disparar": (("alien",), "¿Disparar a qué?."),
    "acostarse": (("cama",), "¿Acostarte dónde?."),
    "elegir": (("accion", "terror", "drama"), "¿Qué género? Puede ser accion, terror o drama."),
}


def generar_espacio_acciones() -> Tuple[str, ...]:
    acciones: List[str] = []
    for verbo, (argumentos, _) in GRAMATICA_ACCIONES.items():
        if not argumentos:
            acciones.append(verbo)
        elif verbo in ("forzar", "reparar", "desbloquear"):
            for sala in argumentos:
                acciones.append(f"{verbo}_puerta_{sala}")
        else:
            for arg in argumentos:
                acciones.append(f"{verbo}_{arg}")
    return tuple(acciones)


def obtener_puerta_averiada_adyacente(sala: str) -> Optional[str]:
    for _, (destino, tipo) in CONEXIONES[sala].items():
        if tipo == "AVERIADA":
            return destino
    return None