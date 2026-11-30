# agentes/base.py

import random
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Sequence


class AgenteBase(ABC):
    def __init__(
        self,
        acciones: Sequence[str],
        gamma: float = 0.95,
        seed: Optional[int] = None,
    ):
        self.acciones = tuple(acciones)
        self.gamma = gamma
        self.rng = random.Random(seed)
        self.politica: Dict[Any, str] = {}
        self.estadisticas_entrenamiento: Dict[str, Any] = {}

    # Ejecutar método de aprendizaje
    @abstractmethod
    def entrenar(self, *args, **kwargs) -> Dict[str, Any]:
        raise NotImplementedError

    # Escoge la acción dictada por la política
    def seleccionar_accion(self, estado: Any, explorar: bool = False) -> str:
        if estado in self.politica:
            return self.politica[estado]
        return self.rng.choice(self.acciones)