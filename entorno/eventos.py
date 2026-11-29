DESCRIPCIONES_ENTRADA = {
    "inicio": "Un módulo central conecta con la cocina, el dormitorio y los pasillos de la nave.",
    "cocina": "La cocina está revuelta y hay utensilios esparcidos por el suelo.",
    "dormitorio": "El dormitorio tiene varias literas a los costados.",
    "pasillo_sur": "Un pasillo estrecho se extiende entre el módulo central y la sala de emergencia.",
    "emergencia": "Llegas a la bahía de evacuación; una cápsula de escape está lista.",
    "pasillo_central": "Llegas a una intersección con puertas averiadas hacia la armería y la sela de entretención.",
    "armeria": "La armería está desordenada y una vitrina reforzada destaca en el fondo.",
    "entretencion": "La sala de entretención tiene sillones, juegos y una pantalla holográfica.",
    "pasillo_norte": "Este sector conecta con enfermería, ingeniería y la sala de navegación.",
    "enfermeria": "La enfermería está llena de camillas y vitrinas médicas.",
    "ingenieria": "El taller de ingeniería está lleno de herramientas y repuestos.",
    "navegacion": "Llegas al puesto de mando principal de la nave.",
}

DESCRIPCIONES_OBSERVACION = {
    "inicio": (
        "Te encuentras en el módulo central de la nave. Hay salidas abiertas hacia los cuatro puntos cardinales: "
        "la cocina al oeste, el dormitorio al este, y los pasillos principales al norte y al sur."
    ),
    "cocina": (
        "La cocina se encuentra en desorden. Alguien ha devorado las despensas, el refrigerador y a los cocineros también. "
        "Varios utensilios están esparcidos por el suelo, incluido un gran cuchillo de chef."
    ),
    "dormitorio": (
        "Puedes ver varias literas a los costados de la habitación. A simple vista no existe nada de utilidad. "
        "Las camas no se ven particularmente cómodas, pero un descanso no te haría mal."
    ),
    "pasillo_sur": (
        "Un pasillo estrecho con luces parpadeantes. Al sur está la compuerta hacia "
        "la Sala de Emergencia; su panel está averiado."
    ),
    "emergencia": (
        "Bahía de evacuación. Frente a ti se encuentra una cápsula de escape operativa."
    ),
    "pasillo_central": (
        "Intersección principal. Al oeste está la Armería y al este la Sala de Entretención "
        "Ambas puertas están averiadas."
    ),
    "armeria": (
        "La armería está en desorden. Varías armas de fuego están esparcidas por el suelo, la mayoría no funcionan. "
        "Tu mirada se detiene en una vitrina de vidrio reforzado, con varios rasguños."
        "Dentro de ella existe una arma experimental en perfecto estado."
    ),
    "entretencion": (
        "Una sala con sillones, juegos de mesa, consolas y una pantalla holográfica."
        "Sientes que este no es el momento para ver una película."
    ),
    "pasillo_norte": (
        "Sector superior de la nave. Al norte la puerta hacia Navegación está atascada. "
        "Al oeste está la Enfermería, cuya puerta está averiada y al este la sala de Ingeniería, la cual es accesible."
    ),
    "enfermeria": (
        "Camillas quirúrgicas y vitrinas médicas. Sientes que la mayoría de estas cosas no te ayudarán a sobrevivir."
        "Sin embargo, en una de las mesas puedes ver una caja cerrada con las palabras:"
        " 'KIT DE REGENERACIÓN CELULAR'."
    ),
    "navegacion": (
        "Estás en la estación de mando principal. No sabes cómo utilizar ninguna de las consolas."
        "Le pedirías ayuda al capitán, pero lo han decapitado."
        "Al lado de el se encuentra su datapad, con algunos rasguños pero funcional."
    ),
    "ingenieria": (
        "El taller está lleno de herramientas y repuestos. Sobre la mesa de trabajo destaca un kit de reparación."
    ),
}

def generar_texto_entrada(sala: str) -> str:
    return DESCRIPCIONES_ENTRADA.get(sala, "Entras a una sala desconocida.")


def generar_texto_observacion(state) -> str:
    base = DESCRIPCIONES_OBSERVACION.get(state.sala, "Sala desconocida.")
    detalles = []

    if state.sala == "ingenieria" and state.tiene_kit:
        detalles.append("Ya recogiste el kit de reparación de la mesa.")
    elif state.sala == "navegacion" and state.tiene_datapad:
        detalles.append("El panel está vacío; ya tienes el datapad maestro.")
    elif state.sala == "armeria" and state.objeto_especial == "RIFLE_ATOMICO":
        detalles.append("El soporte está vacío; llevas el rifle atómico.")
    elif state.sala == "enfermeria" and state.objeto_especial == "KIT_REGENERACION":
        detalles.append("La vitrina está abierta; llevas el kit de regeneración.")

    if state.sala == "cocina" and state.tiene_cuchillo:
        detalles.append("Ya recogiste el cuchillo de chef.")
    if state.puerta_reparada:
        detalles.append(f"[Estado puerta: circuito reparado hacia {state.puerta_reparada}]")
    if state.puerta_desbloqueada:
        detalles.append(f"[Estado puerta: compuerta desbloqueada hacia {state.puerta_desbloqueada}]")
    if state.alien_presente:
        detalles.append("El alien ha aparecido frente a ti. Sientes escalofríos recorrer tu espalda.")

    inventario = []
    if state.tiene_kit:
        inventario.append("Kit de reparación")
    if state.tiene_datapad:
        uso = "usado" if state.datapad_usado else "disponible"
        inventario.append(f"Datapad maestro ({uso})")
    if state.objeto_especial:
        inventario.append(state.objeto_especial)
    if state.tiene_cuchillo:
        inventario.append("Cuchillo de cocina")

    inv_str = ", ".join(inventario) if inventario else "Vacío"
    extra = " ".join(detalles)
    return f"{base} {extra} | Inventario: [{inv_str}]."