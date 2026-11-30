import csv
import os
import sys
import inspect
from typing import Any, Dict, List, Type

RAIZ_PROYECTO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ_PROYECTO not in sys.path:
    sys.path.insert(0, RAIZ_PROYECTO)

import config
import entorno.entorno_nave as modulo_entorno
from agentes import AgenteProgramacionDinamica, AgenteMonteCarlo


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
    """Evalúa la política determinista extraída (argmax_a Q(s, a)) desde el inicio."""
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
    }


def exportar_resultados_csv(
    ruta_csv: str,
    resultados_modelos: List[Dict[str, Any]],
) -> None:
    os.makedirs(os.path.dirname(ruta_csv), exist_ok=True)
    columnas = [
        "Algoritmo",
        "Tipo_Politica",
        "Tiempo_Entrenamiento_s",
        "Iteraciones_o_Episodios",
        "Estados_Conocidos",
        "Cobertura_Estados_Pct",
        "Valor_Inicial_V_s0",
        "Accion_Optima_Inicial",
        "Retorno_Medio_Evaluacion",
        "Pasos_Medios_Episodio",
        "Tasa_Victoria_Pct",
        "Ruta_Escape_Pct",
        "Ruta_Matar_Alien_Pct",
        "Tasa_Muerte_Pct",
    ]

    with open(ruta_csv, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columnas)
        writer.writeheader()
        for fila in resultados_modelos:
            writer.writerow(fila)


def generar_graficas(
    stats_vi: Dict[str, Any],
    stats_pi: Dict[str, Any],
    stats_mc_fv_decay: Dict[str, Any],
    stats_mc_ev_decay: Dict[str, Any],
    stats_mc_fv_soft: Dict[str, Any],
    stats_mc_ev_soft: Dict[str, Any],
    resultados_modelos: List[Dict[str, Any]],
    carpeta_salida: str,
) -> None:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("[Aviso] matplotlib no está instalado. No se generaron imágenes.")
        return

    os.makedirs(carpeta_salida, exist_ok=True)
    v_optimo = stats_vi["valor_estado_inicial"]

    # --- GRÁFICO 1: Convergencia de Programación Dinámica ---
    theta = getattr(config, "THETA", 1e-6)
    piso_log = theta * 0.1  # Representa convergencia exacta (Delta = 0) justo bajo theta
    deltas_vi = [max(d, piso_log) for d in stats_vi["historial_delta"]]
    deltas_pi = [max(d, piso_log) for d in stats_pi["historial_delta"]]

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    ax.plot(range(1, len(deltas_vi) + 1), deltas_vi, marker="o", markersize=4, label="Value Iteration", linewidth=2)
    ax.plot(range(1, len(deltas_pi) + 1), deltas_pi, marker="s", markersize=4, linestyle="--", label="Policy Iteration (barridos de evaluación)", linewidth=2)
    ax.axhline(theta, color="gray", linestyle=":", label=f"Umbral θ = {theta}")
    ax.set_yscale("log")
    ax.set_ylim(min(theta * 0.05, min(deltas_vi + deltas_pi) * 0.5), max(500, max(deltas_vi + deltas_pi) * 1.1))
    ax.set_title("Convergencia de Programación Dinámica (Cambio máximo Δ)")
    ax.set_xlabel("Iteración / Barrido")
    ax.set_ylabel("Δ (escala logarítmica)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "1_convergencia_dp.png"), dpi=150)
    plt.close(fig)

    # --- GRÁFICO 2: Comparación First-Visit vs Every-Visit (ε-decay vs ε-soft fija) ---
    q_fv_d = stats_mc_fv_decay["historial_q_inicial"]
    q_ev_d = stats_mc_ev_decay["historial_q_inicial"]
    q_fv_s = stats_mc_fv_soft["historial_q_inicial"]
    q_ev_s = stats_mc_ev_soft["historial_q_inicial"]

    ventana = max(1, len(q_fv_d) // 60)

    def media_movil(serie: List[float]) -> List[float]:
        return [
            sum(serie[max(0, i - ventana): i + 1]) / len(serie[max(0, i - ventana): i + 1])
            for i in range(len(serie))
        ]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.5, 8.2), sharex=True)
    episodios = range(1, len(q_fv_d) + 1)

    ax1.plot(episodios, q_fv_d, color="#1f77b4", label="MC First-Visit (ε-decay)", linewidth=1.6)
    ax1.plot(episodios, q_ev_d, color="#17becf", linestyle="--", label="MC Every-Visit (ε-decay)", linewidth=1.6)
    ax1.plot(episodios, q_fv_s, color="#ff7f0e", label="MC First-Visit (ε-soft fija, ε=0.1)", linewidth=1.6)
    ax1.plot(episodios, q_ev_s, color="#9467bd", linestyle=":", label="MC Every-Visit (ε-soft fija, ε=0.1)", linewidth=1.8)
    ax1.axhline(v_optimo, color="#d62728", linestyle="-.", label=f"DP Óptimo Exacto: V*(s0) = {v_optimo:.2f}", linewidth=1.8)
    ax1.set_ylabel("Valor Estimado max_a Q(s0, a)")
    ax1.set_title("Estimación de Valor Inicial: MC (First/Every Visit, ε-decay vs ε-soft) vs DP")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="lower right", ncol=2)

    ax2.plot(episodios, media_movil(stats_mc_fv_decay["historial_retornos"]), color="#1f77b4", label="Retorno medio First-Visit (ε-decay)")
    ax2.plot(episodios, media_movil(stats_mc_ev_decay["historial_retornos"]), color="#17becf", linestyle="--", label="Retorno medio Every-Visit (ε-decay)")
    ax2.plot(episodios, media_movil(stats_mc_fv_soft["historial_retornos"]), color="#ff7f0e", label="Retorno medio First-Visit (ε-soft ε=0.1)")
    ax2.plot(episodios, media_movil(stats_mc_ev_soft["historial_retornos"]), color="#9467bd", linestyle=":", label="Retorno medio Every-Visit (ε-soft ε=0.1)")
    ax2.set_xlabel("Episodios de Entrenamiento")
    ax2.set_ylabel(f"Retorno Medio Móvil (v={ventana})")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="lower right", ncol=2)

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "2_convergencia_mc_vs_dp.png"), dpi=150)
    plt.close(fig)

    # --- GRÁFICO 3: Tiempo de Cómputo y Cobertura del Espacio de Estados ---
    nombres = [r["Algoritmo"] for r in resultados_modelos]
    tiempos = [r["Tiempo_Entrenamiento_s"] for r in resultados_modelos]
    coberturas = [r["Cobertura_Estados_Pct"] for r in resultados_modelos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    colores = ["#2b5c8f", "#4a89dc", "#1f77b4", "#17becf", "#ff7f0e", "#9467bd"]

    ax1.bar(nombres, tiempos, color=colores)
    ax1.set_title("Tiempo de Ejecución (s)")
    ax1.set_ylabel("Segundos")
    ax1.tick_params(axis="x", rotation=28)
    ax1.grid(axis="y", alpha=0.3)

    ax2.bar(nombres, coberturas, color=colores)
    ax2.set_title("Cobertura del Espacio de Estados |S| (%)")
    ax2.set_ylabel("Estados descubiertos (%)")
    ax2.set_ylim(0, 110)
    ax2.tick_params(axis="x", rotation=28)
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "3_eficiencia_tiempo_cobertura.png"), dpi=150)
    plt.close(fig)

    # --- GRÁFICO 4: Distribución de Desenlaces en Evaluación Greedy ---
    escape = [r["Ruta_Escape_Pct"] for r in resultados_modelos]
    alien = [r["Ruta_Matar_Alien_Pct"] for r in resultados_modelos]
    muerte = [r["Tasa_Muerte_Pct"] for r in resultados_modelos]

    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    ax.bar(nombres, escape, label="Victoria: Escape en Cápsula (%)", color="#2ecc71")
    ax.bar(nombres, alien, bottom=escape, label="Victoria: Matar al Alien (%)", color="#3498db")
    bottom_muerte = [e + a for e, a in zip(escape, alien)]
    ax.bar(nombres, muerte, bottom=bottom_muerte, label="Muerte / Derrota (%)", color="#e74c3c")

    ax.set_title("Desempeño en Evaluación Greedy (500 Episodios por Modelo)")
    ax.set_ylabel("Porcentaje de Episodios (%)")
    ax.set_ylim(0, 105)
    ax.tick_params(axis="x", rotation=25)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper right")

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "4_distribucion_desenlaces.png"), dpi=150)
    plt.close(fig)


def ejecutar_experimento(num_episodios_mc: int = 60000, seed: int = 42) -> None:
    ClaseEntorno = obtener_clase_entorno()
    gamma = getattr(config, "GAMMA", 0.95)
    theta = getattr(config, "THETA", 1e-6)

    carpeta_resultados = os.path.join(RAIZ_PROYECTO, "resultados")
    ruta_csv = os.path.join(carpeta_resultados, "tabla_comparativa.csv")
    carpeta_graficas = os.path.join(carpeta_resultados, "graficas")

    # 1. Programación Dinámica
    agente_vi = AgenteProgramacionDinamica(
        ClaseEntorno(seed=seed), gamma=gamma, theta=theta, metodo="value_iteration", seed=seed
    )
    stats_vi = agente_vi.entrenar()
    total_estados = stats_vi["estados_alcanzables"]

    agente_pi = AgenteProgramacionDinamica(
        ClaseEntorno(seed=seed), gamma=gamma, theta=theta, metodo="policy_iteration", seed=seed
    )
    stats_pi = agente_pi.entrenar()

    # 2. Monte Carlo estándar con decaimiento de epsilon (First-Visit y Every-Visit)
    agente_mc_fv_decay = AgenteMonteCarlo(
        ClaseEntorno(seed=seed + 10),
        gamma=gamma,
        metodo="first_visit",
        politica_suave_fija=False,
        epsilon_inicial=1.0,
        epsilon_min=0.05,
        epsilon_decay=0.99993,
        seed=seed + 10,
    )
    stats_mc_fv_decay = agente_mc_fv_decay.entrenar(num_episodios=num_episodios_mc)

    agente_mc_ev_decay = AgenteMonteCarlo(
        ClaseEntorno(seed=seed + 20),
        gamma=gamma,
        metodo="every_visit",
        politica_suave_fija=False,
        epsilon_inicial=1.0,
        epsilon_min=0.05,
        epsilon_decay=0.99993,
        seed=seed + 20,
    )
    stats_mc_ev_decay = agente_mc_ev_decay.entrenar(num_episodios=num_episodios_mc)

    # 3. Monte Carlo On-Policy con política epsilon-soft fija (epsilon = 0.1)
    agente_mc_fv_soft = AgenteMonteCarlo(
        ClaseEntorno(seed=seed + 30),
        gamma=gamma,
        metodo="first_visit",
        politica_suave_fija=True,
        epsilon=0.1,
        seed=seed + 30,
    )
    stats_mc_fv_soft = agente_mc_fv_soft.entrenar(num_episodios=num_episodios_mc)

    agente_mc_ev_soft = AgenteMonteCarlo(
        ClaseEntorno(seed=seed + 40),
        gamma=gamma,
        metodo="every_visit",
        politica_suave_fija=True,
        epsilon=0.1,
        seed=seed + 40,
    )
    stats_mc_ev_soft = agente_mc_ev_soft.entrenar(num_episodios=num_episodios_mc)

    # 4. Evaluación Greedy de los 6 modelos
    modelos = [
        ("DP Value Iteration", "Model-Based Exacto", stats_vi, evaluar_politica(ClaseEntorno, agente_vi)),
        ("DP Policy Iteration", "Model-Based Exacto", stats_pi, evaluar_politica(ClaseEntorno, agente_pi)),
        ("MC First-Visit (e-decay)", "Politica e-decay", stats_mc_fv_decay, evaluar_politica(ClaseEntorno, agente_mc_fv_decay)),
        ("MC Every-Visit (e-decay)", "Politica e-decay", stats_mc_ev_decay, evaluar_politica(ClaseEntorno, agente_mc_ev_decay)),
        ("MC First-Visit (e-soft)", "Politica e-soft (0.1)", stats_mc_fv_soft, evaluar_politica(ClaseEntorno, agente_mc_fv_soft)),
        ("MC Every-Visit (e-soft)", "Politica e-soft (0.1)", stats_mc_ev_soft, evaluar_politica(ClaseEntorno, agente_mc_ev_soft)),
    ]

    filas_csv: List[Dict[str, Any]] = []
    for nombre, tipo_pol, st, ev in modelos:
        estados_con = st.get("estados_alcanzables", st.get("estados_descubiertos", 0))
        v_s0 = st.get("valor_estado_inicial", st.get("valor_estado_inicial_estimado", 0.0))
        iter_ep = st.get("iteraciones", st.get("episodios", 0))

        filas_csv.append({
            "Algoritmo": nombre,
            "Tipo_Politica": tipo_pol,
            "Tiempo_Entrenamiento_s": st["tiempo_total_s"],
            "Iteraciones_o_Episodios": iter_ep,
            "Estados_Conocidos": estados_con,
            "Cobertura_Estados_Pct": round((estados_con / total_estados) * 100.0, 2),
            "Valor_Inicial_V_s0": v_s0,
            "Accion_Optima_Inicial": st["accion_optima_inicial"],
            "Retorno_Medio_Evaluacion": ev["retorno_promedio"],
            "Pasos_Medios_Episodio": ev["pasos_promedio"],
            "Tasa_Victoria_Pct": ev["tasa_victoria_pct"],
            "Ruta_Escape_Pct": ev["pct_escape"],
            "Ruta_Matar_Alien_Pct": ev["pct_matar_alien"],
            "Tasa_Muerte_Pct": ev["pct_muerte"],
        })

    exportar_resultados_csv(ruta_csv, filas_csv)
    generar_graficas(
        stats_vi,
        stats_pi,
        stats_mc_fv_decay,
        stats_mc_ev_decay,
        stats_mc_fv_soft,
        stats_mc_ev_soft,
        filas_csv,
        carpeta_graficas,
    )
    print(f"Tabla comparativa exportada en: {ruta_csv}")
    print(f"Gráficas guardadas en: {carpeta_graficas}")


if __name__ == "__main__":
    ejecutar_experimento()