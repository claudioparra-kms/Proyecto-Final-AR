import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple
import config
from agentes.base import AgenteBase


class AgenteMonteCarlo(AgenteBase):
    def __init__(
        self,
        env: Any,
        gamma: Optional[float] = None,
        epsilon_inicial: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.9995,
        valor_inicial_q: float = 0.0,
        max_pasos_episodio: int = 60,
        seed: Optional[int] = None,
        
    ):
        gamma_efectivo = gamma if gamma is not None else getattr(config, "GAMMA", 0.95)
        super().__init__(acciones=env.actions, gamma=gamma_efectivo, seed=seed)
        self.env = env
        self.epsilon_inicial = epsilon_inicial
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.epsilon = epsilon_inicial
        self.alpha: Optional[float] = 0.05
        self.valor_inicial_q = valor_inicial_q
        self.max_pasos_episodio = max_pasos_episodio

        self.Q: Dict[Any, Dict[str, float]] = defaultdict(
            lambda: {a: self.valor_inicial_q for a in self.acciones}
        )
        self.N: Dict[Any, Dict[str, int]] = defaultdict(
            lambda: {a: 0 for a in self.acciones}
        )

    def _mejor_accion_aleatoria(self, estado: Any) -> str:
        valores_q = self.Q[estado]
        max_q = max(valores_q.values())
        mejores = [a for a, q in valores_q.items() if q == max_q]
        return self.rng.choice(mejores)

    def seleccionar_accion(self, estado: Any, explorar: bool = False) -> str:
        if explorar and self.rng.random() < self.epsilon:
            return self.rng.choice(self.acciones)

        if estado in self.Q:
            return self._mejor_accion_aleatoria(estado)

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

    def _extraer_politica_greedy(self) -> None:
        self.politica.clear()
        for estado in self.Q:
            if not getattr(estado, "terminal", False):
                self.politica[estado] = self._mejor_accion_aleatoria(estado)

    def entrenar(
        self,
        num_episodios: int = 15000,
        ventana_log: int = 500,
    ) -> Dict[str, Any]:
        t_inicio = time.perf_counter()
        self.epsilon = self.epsilon_inicial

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

        for ep in range(1, num_episodios + 1):
            trayectoria, desenlace = self._generar_episodio()
            conteo_resultados[desenlace] = conteo_resultados.get(desenlace, 0) + 1

            primeras_visitas: Dict[Tuple[Any, str], int] = {}
            for idx, (s, a, _) in enumerate(trayectoria):
                if (s, a) not in primeras_visitas:
                    primeras_visitas[(s, a)] = idx

            G = 0.0
            retorno_episodio = 0.0
            for t in range(len(trayectoria) - 1, -1, -1):
                s_t, a_t, r_t1 = trayectoria[t]
                G = self.gamma * G + r_t1
                retorno_episodio += r_t1

                if primeras_visitas[(s_t, a_t)] == t:
                    self.N[s_t][a_t] += 1
                    n = self.N[s_t][a_t]
                    q_actual = self.Q[s_t][a_t]
                    # Actualización por promedio incremental
                    self.Q[s_t][a_t] = q_actual + (1.0 / n) * (G - q_actual)

            historial_retornos.append(retorno_episodio)
            historial_longitudes.append(len(trayectoria))
            historial_q_inicial.append(max(self.Q[estado_inicial].values()))

            # Decaimiento de epsilon
            self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

        self._extraer_politica_greedy()
        t_total = time.perf_counter() - t_inicio

        ultimos_n = min(ventana_log, num_episodios)
        retorno_promedio_final = sum(historial_retornos[-ultimos_n:]) / ultimos_n
        victorias_totales = (
            conteo_resultados["VICTORIA_ESCAPE"] + conteo_resultados["VICTORIA_ALIEN"]
        )

        self.estadisticas_entrenamiento = {
            "algoritmo": "First-Visit Monte Carlo Control",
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