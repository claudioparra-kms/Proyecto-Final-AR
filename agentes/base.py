import pickle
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

    @abstractmethod
    def entrenar(self, *args, **kwargs) -> Dict[str, Any]:
        raise NotImplementedError

    def seleccionar_accion(self, estado: Any, explorar: bool = False) -> str:
        if estado in self.politica:
            return self.politica[estado]
        return self.rng.choice(self.acciones)

    def guardar_politica(self, ruta_archivo: str) -> None:
        payload = {
            "politica": self.politica,
            "gamma": self.gamma,
            "estadisticas": self.estadisticas_entrenamiento,
        }
        with open(ruta_archivo, "wb") as f:
            pickle.dump(payload, f)

    def cargar_politica(self, ruta_archivo: str) -> None:
        with open(ruta_archivo, "rb") as f:
            payload = pickle.load(f)
        self.politica = payload["politica"]
        self.gamma = payload.get("gamma", self.gamma)
        self.estadisticas_entrenamiento = payload.get("estadisticas", {})