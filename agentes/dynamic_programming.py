import time
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple
from agentes.base import AgenteBase


class AgenteProgramacionDinamica(AgenteBase):
    def __init__(
        self,
        env: Any,
        gamma: float = 0.95,
        theta: float = 1e-6,
        metodo: str = "value_iteration",
        seed: Optional[int] = None,
        v_referencia: Optional[Dict[Any, float]] = None,
    ):
        super().__init__(acciones=env.actions, gamma=gamma, seed=seed)
        self.env = env
        self.theta = theta
        if metodo not in ("value_iteration", "policy_iteration"):
            raise ValueError("Método debe ser 'value_iteration' o 'policy_iteration'.")
        self.metodo = metodo

        self.V: Dict[Any, float] = {}
        self.Q: Dict[Any, Dict[str, float]] = {}
        self.modelo_mdp: Dict[Any, Dict[str, List[Tuple]]] = {}

        self.v_referencia = v_referencia
        self.traza_tiempo: List[float] = []
        self.traza_error: List[float] = []
        self.traza_mejoras: List[float] = []
        self._t_metricas = 0.0

    def _registrar_traza(self, t_computo: float) -> None:
        if self.v_referencia is None:
            return
        t0 = time.perf_counter()
        error = max(abs(self.V[s] - v) for s, v in self.v_referencia.items())
        self.traza_tiempo.append(t_computo)
        self.traza_error.append(error)
        self._t_metricas += time.perf_counter() - t0

    def _construir_modelo_alcanzable(self) -> None:
        inicio = self.env.initial_state()
        visitados: Set[Any] = {inicio}
        cola = deque([inicio])
        self.modelo_mdp.clear()

        while cola:
            estado = cola.popleft()
            self.modelo_mdp[estado] = {}

            if getattr(estado, "terminal", False):
                continue

            for accion in self.acciones:
                transiciones = self.env.get_transitions(estado, accion)
                self.modelo_mdp[estado][accion] = transiciones

                for transicion in transiciones:
                    siguiente_estado = transicion[1]
                    if siguiente_estado not in visitados:
                        visitados.add(siguiente_estado)
                        cola.append(siguiente_estado)

    def _valor_accion(self, estado: Any, accion: str) -> float:
        total = 0.0
        for transicion in self.modelo_mdp[estado][accion]:
            prob, sig_estado, recompensa, es_terminal = transicion[:4]
            valor_futuro = 0.0 if es_terminal else self.V.get(sig_estado, 0.0)
            total += prob * (recompensa + self.gamma * valor_futuro)
        return total

    def _extraer_politica_optima(self) -> None:
        """Deriva pi*(s) = argmax_a Q(s, a) y guarda los valores Q(s, a) finales."""
        self.politica.clear()
        self.Q.clear()

        for estado, transiciones_por_accion in self.modelo_mdp.items():
            if getattr(estado, "terminal", False) or not transiciones_por_accion:
                continue

            self.Q[estado] = {}
            mejor_accion = self.acciones[0]
            mejor_valor = float("-inf")

            for accion in self.acciones:
                q_sa = self._valor_accion(estado, accion)
                self.Q[estado][accion] = q_sa
                if q_sa > mejor_valor:
                    mejor_valor = q_sa
                    mejor_accion = accion

            self.politica[estado] = mejor_accion

    def _ejecutar_value_iteration(self) -> Tuple[int, List[float]]:
        self.V = {estado: 0.0 for estado in self.modelo_mdp}
        historial_delta: List[float] = []
        iteraciones = 0
        t_computo = 0.0

        while True:
            t_barrido = time.perf_counter()
            delta = 0.0
            iteraciones += 1

            for estado in self.modelo_mdp:
                if getattr(estado, "terminal", False):
                    continue

                v_anterior = self.V[estado]
                mejor_valor = max(
                    self._valor_accion(estado, accion) for accion in self.acciones
                )
                self.V[estado] = mejor_valor
                delta = max(delta, abs(v_anterior - mejor_valor))

            t_computo += time.perf_counter() - t_barrido
            historial_delta.append(delta)
            self._registrar_traza(t_computo)
            if delta < self.theta:
                break

        self._extraer_politica_optima()
        return iteraciones, historial_delta

    def _ejecutar_policy_iteration(self) -> Tuple[int, List[float]]:
        self.V = {estado: 0.0 for estado in self.modelo_mdp}
        self.politica = {
            estado: self.acciones[0]
            for estado in self.modelo_mdp
            if not getattr(estado, "terminal", False)
        }
        historial_delta: List[float] = []
        iteraciones = 0
        t_computo = 0.0

        while True:
            iteraciones += 1
            v_antes_iteracion = self.V.copy()

            # 1. Evaluación de política actual hasta delta < theta
            while True:
                t_barrido = time.perf_counter()
                delta_eval = 0.0
                for estado in self.politica:
                    v_anterior = self.V[estado]
                    accion_actual = self.politica[estado]
                    self.V[estado] = self._valor_accion(estado, accion_actual)
                    delta_eval = max(delta_eval, abs(v_anterior - self.V[estado]))
                t_computo += time.perf_counter() - t_barrido
                self._registrar_traza(t_computo)
                if delta_eval < self.theta:
                    break

            # Registrar cambio máximo global de V(s) en la iteración externa k
            delta_global = max(
                abs(self.V[s] - v_antes_iteracion[s]) for s in self.V
            )
            historial_delta.append(delta_global)

            # 2. Mejora de política
            t_mejora = time.perf_counter()
            politica_estable = True
            for estado in self.politica:
                accion_anterior = self.politica[estado]
                q_anterior = self._valor_accion(estado, accion_anterior)
                mejor_accion = max(
                    self.acciones, key=lambda a: self._valor_accion(estado, a)
                )
                if self._valor_accion(estado, mejor_accion) > q_anterior + 1e-9:
                    self.politica[estado] = mejor_accion
                    politica_estable = False
            t_computo += time.perf_counter() - t_mejora
            if not politica_estable and self.v_referencia is not None:
                self.traza_mejoras.append(t_computo)

            if politica_estable:
                historial_delta.append(0.0)
                break

        self._extraer_politica_optima()
        return iteraciones, historial_delta

    def entrenar(self) -> Dict[str, Any]:
        t_inicio = time.perf_counter()
        self._construir_modelo_alcanzable()
        t_modelo = time.perf_counter() - t_inicio

        self._t_metricas = 0.0
        self.traza_tiempo, self.traza_error, self.traza_mejoras = [], [], []
        t_conv_inicio = time.perf_counter()
        if self.metodo == "value_iteration":
            iteraciones, historial_delta = self._ejecutar_value_iteration()
        else:
            iteraciones, historial_delta = self._ejecutar_policy_iteration()
        t_convergencia = time.perf_counter() - t_conv_inicio - self._t_metricas

        estado_inicial = self.env.initial_state()
        self.estadisticas_entrenamiento = {
            "algoritmo": f"DP ({self.metodo})",
            "estados_alcanzables": len(self.modelo_mdp),
            "iteraciones": iteraciones,
            "tiempo_construccion_modelo_s": round(t_modelo, 6),
            "tiempo_convergencia_s": round(t_convergencia, 6),
            "tiempo_total_s": round(t_modelo + t_convergencia, 6),
            "valor_estado_inicial": round(self.V.get(estado_inicial, 0.0), 4),
            "accion_optima_inicial": self.politica.get(estado_inicial),
            "historial_delta": historial_delta,
            "traza_tiempo": self.traza_tiempo,
            "traza_error": self.traza_error,
            "traza_mejoras": self.traza_mejoras,
        }
        return self.estadisticas_entrenamiento