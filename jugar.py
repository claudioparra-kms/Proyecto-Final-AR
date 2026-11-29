import config
from entorno import SpaceshipEnv, GRAMATICA_ACCIONES


def mostrar_ayuda() -> None:
    print("\n--- COMANDOS DISPONIBLES ---")
    for verbo, (args, _) in GRAMATICA_ACCIONES.items():
        if args:
            print(f"  * {verbo} <{' | '.join(args)}>")
        else:
            print(f"  * {verbo}")
    print("  * ayuda  (muestra esta lista sin gastar turno)")
    print("  * salir  (termina la partida)\n")


def jugar_manual() -> None:
    env = SpaceshipEnv()
    state = env.reset()

    print("=" * 65)
    print("        ESCAPE DE LA NAVE AVERIADA (MODO INTERACTIVO)")
    print("=" * 65)
    print(env.last_message)
    print("Escribe 'ayuda' para ver los comandos o 'observar' para inspeccionar.\n")

    while not state.terminal:
        print(
            f"[Sala: {state.sala.upper()} | "
            f"Turnos en sala: {state.turnos_sala}/{config.MAX_TURNOS_SALA} | "
            f"Turnos totales: {state.turnos_globales}/{config.MAX_TURNOS_GLOBAL}]"
        )
        comando = input("> ").strip()

        if comando.lower() == "salir":
            print("Partida abortada.")
            break
        if comando.lower() == "ayuda":
            mostrar_ayuda()
            continue

        state, reward, done, msg = env.step(comando)
        print(f"\n{msg} (Recompensa: {reward:+.1f})\n")

    if state.terminal:
        print("=" * 65)
        print(f"FIN DE LA PARTIDA — RESULTADO: {state.resultado}")
        print("=" * 65)


if __name__ == "__main__":
    jugar_manual()