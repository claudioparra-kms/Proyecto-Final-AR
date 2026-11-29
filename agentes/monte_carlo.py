import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
import config
from agentes.base import AgenteBase


class AgenteMonteCarlo(AgenteBase):
    def __init__(
        self,
        env: Any,
        gamma: Optional[float] = None,
        metodo: str = "first_visit",
        politica_suave_fija: bool = True,
        epsilon: float = 0.1,
        epsilon_inicial: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.99993,
        max_pasos_episodio: int = 60,
        seed: Optional[int] = None,
    ):
        if metodo not in ("first_visit", "every_visit"):
            raise ValueError("El parámetro 'metodo' debe ser 'first_visit' o 'every_visit'.")

        gamma_efectivo = gamma if gamma is not None else getattr(config, "GAMMA", 0.95)
        super().__init__(acciones=env.actions, gamma=gamma_efectivo, seed=seed)

        self.env = env
        self.metodo = metodo
        self.politica_suave_fija = politica_suave_fija

        # Si politica_suave_fija=True, usa epsilon constante
        # Si politica_suave_fija=False, aplica decaimiento gradual desde epsilon_inicial hasta epsilon_min
        self.epsilon_constante = epsilon
        self.epsilon_inicial = epsilon_inicial
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.epsilon = self.epsilon_constante if politica_suave_fija else self.epsilon_inicial
        self.max_pasos_episodio = max_pasos_episodio

        num_acciones = len(self.acciones)
        prob_uniforme = 1.0 / num_acciones

        self.Q: Dict[Any, Dict[str, float]] = defaultdict(
            lambda: {a: 0.0 for a in self.acciones}
        )
        self.N: Dict[Any, Dict[str, int]] = defaultdict(
            lambda: {a: 0 for a in self.acciones}
        )

        self.pi_soft: Dict[Any, Dict[str, float]] = defaultdict(
            lambda: {a: prob_uniforme for a in self.acciones}
        )

    def _argmax_aleatorio(self, estado: Any) -> str:
        valores_q = self.Q[estado]
        max_q = max(valores_q.values())
        mejores = [a for a, q in valores_q.items() if q == max_q]
        return self.rng.choice(mejores)

    def _actualizar_politica_soft(self, estado: Any) -> None:
        a_estrella = self._argmax_aleatorio(estado)
        num_acciones = len(self.acciones)
        prob_no_optima = self.epsilon / num_acciones
        prob_optima = 1.0 - self.epsilon + prob_no_optima

        dist_estado = self.pi_soft[estado]
        for a in self.acciones:
            dist_estado[a] = prob_optima if a == a_estrella else prob_no_optima

    def seleccionar_accion(self, estado: Any, explorar: bool = False) -> str:
        if explorar:
            if estado not in self.pi_soft:
                return self.rng.choice(self.acciones)
            probs = [self.pi_soft[estado][a] for a in self.acciones]
            return self.rng.choices(self.acciones, weights=probs, k=1)[0]

        if estado in self.Q:
            return self._argmax_aleatorio(estado)

        if estado in self.politica:
            return self.politica[estado]

        return self.rng.choice(self.acciones)

    def _generar_episodio(self) -> Tuple[List[Tuple[Any, str, float]], str]:
        trayectoria: List[Tuple[Any, str, float]] = []
        estado = self.env.reset()
        pasos = 0

        while not getattr(estado, "terminal", False) and pasos < self.max_pasos_episodio:
            accion = self.seleccionar_accion(estado, explorar=True)
            siguiente_estado, recompensa, done, _ = self.env.step(accion)
            trayectoria.append((estado, accion, recompensa))
            estado = siguiente_estado
            pasos += 1
            if done:
                break

        desenlace = getattr(estado, "resultado", None) or "TRUNCADO"
        return trayectoria, desenlace

    def _extraer_politica_determinista(self) -> None:
        self.politica.clear()
        for estado in self.Q:
            if not getattr(estado, "terminal", False):
                self.politica[estado] = self._argmax_aleatorio(estado)

    def entrenar(
        self,
        num_episodios: int = 60000,
        ventana_log: int = 1000,
    ) -> Dict[str, Any]:
        t_inicio = time.perf_counter()
        self.epsilon = self.epsilon_constante if self.politica_suave_fija else self.epsilon_inicial

        historial_retornos: List[float] = []
        historial_longitudes: List[int] = []
        historial_q_inicial: List[float] = []
        conteo_resultados: Dict[str, int] = {
            "VICTORIA_ESCAPE": 0,
            "VICTORIA_ALIEN": 0,
            "MUERTE": 0,
            "TRUNCADO": 0,
        }

        estado_inicial = self.env.initial_state()

        for _ in range(num_episodios):
            trayectoria, desenlace = self._generar_episodio()
            conteo_resultados[desenlace] = conteo_resultados.get(desenlace, 0) + 1

            primeras_visitas: Dict[Tuple[Any, str], int] = {}
            if self.metodo == "first_visit":
                for idx, (s, a, _) in enumerate(trayectoria):
                    if (s, a) not in primeras_visitas:
                        primeras_visitas[(s, a)] = idx

            G = 0.0
            retorno_episodio = 0.0

            for t in range(len(trayectoria) - 1, -1, -1):
                s_t, a_t, r_t1 = trayectoria[t]
                G = self.gamma * G + r_t1
                retorno_episodio += r_t1

                debe_actualizar = (
                    self.metodo == "every_visit"
                    or primeras_visitas[(s_t, a_t)] == t
                )

                if debe_actualizar:
                    self.N[s_t][a_t] += 1
                    n = self.N[s_t][a_t]
                    q_actual = self.Q[s_t][a_t]
                    self.Q[s_t][a_t] = q_actual + (1.0 / n) * (G - q_actual)
                    self._actualizar_politica_soft(s_t)

            historial_retornos.append(retorno_episodio)
            historial_longitudes.append(len(trayectoria))
            historial_q_inicial.append(max(self.Q[estado_inicial].values()))

            if not self.politica_suave_fija:
                self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

        self._extraer_politica_determinista()
        t_total = time.perf_counter() - t_inicio

        ultimos_n = min(ventana_log, num_episodios)
        retorno_promedio_final = sum(historial_retornos[-ultimos_n:]) / ultimos_n
        victorias_totales = (
            conteo_resultados["VICTORIA_ESCAPE"] + conteo_resultados["VICTORIA_ALIEN"]
        )

        tipo_pol = f"ε-soft (ε={self.epsilon_constante})" if self.politica_suave_fija else "ε-decay"
        etiqueta = f"MC {self.metodo} [{tipo_pol}]"

        self.estadisticas_entrenamiento = {
            "algoritmo": etiqueta,
            "metodo": self.metodo,
            "politica_suave_fija": self.politica_suave_fija,
            "episodios": num_episodios,
            "estados_descubiertos": len(self.Q),
            "tiempo_total_s": round(t_total, 4),
            "epsilon_final": round(self.epsilon, 4),
            "valor_estado_inicial_estimado": round(max(self.Q[estado_inicial].values()), 4),
            "accion_optima_inicial": self.politica.get(estado_inicial),
            "retorno_promedio_ultimos_episodios": round(retorno_promedio_final, 4),
            "tasa_victoria_entrenamiento": round(victorias_totales / num_episodios, 4),
            "conteo_resultados": conteo_resultados,
            "historial_retornos": historial_retornos,
            "historial_longitudes": historial_longitudes,
            "historial_q_inicial": historial_q_inicial,
        }
        return self.estadisticas_entrenamiento