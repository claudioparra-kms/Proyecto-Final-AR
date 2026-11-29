import random
from typing import NamedTuple, List, Tuple, Optional
import config
from entorno.estructura_nave import (
    CONEXIONES,
    GRAMATICA_ACCIONES,
    generar_espacio_acciones,
    obtener_puerta_averiada_adyacente,
)
from entorno.eventos import generar_texto_entrada, generar_texto_observacion


class GameState(NamedTuple):
    sala: str
    tiene_kit: bool
    tiene_datapad: bool
    tiene_cuchillo: bool
    datapad_usado: bool
    puerta_nav_forzada: bool
    puerta_reparada: Optional[str]
    puerta_desbloqueada: Optional[str]
    objeto_especial: Optional[str]
    viendo_pelicula: bool
    alien_presente: bool
    turnos_sala: int
    turnos_globales: int
    terminal: bool
    resultado: Optional[str]


Transition = Tuple[float, GameState, float, bool, str]


class SpaceshipEnv:
    def __init__(self, seed: Optional[int] = None):
        self.rng = random.Random(seed)
        # El espacio de acciones del agente RL se construye dinámicamente (sin hardcodeo)
        self.actions: Tuple[str, ...] = generar_espacio_acciones()
        self.state: GameState = self.initial_state()
        self.last_message: str = ""

    def initial_state(self) -> GameState:
        return GameState(
            sala="inicio",
            tiene_kit=False,
            tiene_datapad=False,
            tiene_cuchillo=False,
            datapad_usado=False,
            puerta_nav_forzada=False,
            puerta_reparada=None,
            puerta_desbloqueada=None,
            objeto_especial=None,
            viendo_pelicula=False,
            alien_presente=False,
            turnos_sala=1,
            turnos_globales=0,
            terminal=False,
            resultado=None,
        )

    def reset(self) -> GameState:
        self.state = self.initial_state()
        self.last_message = (
            "Te encuentras dentro de una nave averiada. La tripulación ha escapado o ha sido asesinada por una criatura desconocida."
            f"{generar_texto_entrada(self.state.sala)}"
        )
        return self.state

    def parse_action(self, raw_action: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        limpio = raw_action.strip().lower().replace("_", " ")
        if not limpio:
            return None, None, "Debes ingresar una acción."

        partes = limpio.split()
        verbo = partes[0]
        if verbo == "acostarse" and partes[1:] == ["en", "cama"]:
            arg = "cama"
        elif verbo in ("forzar", "reparar", "desbloquear"):
            if len(partes) < 2:
                arg = None
            elif partes[1] == "puerta":
                arg = " ".join(partes[2:]) if len(partes) > 2 else None
            else:
                arg = " ".join(partes[1:])
        elif verbo == "tomar":
            arg = " ".join(partes[1:]) if len(partes) > 1 else None
        else:
            arg = partes[1] if len(partes) > 1 else None

        if verbo not in GRAMATICA_ACCIONES:
            verbos_validos = ", ".join(GRAMATICA_ACCIONES.keys())
            return None, None, f"Comando '{verbo}' no reconocido. Acciones disponibles: {verbos_validos}."

        args_permitidos, msg_incompleto = GRAMATICA_ACCIONES[verbo]

        if verbo in ("forzar", "reparar", "desbloquear"):
            if len(partes) > 1 and partes[1] != "puerta":
                return verbo, arg, f"Usa la sintaxis '{verbo} puerta (sala)'."
            if arg is not None:
                arg = arg.strip().replace(" ", "_")

        if verbo == "tomar" and arg is not None:
            aliases = {
                "objeto": "objeto",
                "cuchillo": "cuchillo",
                "cuchillo de chef": "cuchillo",
                "cuchillo de cocina": "cuchillo",
                "kit": "kit_reparacion",
                "kit reparacion": "kit_reparacion",
                "kit de reparacion": "kit_reparacion",
                "datapad": "datapad_maestro",
                "datapad maestro": "datapad_maestro",
                "rifle": "rifle_atomico",
                "rifle atomico": "rifle_atomico",
                "kit regeneracion": "kit_regeneracion",
                "kit de regeneracion": "kit_regeneracion",
            }
            arg = aliases.get(arg, arg)

        # Caso 1: Verbo que requiere argumento pero el jugador lo omitió (ej. "ir", "ver", "tomar")
        if args_permitidos and arg is None:
            return verbo, None, msg_incompleto

        # Caso 2: Verbo que requiere argumento pero recibió uno inválido (ej. "ir diagonal")
        if args_permitidos and arg not in args_permitidos:
            opciones = ", ".join(args_permitidos)
            return verbo, arg, f"'{arg}' no es válido para '{verbo}'."

        # Caso 3: Verbo sin argumentos que recibió texto extra (ej. "observar norte")
        if not args_permitidos and arg is not None:
            return verbo, None, f"El comando '{verbo}' no requiere especificaciones."

        return verbo, arg, None

    def _marcar_terminal(self, state: GameState, resultado: str) -> GameState:
        return state._replace(terminal=True, resultado=resultado)

    def _evaluar_acecho_alien(
        self, state: GameState, recompensa_actual: float, mensaje: str
    ) -> Transition:
        if state.turnos_sala > config.MAX_TURNOS_SALA or state.turnos_globales >= config.MAX_TURNOS_GLOBAL:
            if state.sala == "enfermeria" and state.objeto_especial == "KIT_REGENERACION":
                st_muerte = self._marcar_terminal(state, "MUERTE")
                msg = (
                    f"{mensaje} El alien irrumpe en la enfermería y te arranca el brazo derecho."
                    "El kit de regeneración se activa automáticamente y lo regenera."
                    "El alien, confuso, lo intenta con tu brazo izquierdo."
                    "Luego con una pierna."
                    "Luego con la otra."
                    "Eventualmente, el piso de la sala se cubre de tus extremidades."
                    "El alien decide te decapita, matándote instantáneamente"
                )
                return (1.0, st_muerte, config.RECOMPENSA_MUERTE, True, msg)

            st_acecho = state._replace(alien_presente=True)
            msg = f"{mensaje} Una extraña criatura aparece en frente a tí. Escalofríos recorren tu espalda."
            return (1.0, st_acecho, recompensa_actual, False, msg)

        return (1.0, state, recompensa_actual, False, mensaje)

    def get_transitions(self, state: GameState, action: str) -> List[Transition]:
        if state.terminal:
            return [(1.0, state, 0.0, True, "El episodio ya ha finalizado.")]

        # Validación sintáctica previa: si está incompleto ("ir"), NO gasta turno ni penaliza
        verbo, arg, error_sintaxis = self.parse_action(action)
        if error_sintaxis is not None:
            return [(1.0, state, 0.0, False, error_sintaxis)]

        t_global = state.turnos_globales + 1

        # 1. Resolución cuando el alien ya está presente en la sala
        if state.alien_presente:
            if state.sala == "entretencion" and state.viendo_pelicula:
                if verbo in ("ver", "elegir") and arg in ("accion", "terror", "drama"):
                    st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
                    return [(
                        1.0,
                        st_muerte,
                        config.RECOMPENSA_MUERTE,
                        True,
                        "El alien prefiere películas de romance. De un momento a otro, tus entrañas cubren la pantalla holográfica.",
                    )]
                elif verbo == "observar":
                    msg = generar_texto_observacion(state) + " El alien espera que elijas la siguiente película."
                    st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
                    return [(
                        1.0,
                        st_muerte,
                        config.RECOMPENSA_MUERTE,
                        True,
                        f"{msg} El alien se aburrió de esperarte y te destripa.",
                    )]

            if verbo == "usar" and arg == "cuchillo":
                if state.tiene_cuchillo:
                    st_base = state._replace(
                        turnos_globales=t_global,
                        tiene_cuchillo=False,
                    )
                    st_muerte = self._marcar_terminal(st_base, "MUERTE")
                    return [(
                        1.0,
                        st_muerte,
                        config.RECOMPENSA_MUERTE,
                        True,
                        "Intentas usar el cuchillo contra el alien, pero este se rompe instantáneamente. Ya sabes lo que ocurre después.",
                    )]

            if verbo == "disparar" and arg == "rifle" and state.objeto_especial == "RIFLE_ATOMICO":
                st_base = state._replace(turnos_globales=t_global)
                st_win = self._marcar_terminal(st_base, "VICTORIA_ALIEN")
                st_lose = self._marcar_terminal(st_base, "MUERTE")
                return [
                    (
                        config.PROB_DISPARAR_RIFLE,
                        st_win,
                        config.RECOMPENSA_VICTORIA,
                        True,
                        "Disparas el rifle y el alien es desintegrado. Has sobrevivido, por ahora.",
                    ),
                    (
                        round(1.0 - config.PROB_DISPARAR_RIFLE, 4),
                        st_lose,
                        config.RECOMPENSA_MUERTE,
                        True,
                        "Tu puntería no es tan buena cómo pensabas. En un segundo el rifle cae al suelo, junto con tus manos.",
                    ),
                ]

            st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
            return [(
                1.0,
                st_muerte,
                config.RECOMPENSA_MUERTE,
                True,
                "Has tomado malas decisiones. De un momento a otro, el alien acaba contigto.",
            )]

        # 2. Procesamiento normal de acciones válidas
        recompensa = config.RECOMPENSA_PASO
        st = state._replace(turnos_globales=t_global, turnos_sala=state.turnos_sala + 1)

        if verbo == "observar":
            msg = generar_texto_observacion(state)
            return [self._evaluar_acecho_alien(st, config.RECOMPENSA_OBSERVAR, msg)]

        if verbo == "ir":
            conexiones_sala = CONEXIONES[state.sala]
            if arg not in conexiones_sala:
                return [self._evaluar_acecho_alien(st, recompensa, f"No hay ningún acceso hacia el {arg}.")]

            destino, tipo_puerta = conexiones_sala[arg]
            puede_pasar = (
                tipo_puerta == "ABIERTA"
                or (tipo_puerta == "FORZABLE" and state.puerta_nav_forzada)
                or (tipo_puerta == "AVERIADA" and state.puerta_desbloqueada == destino)
            )

            if puede_pasar:
                st_mov = st._replace(sala=destino, turnos_sala=1)
                mensaje = f"Avanzas hacia {destino}. {generar_texto_entrada(destino)}"
                return [self._evaluar_acecho_alien(st_mov, recompensa, mensaje)]
            return [self._evaluar_acecho_alien(st, recompensa, f"La puerta hacia {destino} está bloqueada o averiada.")]

        if verbo == "forzar":
            if state.sala == "pasillo_norte" and arg == "navegacion" and not state.puerta_nav_forzada:
                st_exito = st._replace(puerta_nav_forzada=True)
                st_fallo = st

                _, s_ok, r_ok, term_ok, msg_ok = self._evaluar_acecho_alien(
                    st_exito, recompensa, "Fuerzas con éxito la puerta hacia la sala de Navegación."
                )
                _, s_fail, r_fail, term_fail, msg_fail = self._evaluar_acecho_alien(
                    st_fallo, recompensa, "Escuchas un ruido mecánico, pero la puerta sigue trabada."
                )

                return [
                    (config.PROB_FORZAR_PUERTA, s_ok, r_ok, term_ok, msg_ok),
                    (round(1.0 - config.PROB_FORZAR_PUERTA, 4), s_fail, r_fail, term_fail, msg_fail),
                ]
            return [self._evaluar_acecho_alien(st, recompensa, "Aquí no hay ninguna puerta que puedas forzar.")]

        if verbo == "reparar":
            objetivo = arg if arg in (
                destino for _, (destino, tipo) in CONEXIONES[state.sala].items() if tipo == "AVERIADA"
            ) else None
            if objetivo and state.tiene_kit and state.puerta_reparada is None:
                st_rep = st._replace(puerta_reparada=objetivo)
                return [self._evaluar_acecho_alien(st_rep, recompensa, f"Reparas el panel de la puerta hacia {objetivo}.")]
            return [self._evaluar_acecho_alien(st, recompensa, "No puedes reparar ninguna puerta aquí.")]

        if verbo == "desbloquear":
            objetivo = arg if arg in (
                destino for _, (destino, tipo) in CONEXIONES[state.sala].items() if tipo == "AVERIADA"
            ) else None
            if (
                objetivo
                and state.puerta_reparada == objetivo
                and state.tiene_datapad
                and not state.datapad_usado
            ):
                st_desb = st._replace(datapad_usado=True, puerta_desbloqueada=objetivo)
                return [
                    self._evaluar_acecho_alien(
                        st_desb,
                        recompensa,
                        f"Usas el datapad maestro y abres la puerta hacia {objetivo}. La batería del datapad se agota.",
                    )
                ]
            return [self._evaluar_acecho_alien(st, recompensa, "No es posible desbloquearla.")]

        if verbo == "tomar":
            if arg in ("objeto", "kit_reparacion") and state.sala == "ingenieria" and not state.tiene_kit:
                st_kit = st._replace(tiene_kit=True)
                return [self._evaluar_acecho_alien(st_kit, recompensa + config.RECOMPENSA_ITEM_CLAVE, "Recoges el kit de reparación.")]

            if arg in ("objeto", "datapad_maestro") and state.sala == "navegacion" and not state.tiene_datapad:
                st_dp = st._replace(tiene_datapad=True)
                return [self._evaluar_acecho_alien(st_dp, recompensa + config.RECOMPENSA_ITEM_CLAVE, "Recoges el datapad maestro.")]

            if arg in ("objeto", "rifle_atomico") and state.sala == "armeria" and state.objeto_especial is None:
                st_rifle = st._replace(objeto_especial="RIFLE_ATOMICO")
                return [self._evaluar_acecho_alien(st_rifle, recompensa + config.RECOMPENSA_RIFLE, "Tomas el rifle atómico.")]

            if arg in ("objeto", "kit_regeneracion") and state.sala == "enfermeria" and state.objeto_especial is None:
                st_reg = st._replace(objeto_especial="KIT_REGENERACION")
                return [self._evaluar_acecho_alien(st_reg, recompensa, "Tomas el kit de regeneración.")]

            if arg in ("objeto", "cuchillo"):
                if state.sala == "cocina" and not state.tiene_cuchillo:
                    st_cuchillo = st._replace(tiene_cuchillo=True)
                    return [self._evaluar_acecho_alien(st_cuchillo, recompensa, "Recoges el cuchillo de chef. Sientes que necesitas algo con más poder de fuego.")]
                if state.sala == "cocina":
                    return [self._evaluar_acecho_alien(st, recompensa, "Ya recogiste el cuchillo de chef.")]
                return [self._evaluar_acecho_alien(st, recompensa, "No hay ningún cuchillo que recoger aquí.")]

            return [self._evaluar_acecho_alien(st, recompensa, "No hay ningún objeto útil que recoger aquí.")]

        if verbo == "usar":
            if arg == "capsula":
                if state.sala == "emergencia":
                    st_win = self._marcar_terminal(st, "VICTORIA_ESCAPE")
                    return [(1.0, st_win, config.RECOMPENSA_VICTORIA, True, "Entras a la cápsula y escapas existosamente de la nave.")]
                return [self._evaluar_acecho_alien(st, recompensa, "Aquí no hay cápsulas de escape.")]

            if arg == "pantalla":
                if state.sala == "entretencion" and not state.viendo_pelicula:
                    st_pantalla = st._replace(viendo_pelicula=True, alien_presente=True)
                    return [(
                        1.0,
                        st_pantalla,
                        recompensa,
                        False,
                        "Te sientas a ver una película. A la mitad de esta algo se sienta al lado tuyo. No te atreves a girar tu cabeza."
                        "Al final, aparece la opción de elegir el género de la siguiente película: horror, acción o drama.",
                    )]
                return [self._evaluar_acecho_alien(st, recompensa, "Aquí no hay ninguna pantalla que puedas usar.")]

            if arg == "cuchillo":
                if state.tiene_cuchillo:
                    return [self._evaluar_acecho_alien(st, recompensa, "Empuñas el cuchillo y atacas al aire. Por algún motivo.")]
                return [self._evaluar_acecho_alien(st, recompensa, "No tienes ningún cuchillo que usar.")]

        if verbo == "esperar":
            if state.sala == "armeria" and state.objeto_especial == "RIFLE_ATOMICO":
                st_acecho = st._replace(alien_presente=True)
                return [(1.0, st_acecho, recompensa, False, "Aguardas en silencio con el arma en tus manos.")]
            return [self._evaluar_acecho_alien(st, recompensa, "Esperas unos instantes en silencio...")]

        if (verbo == "acostarse" and arg == "cama") or (verbo == "interactuar" and arg == "sala"):
            if state.sala == "dormitorio":
                return [self._evaluar_acecho_alien(st, recompensa, "Te acuestas en una cama, una de las camas inferiores."
                                                   "Arriba puedes ver una nota dejada por uno de los miembros de la tripulación:"
                                                   "vaya mrd, no tiene sentdo q las cpsulas d scape tengn mjores adientos")]
            if verbo == "acostarse":
                return [self._evaluar_acecho_alien(st, recompensa, "No hay ninguna cama aquí.")]
            

        if verbo == "ver":
            return [self._evaluar_acecho_alien(st, recompensa, "No estás en la sala de entrenención.")]

        return [self._evaluar_acecho_alien(st, recompensa, "Acción no reconocida.")]

    def step(self, action: str) -> Tuple[GameState, float, bool, str]:
        transiciones = self.get_transitions(self.state, action)
        if len(transiciones) == 1:
            _, next_state, reward, done, msg = transiciones[0]
        else:
            probs = [t[0] for t in transiciones]
            idx = self.rng.choices(range(len(transiciones)), weights=probs, k=1)[0]
            _, next_state, reward, done, msg = transiciones[idx]

        self.state = next_state
        self.last_message = msg
        return next_state, reward, done, msg