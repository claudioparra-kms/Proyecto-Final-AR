import os
import sys
import inspect
from typing import Any, Dict, List, Type
import matplotlib.pyplot as plt

# Asegurar importaciones desde la raíz del proyecto
RAIZ_PROYECTO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ_PROYECTO not in sys.path:
    sys.path.insert(0, RAIZ_PROYECTO)

import config
import entorno.entorno_nave as modulo_entorno
from agentes import AgenteProgramacionDinamica
from agentes import AgenteMonteCarlo


def obtener_clase_entorno() -> Type[Any]:
    for _, obj in inspect.getmembers(modulo_entorno, inspect.isclass):
        if obj.__module__ == modulo_entorno.__name__ and hasattr(obj, "get_transitions"):
            return obj
    raise ImportError("No se encontró ninguna clase de entorno válida en entorno/entorno_nave.py")


def evaluar_politica(
    clase_entorno: Type[Any],
    agente: Any,
    episodios_eval: int = 500,
    max_pasos: int = 60,
    seed_base: int = 1000,
) -> Dict[str, Any]:
    retornos: List[float] = []
    pasos_lista: List[int] = []
    desenlaces = {
        "VICTORIA_ESCAPE": 0,
        "VICTORIA_ALIEN": 0,
        "MUERTE": 0,
        "TRUNCADO": 0,
    }

    for i in range(episodios_eval):
        env_eval = clase_entorno(seed=seed_base + i)
        estado = env_eval.reset()
        retorno_ep = 0.0
        pasos = 0

        while not getattr(estado, "terminal", False) and pasos < max_pasos:
            accion = agente.seleccionar_accion(estado, explorar=False)
            estado, recompensa, done, _ = env_eval.step(accion)
            retorno_ep += recompensa
            pasos += 1
            if done:
                break

        res = getattr(estado, "resultado", None) or "TRUNCADO"
        desenlaces[res] = desenlaces.get(res, 0) + 1
        retornos.append(retorno_ep)
        pasos_lista.append(pasos)

    victorias = desenlaces["VICTORIA_ESCAPE"] + desenlaces["VICTORIA_ALIEN"]
    return {
        "episodios": episodios_eval,
        "retorno_promedio": round(sum(retornos) / episodios_eval, 4),
        "pasos_promedio": round(sum(pasos_lista) / episodios_eval, 2),
        "tasa_victoria_pct": round((victorias / episodios_eval) * 100.0, 2),
        "pct_escape": round((desenlaces["VICTORIA_ESCAPE"] / episodios_eval) * 100.0, 2),
        "pct_matar_alien": round((desenlaces["VICTORIA_ALIEN"] / episodios_eval) * 100.0, 2),
        "pct_muerte": round((desenlaces["MUERTE"] / episodios_eval) * 100.0, 2),
        "desenlaces": desenlaces,
    }


def generar_graficas(
    stats_vi: Dict[str, Any],
    stats_pi: Dict[str, Any],
    stats_mc: Dict[str, Any],
    carpeta_salida: str,
) -> None:

    os.makedirs(carpeta_salida, exist_ok=True)
    v_optimo = stats_vi["valor_estado_inicial"]

    # 1. Convergencia de Programación Dinámica
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(range(1, len(stats_vi["historial_delta"]) + 1), stats_vi["historial_delta"], label="Value Iteration", linewidth=2)
    ax.plot(range(1, len(stats_pi["historial_delta"]) + 1), stats_pi["historial_delta"], label="Policy Iteration", linestyle="--", linewidth=2)
    ax.set_yscale("log")
    ax.set_title("Convergencia de Programación Dinámica (Cambio máximo Δ)")
    ax.set_xlabel("Iteración / Barrido")
    ax.set_ylabel("Δ (escala log)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "convergencia_dp.png"), dpi=150)
    plt.close(fig)

    # 2. Convergencia de Monte Carlo vs Valor Óptimo de DP
    q_hist = stats_mc["historial_q_inicial"]
    ret_hist = stats_mc["historial_retornos"]
    ventana = max(1, len(ret_hist) // 50)
    media_movil_ret = [
        sum(ret_hist[max(0, i - ventana): i + 1]) / len(ret_hist[max(0, i - ventana): i + 1])
        for i in range(len(ret_hist))
    ]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
    episodios = range(1, len(q_hist) + 1)

    ax1.plot(episodios, q_hist, color="#1f77b4", label="MC: max_a Q(s0, a)", linewidth=1.5)
    ax1.axhline(v_optimo, color="#d62728", linestyle="--", label=f"DP Óptimo: V*(s0) = {v_optimo:.2f}")
    ax1.set_ylabel("Valor del Estado Inicial")
    ax1.set_title("Estimación de Valor Inicial y Retorno Acumulado: Monte Carlo vs DP")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    ax2.plot(episodios, media_movil_ret, color="#2ca02c", label=f"Retorno medio móvil (ventana={ventana})")
    ax2.set_xlabel("Episodios de Entrenamiento")
    ax2.set_ylabel("Retorno del Episodio")
    ax2.grid(True, alpha=0.3)
    ax2.legend()

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "comparacion_mc_vs_dp.png"), dpi=150)
    plt.close(fig)
    print(f"[OK] Gráficas guardadas en: {carpeta_salida}")


def ejecutar_experimento(num_episodios_mc: int = 20000, seed: int = 42) -> None:
    ClaseEntorno = obtener_clase_entorno()
    gamma = getattr(config, "GAMMA", 0.95)
    theta = getattr(config, "THETA", 1e-6)

    carpeta_resultados = os.path.join(RAIZ_PROYECTO, "resultados")
    carpeta_politicas = os.path.join(carpeta_resultados, "politicas")
    carpeta_graficas = os.path.join(carpeta_resultados, "graficas")
    os.makedirs(carpeta_politicas, exist_ok=True)

    print("=" * 72)
    print("  COMPARACIÓN EXPERIMENTAL: PROGRAMACIÓN DINÁMICA VS MONTE CARLO")
    print("=" * 72)

    # 1. Programación Dinámica - Value Iteration
    env_vi = ClaseEntorno(seed=seed)
    agente_vi = AgenteProgramacionDinamica(
        env_vi, gamma=gamma, theta=theta, metodo="value_iteration", seed=seed
    )
    stats_vi = agente_vi.entrenar()
    agente_vi.guardar_politica(os.path.join(carpeta_politicas, "politica_dp_vi.pkl"))

    # 2. Programación Dinámica - Policy Iteration
    env_pi = ClaseEntorno(seed=seed)
    agente_pi = AgenteProgramacionDinamica(
        env_pi, gamma=gamma, theta=theta, metodo="policy_iteration", seed=seed
    )
    stats_pi = agente_pi.entrenar()
    agente_pi.guardar_politica(os.path.join(carpeta_politicas, "politica_dp_pi.pkl"))

    # 3. Monte Carlo Control (First-Visit)
    env_mc = ClaseEntorno(seed=seed)
    agente_mc = AgenteMonteCarlo(
        env_mc,
        gamma=gamma,
        epsilon_inicial=1.0,
        epsilon_min=0.05,
        epsilon_decay=0.9997,
        valor_inicial_q=5.0,  # Inicialización ligeramente optimista para explorar puertas/objetos
        seed=seed,
    )
    stats_mc = agente_mc.entrenar(num_episodios=num_episodios_mc)
    agente_mc.guardar_politica(os.path.join(carpeta_politicas, "politica_mc.pkl"))

    # 4. Evaluación Greedy de las políticas resultantes
    eval_vi = evaluar_politica(ClaseEntorno, agente_vi, episodios_eval=500)
    eval_pi = evaluar_politica(ClaseEntorno, agente_pi, episodios_eval=500)
    eval_mc = evaluar_politica(ClaseEntorno, agente_mc, episodios_eval=500)

    # 5. Reporte tabular en consola
    print(f"\nParámetros globales: gamma={gamma} | theta={theta} | Estados alcanzables |S|={stats_vi['estados_alcanzables']}")
    print("-" * 72)
    encabezado = f"{'Métrica':<34} | {'DP (Value It.)':<14} | {'DP (Policy It.)':<14} | {'Monte Carlo':<14}"
    print(encabezado)
    print("-" * 72)

    filas = [
        ("Tiempo entrenamiento (s)", f"{stats_vi['tiempo_total_s']:.4f}", f"{stats_pi['tiempo_total_s']:.4f}", f"{stats_mc['tiempo_total_s']:.4f}"),
        ("Iteraciones / Episodios", str(stats_vi["iteraciones"]), str(stats_pi["iteraciones"]), str(stats_mc["episodios"])),
        ("Estados conocidos", str(stats_vi["estados_alcanzables"]), str(stats_pi["estados_alcanzables"]), str(stats_mc["estados_descubiertos"])),
        ("Valor estado inicial V(s0)", f"{stats_vi['valor_estado_inicial']:.4f}", f"{stats_pi['valor_estado_inicial']:.4f}", f"{stats_mc['valor_estado_inicial_estimado']:.4f}"),
        ("Acción óptima inicial", str(stats_vi["accion_optima_inicial"]), str(stats_pi["accion_optima_inicial"]), str(stats_mc["accion_optima_inicial"])),
        ("Retorno medio evaluación", f"{eval_vi['retorno_promedio']:.2f}", f"{eval_pi['retorno_promedio']:.2f}", f"{eval_mc['retorno_promedio']:.2f}"),
        ("Pasos medios por episodio", f"{eval_vi['pasos_promedio']:.2f}", f"{eval_pi['pasos_promedio']:.2f}", f"{eval_mc['pasos_promedio']:.2f}"),
        ("Tasa de victoria total (%)", f"{eval_vi['tasa_victoria_pct']:.1f}%", f"{eval_pi['tasa_victoria_pct']:.1f}%", f"{eval_mc['tasa_victoria_pct']:.1f}%"),
        ("  -> Ruta Escape Cápsula (%)", f"{eval_vi['pct_escape']:.1f}%", f"{eval_pi['pct_escape']:.1f}%", f"{eval_mc['pct_escape']:.1f}%"),
        ("  -> Ruta Matar Alien (%)", f"{eval_vi['pct_matar_alien']:.1f}%", f"{eval_pi['pct_matar_alien']:.1f}%", f"{eval_mc['pct_matar_alien']:.1f}%"),
        ("Tasa de muerte (%)", f"{eval_vi['pct_muerte']:.1f}%", f"{eval_pi['pct_muerte']:.1f}%", f"{eval_mc['pct_muerte']:.1f}%"),
    ]

    for nombre, v1, v2, v3 in filas:
        print(f"{nombre:<34} | {v1:<14} | {v2:<14} | {v3:<14}")
    print("-" * 72)

    generar_graficas(stats_vi, stats_pi, stats_mc, carpeta_graficas)


if __name__ == "__main__":
    ejecutar_experimento()