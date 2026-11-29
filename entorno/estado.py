from collections import deque
from typing import Dict, List, Set
from entorno.entorno_nave import SpaceshipEnv, GameState, Transition


def construir_espacio_estados(env: SpaceshipEnv) -> Dict[GameState, Dict[str, List[Transition]]]:
    """
    Explora mediante BFS todos los estados alcanzables desde el estado inicial
    y retorna el modelo MDP completo: model[estado][accion] -> List[Transition].
    """
    inicio = env.initial_state()
    visitados: Set[GameState] = {inicio}
    cola = deque([inicio])
    modelo_mdp: Dict[GameState, Dict[str, List[Transition]]] = {}

    while cola:
        estado_actual = cola.popleft()
        modelo_mdp[estado_actual] = {}

        if estado_actual.terminal:
            continue

        for accion in env.actions:
            transiciones = env.get_transitions(estado_actual, accion)
            modelo_mdp[estado_actual][accion] = transiciones

            for _, siguiente_estado, _, _, _ in transiciones:
                if siguiente_estado not in visitados:
                    visitados.add(siguiente_estado)
                    cola.append(siguiente_estado)

    return modelo_mdp