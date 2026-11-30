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


EPISODIOS_EVAL = 500

# Un color por modelo, reutilizado en los 4 gráficos
COLORES = {
    "DP Value Iteration": "#d62728",
    "DP Policy Iteration": "#e377c2",
    "MC First-Visit (e-decay)": "#1f77b4",
    "MC Every-Visit (e-decay)": "#17becf",
    "MC First-Visit (e-soft)": "#ff7f0e",
    "MC Every-Visit (e-soft)": "#9467bd",
}


def obtener_clase_entorno() -> Type[Any]:
    for _, obj in inspect.getmembers(modulo_entorno, inspect.isclass):
        if obj.__module__ == modulo_entorno.__name__ and hasattr(obj, "get_transitions"):
            return obj
    raise ImportError("No se encontró ninguna clase de entorno válida en entorno/entorno_nave.py")


def evaluar_politica(
    clase_entorno: Type[Any],
    agente: Any,
    episodios_eval: int = EPISODIOS_EVAL,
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

    # Colores consistentes en los 4 gráficos (mismo modelo = mismo color)
    c_vi, c_pi = COLORES["DP Value Iteration"], COLORES["DP Policy Iteration"]
    c_fv_d, c_ev_d = COLORES["MC First-Visit (e-decay)"], COLORES["MC Every-Visit (e-decay)"]
    c_fv_s, c_ev_s = COLORES["MC First-Visit (e-soft)"], COLORES["MC Every-Visit (e-soft)"]

    # --- GRÁFICO 1: Convergencia de DP vs TIEMPO de cómputo ---
    # Métrica común para VI y PI: error respecto al óptimo exacto V*.
    # (Las "iteraciones" no son comparables: una iteración de PI contiene
    # decenas de barridos de evaluación.) Cada punto es un barrido completo.
    theta = getattr(config, "THETA", 1e-6)
    piso_log = 1e-13  # error exacto 0 no se puede dibujar en escala log
    t_vi, e_vi = stats_vi["traza_tiempo"], stats_vi["traza_error"]
    t_pi, e_pi = stats_pi["traza_tiempo"], stats_pi["traza_error"]

    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    ax.plot(t_vi, [max(e, piso_log) for e in e_vi], marker="o", markersize=4,
            linewidth=2, color=c_vi,
            label=f"Value Iteration ({len(t_vi)} barridos, {t_vi[-1]:.1f} s)")
    ax.plot(t_pi, [max(e, piso_log) for e in e_pi], linestyle="--", linewidth=1.8, color=c_pi,
            label=f"Policy Iteration ({stats_pi['iteraciones']} iteraciones, "
                  f"{len(t_pi)} barridos, {t_pi[-1]:.1f} s)")
    for i, tm in enumerate(stats_pi["traza_mejoras"]):
        ax.axvline(tm, color=c_pi, alpha=0.25, linewidth=0.8,
                   label="Mejora de política (PI)" if i == 0 else None)
    ax.axhline(theta, color="gray", linestyle=":", label=f"Umbral θ = {theta:g}")
    ax.set_yscale("log")
    ax.set_xlim(left=0)
    ax.set_title("Convergencia de Programación Dinámica vs. tiempo de cómputo")
    ax.set_xlabel("Tiempo de cómputo acumulado (s)  [excluye construcción del modelo]")
    ax.set_ylabel("Error  max_s |V(s) − V*(s)|  (escala log)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=9, loc="lower left")
    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "1_convergencia_dp.png"), dpi=150)
    plt.close(fig)

    # --- GRÁFICO 2: Comparación First-Visit vs Every-Visit (ε-decay vs ε-soft fija) ---
    q_fv_d = stats_mc_fv_decay["historial_q_inicial"]
    q_ev_d = stats_mc_ev_decay["historial_q_inicial"]
    q_fv_s = stats_mc_fv_soft["historial_q_inicial"]
    q_ev_s = stats_mc_ev_soft["historial_q_inicial"]
    n_ep = len(q_fv_d)

    ventana = max(1, n_ep // 60)

    def media_movil(serie: List[float]) -> List[float]:
        # Suma acumulada: O(n) en vez de O(n * ventana)
        acum = [0.0]
        for x in serie:
            acum.append(acum[-1] + x)
        return [
            (acum[i + 1] - acum[max(0, i - ventana)]) / (i + 1 - max(0, i - ventana))
            for i in range(len(serie))
        ]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8.2), sharex=True)
    episodios = range(1, n_ep + 1)

    ax1.plot(episodios, q_fv_d, color=c_fv_d, label="MC First-Visit (ε-decay)", linewidth=1.6)
    ax1.plot(episodios, q_ev_d, color=c_ev_d, linestyle="--", label="MC Every-Visit (ε-decay)", linewidth=1.6)
    ax1.plot(episodios, q_fv_s, color=c_fv_s, label="MC First-Visit (ε-soft fija, ε=0.1)", linewidth=1.6)
    ax1.plot(episodios, q_ev_s, color=c_ev_s, linestyle=":", label="MC Every-Visit (ε-soft fija, ε=0.1)", linewidth=1.8)
    ax1.axhline(v_optimo, color=c_vi, linestyle="-.", label=f"DP Óptimo Exacto: V*(s0) = {v_optimo:.2f}", linewidth=1.8)

    # Los primeros episodios (Q inicial = 0, aún sin visitas) aplastan el eje Y:
    # se omiten del rango visible para que se aprecie la convergencia real.
    n_skip = max(1, n_ep // 200)
    y_min = min(min(q[n_skip:]) for q in (q_fv_d, q_ev_d, q_fv_s, q_ev_s))
    margen = 0.06 * (v_optimo - y_min)
    ax1.set_ylim(y_min - margen, v_optimo + margen)
    ax1.text(0.99, 0.04, f"Primeros {n_skip} episodios fuera del rango visible",
             transform=ax1.transAxes, ha="right", fontsize=8, color="gray")
    ax1.set_ylabel("Valor Estimado max_a Q(s0, a)")
    ax1.set_title("Estimación de Valor Inicial: MC (First/Every Visit, ε-decay vs ε-soft) vs DP")
    ax1.grid(True, alpha=0.3)
    ax1.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8)

    ax2.plot(episodios, media_movil(stats_mc_fv_decay["historial_retornos"]), color=c_fv_d, label="First-Visit (ε-decay)")
    ax2.plot(episodios, media_movil(stats_mc_ev_decay["historial_retornos"]), color=c_ev_d, linestyle="--", label="Every-Visit (ε-decay)")
    ax2.plot(episodios, media_movil(stats_mc_fv_soft["historial_retornos"]), color=c_fv_s, label="First-Visit (ε-soft ε=0.1)")
    ax2.plot(episodios, media_movil(stats_mc_ev_soft["historial_retornos"]), color=c_ev_s, linestyle=":", label="Every-Visit (ε-soft ε=0.1)")
    ax2.set_xlim(1, n_ep)
    ax2.set_xlabel("Episodios de Entrenamiento")
    ax2.set_ylabel(f"Retorno medio móvil (ventana={ventana})")
    ax2.set_title("Retorno por episodio durante el entrenamiento (con exploración)")
    ax2.grid(True, alpha=0.3)
    ax2.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8)

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "2_convergencia_mc_vs_dp.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)

    # --- GRÁFICO 3: Tiempo de Cómputo (desglosado) y Cobertura del Espacio de Estados ---
    nombres = [r["Algoritmo"] for r in resultados_modelos]
    etiquetas = [n.replace(" (", "\n(") for n in nombres]
    colores = [COLORES[n] for n in nombres]
    todas_stats = [stats_vi, stats_pi, stats_mc_fv_decay, stats_mc_ev_decay,
                   stats_mc_fv_soft, stats_mc_ev_soft]
    # DP: construcción del modelo + convergencia; MC: solo entrenamiento
    t_modelo = [st.get("tiempo_construccion_modelo_s", 0.0) for st in todas_stats]
    t_resto = [st["tiempo_total_s"] - tm for st, tm in zip(todas_stats, t_modelo)]
    coberturas = [r["Cobertura_Estados_Pct"] for r in resultados_modelos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.4))
    pos = range(len(nombres))

    ax1.bar(pos, t_modelo, color="#bbbbbb", hatch="//", edgecolor="white")
    ax1.bar(pos, t_resto, bottom=t_modelo, color=colores)
    for i, (tm, tr) in enumerate(zip(t_modelo, t_resto)):
        ax1.text(i, tm + tr, f"{tm + tr:.1f} s", ha="center", va="bottom", fontsize=8)
    ax1.set_xticks(list(pos))
    ax1.set_xticklabels(etiquetas, rotation=28, ha="right", fontsize=8)
    ax1.set_ylim(0, max(tm + tr for tm, tr in zip(t_modelo, t_resto)) * 1.25)
    ax1.set_title("Tiempo de Ejecución (s)")
    ax1.set_ylabel("Segundos")
    ax1.grid(axis="y", alpha=0.3)
    from matplotlib.patches import Patch
    ax1.legend(
        handles=[
            Patch(facecolor="#bbbbbb", hatch="//", edgecolor="white",
                  label="Construcción del modelo (BFS, solo DP)"),
            Patch(facecolor="#555555", label="Convergencia (DP) / entrenamiento (MC)"),
        ],
        fontsize=8, loc="upper left",
    )

    ax2.bar(pos, coberturas, color=colores)
    for i, c in enumerate(coberturas):
        ax2.text(i, c + 1.5, f"{c:.1f}%", ha="center", va="bottom", fontsize=8)
    ax2.set_xticks(list(pos))
    ax2.set_xticklabels(etiquetas, rotation=28, ha="right", fontsize=8)
    ax2.set_title("Cobertura del Espacio de Estados |S| (%)")
    ax2.set_ylabel("Estados descubiertos (%)")
    ax2.set_ylim(0, 115)
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "3_eficiencia_tiempo_cobertura.png"), dpi=150)
    plt.close(fig)

    # --- GRÁFICO 4: Desenlaces y retorno en Evaluación Greedy ---
    escape = [r["Ruta_Escape_Pct"] for r in resultados_modelos]
    alien = [r["Ruta_Matar_Alien_Pct"] for r in resultados_modelos]
    muerte = [r["Tasa_Muerte_Pct"] for r in resultados_modelos]
    otro = [max(0.0, round(100.0 - e - a - m, 2)) for e, a, m in zip(escape, alien, muerte)]
    retornos = [r["Retorno_Medio_Evaluacion"] for r in resultados_modelos]
    pasos = [r["Pasos_Medios_Episodio"] for r in resultados_modelos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.6),
                                   gridspec_kw={"width_ratios": [1.2, 1]})
    b1 = [0.0] * len(nombres)
    capas = [
        (escape, "Victoria: Escape en Cápsula", "#2ecc71"),
        (alien, "Victoria: Matar al Alien", "#3498db"),
        (muerte, "Muerte / Derrota", "#e74c3c"),
        (otro, "Truncado / otro", "#95a5a6"),
    ]
    for valores, etiqueta, color in capas:
        if not any(v > 0 for v in valores) and etiqueta != "Victoria: Matar al Alien":
            continue
        ax1.bar(pos, valores, bottom=b1, label=etiqueta, color=color)
        b1 = [b + v for b, v in zip(b1, valores)]
    ax1.set_title(f"Desenlaces en Evaluación Greedy ({EPISODIOS_EVAL} episodios por modelo)")
    ax1.set_ylabel("Porcentaje de episodios (%)")
    ax1.set_xticks(list(pos))
    ax1.set_xticklabels(etiquetas, rotation=28, ha="right", fontsize=8)
    ax1.set_ylim(0, 100)
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, fontsize=8)

    ax2.bar(pos, retornos, color=colores)
    rango = (max(retornos) - min(min(retornos), 0.0)) or 1.0
    for i, (r, p_) in enumerate(zip(retornos, pasos)):
        ax2.text(i, r + (0.02 * rango if r >= 0 else -0.02 * rango),
                 f"{r:.1f}\n({p_:.0f} pasos)", ha="center",
                 va="bottom" if r >= 0 else "top", fontsize=8)
    ax2.axhline(0, color="black", linewidth=0.8)
    ax2.set_ylim(min(retornos) - 0.18 * rango if min(retornos) < 0 else 0,
                 max(retornos) + 0.18 * rango)
    ax2.set_xticks(list(pos))
    ax2.set_xticklabels(etiquetas, rotation=28, ha="right", fontsize=8)
    ax2.set_title("Retorno medio en evaluación (política greedy)")
    ax2.set_ylabel("Retorno (sin descuento)")
    ax2.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(os.path.join(carpeta_salida, "4_distribucion_desenlaces.png"), dpi=150, bbox_inches="tight")
    plt.close(fig)


def ejecutar_experimento(num_episodios_mc: int = 60000, seed: int = 42) -> None:
    ClaseEntorno = obtener_clase_entorno()
    gamma = getattr(config, "GAMMA", 0.95)
    theta = getattr(config, "THETA", 1e-6)

    carpeta_resultados = os.path.join(RAIZ_PROYECTO, "resultados")
    ruta_csv = os.path.join(carpeta_resultados, "tabla_comparativa.csv")
    carpeta_graficas = os.path.join(carpeta_resultados, "graficas")

    # 0. V* exacto de referencia (θ muy estricto): solo sirve para graficar el
    #    error vs tiempo de VI y PI; su tiempo no entra en la tabla comparativa.
    agente_ref = AgenteProgramacionDinamica(
        ClaseEntorno(seed=seed), gamma=gamma, theta=1e-12, metodo="value_iteration", seed=seed
    )
    agente_ref.entrenar()
    v_star = dict(agente_ref.V)

    # 1. Programación Dinámica
    agente_vi = AgenteProgramacionDinamica(
        ClaseEntorno(seed=seed), gamma=gamma, theta=theta, metodo="value_iteration",
        seed=seed, v_referencia=v_star,
    )
    stats_vi = agente_vi.entrenar()
    total_estados = stats_vi["estados_alcanzables"]

    agente_pi = AgenteProgramacionDinamica(
        ClaseEntorno(seed=seed), gamma=gamma, theta=theta, metodo="policy_iteration",
        seed=seed, v_referencia=v_star,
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