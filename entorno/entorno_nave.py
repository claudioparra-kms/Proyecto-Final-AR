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
            "Despiertas en la sala de inicio de la nave averiada. Un alien acecha en las sombras. "
            f"{generar_texto_entrada(self.state.sala)}"
        )
        return self.state

    def parse_action(self, raw_action: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Analiza la entrada del usuario o agente.
        Retorna: (verbo_normalizado, argumento_normalizado, mensaje_error_sintaxis)
        Si mensaje_error_sintaxis no es None, no se debe consumir ningún turno.
        """
        limpio = raw_action.strip().lower().replace("_", " ")
        if not limpio:
            return None, None, "Debes ingresar una acción."

        partes = limpio.split()
        verbo = partes[0]
        if verbo == "acostarse" and partes[1:] == ["en", "cama"]:
            arg = "cama"
        else:
            arg = partes[1] if len(partes) > 1 else None

        if verbo not in GRAMATICA_ACCIONES:
            verbos_validos = ", ".join(GRAMATICA_ACCIONES.keys())
            return None, None, f"Comando '{verbo}' no reconocido. Acciones disponibles: {verbos_validos}."

        args_permitidos, msg_incompleto = GRAMATICA_ACCIONES[verbo]

        # Caso 1: Verbo que requiere argumento pero el jugador lo omitió (ej. "ir", "ver", "tomar")
        if args_permitidos and arg is None:
            return verbo, None, msg_incompleto

        # Caso 2: Verbo que requiere argumento pero recibió uno inválido (ej. "ir diagonal")
        if args_permitidos and arg not in args_permitidos:
            opciones = ", ".join(args_permitidos)
            return verbo, arg, f"'{arg}' no es válido para '{verbo}'. Opciones: {opciones}."

        # Caso 3: Verbo sin argumentos que recibió texto extra (ej. "observar norte")
        if not args_permitidos and arg is not None:
            return verbo, None, f"El comando '{verbo}' no requiere especificaciones adicionales."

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
                    f"{mensaje} El alien irrumpe en la enfermería y te arranca un brazo, pero el kit lo regenera. "
                    "Tras repetirlo con tus extremidades, devora tu cabeza instantáneamente."
                )
                return (1.0, st_muerte, config.RECOMPENSA_MUERTE, True, msg)

            st_acecho = state._replace(alien_presente=True)
            msg = f"{mensaje} ¡Escuchas un chillido metálico! El alien aparece frente a ti."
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
                if verbo == "ver" and arg in ("accion", "terror", "drama"):
                    st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
                    return [(
                        1.0,
                        st_muerte,
                        config.RECOMPENSA_MUERTE,
                        True,
                        "Eliges ese género, pero el alien prefiere romance. Te devora la cabeza.",
                    )]
                elif verbo == "observar":
                    msg = generar_texto_observacion(state) + " El alien espera que elijas la siguiente película."
                    st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
                    return [(
                        1.0,
                        st_muerte,
                        config.RECOMPENSA_MUERTE,
                        True,
                        f"{msg} Dudaste demasiado y el alien te devora.",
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
                        "¡Disparas el rifle atómico y desintegras al alien! Has sobrevivido.",
                    ),
                    (
                        round(1.0 - config.PROB_DISPARAR_RIFLE, 4),
                        st_lose,
                        config.RECOMPENSA_MUERTE,
                        True,
                        "El disparo falla por milímetros y el alien te embiste mortalmente.",
                    ),
                ]

            st_muerte = self._marcar_terminal(state._replace(turnos_globales=t_global), "MUERTE")
            return [(
                1.0,
                st_muerte,
                config.RECOMPENSA_MUERTE,
                True,
                "No lograste defenderte a tiempo y el alien acaba contigo.",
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

        if verbo == "forzar" and arg == "puerta":
            if state.sala == "pasillo_norte" and not state.puerta_nav_forzada:
                st_exito = st._replace(puerta_nav_forzada=True)
                st_fallo = st

                _, s_ok, r_ok, term_ok, msg_ok = self._evaluar_acecho_alien(
                    st_exito, recompensa, "Fuerzas con éxito la compuerta hacia Navegación."
                )
                _, s_fail, r_fail, term_fail, msg_fail = self._evaluar_acecho_alien(
                    st_fallo, recompensa, "La palanca resbala y haces ruido; la compuerta sigue trabada."
                )

                return [
                    (config.PROB_FORZAR_PUERTA, s_ok, r_ok, term_ok, msg_ok),
                    (round(1.0 - config.PROB_FORZAR_PUERTA, 4), s_fail, r_fail, term_fail, msg_fail),
                ]
            return [self._evaluar_acecho_alien(st, recompensa, "Aquí no hay ninguna puerta que puedas forzar.")]

        if verbo == "reparar" and arg == "puerta":
            objetivo = obtener_puerta_averiada_adyacente(state.sala)
            if objetivo and state.tiene_kit and state.puerta_reparada is None:
                st_rep = st._replace(puerta_reparada=objetivo)
                return [self._evaluar_acecho_alien(st_rep, recompensa, f"Reparas el panel de la puerta hacia {objetivo}.")]
            return [self._evaluar_acecho_alien(st, recompensa, "No puedes reparar ninguna puerta aquí (requiere kit y puerta averiada).")]

        if verbo == "desbloquear" and arg == "puerta":
            objetivo = obtener_puerta_averiada_adyacente(state.sala)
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
                        f"Usas el datapad maestro (se agota su batería) y abres la puerta hacia {objetivo}.",
                    )
                ]
            return [self._evaluar_acecho_alien(st, recompensa, "No es posible desbloquear (requiere puerta reparada y datapad disponible).")]

        if verbo == "tomar" and arg == "objeto":
            if state.sala == "ingenieria" and not state.tiene_kit:
                st_kit = st._replace(tiene_kit=True)
                return [self._evaluar_acecho_alien(st_kit, recompensa + config.RECOMPENSA_ITEM_CLAVE, "Recoges el kit de reparación.")]

            if state.sala == "navegacion" and not state.tiene_datapad:
                st_dp = st._replace(tiene_datapad=True)
                return [self._evaluar_acecho_alien(st_dp, recompensa + config.RECOMPENSA_ITEM_CLAVE, "Recoges el datapad maestro.")]

            if state.sala == "armeria" and state.objeto_especial is None:
                st_rifle = st._replace(objeto_especial="RIFLE_ATOMICO")
                return [self._evaluar_acecho_alien(st_rifle, recompensa + config.RECOMPENSA_RIFLE, "Tomas el rifle atómico.")]

            if state.sala == "enfermeria" and state.objeto_especial is None:
                st_reg = st._replace(objeto_especial="KIT_REGENERACION")
                return [self._evaluar_acecho_alien(st_reg, recompensa, "Tomas el kit de regeneración.")]

            if state.sala == "cocina":
                return [self._evaluar_acecho_alien(st, recompensa, "En la cocina hay un cuchillo de chef. Usa 'tomar cuchillo' para recogerlo.")]

            return [self._evaluar_acecho_alien(st, recompensa, "No hay ningún objeto útil que recoger aquí.")]

        if verbo == "tomar" and arg == "cuchillo":
            if state.sala == "cocina" and not state.tiene_cuchillo:
                st_cuchillo = st._replace(tiene_cuchillo=True)
                return [self._evaluar_acecho_alien(st_cuchillo, recompensa, "Recoges el cuchillo de chef.")]
            if state.sala == "cocina":
                return [self._evaluar_acecho_alien(st, recompensa, "Ya recogiste el cuchillo de chef.")]
            return [self._evaluar_acecho_alien(st, recompensa, "No hay ningún cuchillo que recoger aquí.")]

        if verbo == "usar" and arg == "capsula":
            if state.sala == "emergencia":
                st_win = self._marcar_terminal(st, "VICTORIA_ESCAPE")
                return [(1.0, st_win, config.RECOMPENSA_VICTORIA, True, "¡Entras en la cápsula de escape y eyectas lejos de la nave!")]
            return [self._evaluar_acecho_alien(st, recompensa, "Aquí no hay cápsulas de escape.")]

        if verbo == "esperar":
            if state.sala == "armeria" and state.objeto_especial == "RIFLE_ATOMICO":
                st_acecho = st._replace(alien_presente=True)
                return [(1.0, st_acecho, recompensa, False, "Aguardas en silencio con el rifle listo... ¡El alien entra en la armería!")]
            return [self._evaluar_acecho_alien(st, recompensa, "Esperas unos instantes en silencio...")]

        if (verbo == "acostarse" and arg == "cama") or (verbo == "interactuar" and arg == "sala"):
            if state.sala == "dormitorio":
                return [self._evaluar_acecho_alien(st, recompensa, "Te acuestas en una cama: los asientos de las cápsulas son mucho más cómodos.")]
            if verbo == "acostarse":
                return [self._evaluar_acecho_alien(st, recompensa, "No hay una cama donde puedas acostarte aquí.")]
            if state.sala == "entretencion" and not state.viendo_pelicula:
                st_cine = st._replace(viendo_pelicula=True, alien_presente=True)
                return [(
                    1.0,
                    st_cine,
                    recompensa,
                    False,
                    "Te sientas a ver una película. A mitad de función el alien se sienta a tu lado. Al terminar, debes elegir el siguiente género.",
                )]
            return [self._evaluar_acecho_alien(st, recompensa, "No hay nada especial con lo que interactuar aquí.")]

        if verbo == "ver":
            return [self._evaluar_acecho_alien(st, recompensa, "No estás viendo ninguna película en este momento.")]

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