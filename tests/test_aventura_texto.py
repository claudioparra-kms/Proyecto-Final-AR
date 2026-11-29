import unittest

from entorno import GRAMATICA_ACCIONES, SALAS, SpaceshipEnv, generar_espacio_acciones
from entorno.eventos import (
    DESCRIPCIONES_ENTRADA,
    DESCRIPCIONES_OBSERVACION,
    generar_texto_observacion,
)
from entorno.estructura_nave import CONEXIONES


class AventuraTextoTests(unittest.TestCase):
    def test_todas_las_salas_tienen_descripcion_breve_y_detallada(self):
        self.assertEqual(set(SALAS), set(DESCRIPCIONES_ENTRADA))
        self.assertEqual(set(SALAS), set(DESCRIPCIONES_OBSERVACION))

        env = SpaceshipEnv(seed=1)
        for sala in SALAS:
            with self.subTest(sala=sala):
                state = env.initial_state()._replace(sala=sala)
                observation = generar_texto_observacion(state)
                self.assertTrue(observation.startswith(DESCRIPCIONES_OBSERVACION[sala]))

    def test_al_entrar_a_cualquier_sala_conectada_se_muestra_su_descripcion(self):
        env = SpaceshipEnv(seed=1)

        for sala, salidas in CONEXIONES.items():
            for direccion, (destino, _) in salidas.items():
                with self.subTest(origen=sala, destino=destino, direccion=direccion):
                    state = env.initial_state()._replace(
                        sala=sala,
                        puerta_nav_forzada=True,
                        puerta_desbloqueada=destino,
                    )
                    transitions = env.get_transitions(state, f"ir {direccion}")
                    next_state = transitions[0][1]
                    message = transitions[0][4]

                    self.assertEqual(destino, next_state.sala)
                    self.assertIn(DESCRIPCIONES_ENTRADA[destino], message)

    def test_todas_las_acciones_generadas_son_validas_en_la_gramatica(self):
        env = SpaceshipEnv(seed=1)

        for action in generar_espacio_acciones():
            with self.subTest(action=action):
                self.assertIn(action, env.actions)
                _, _, error = env.parse_action(action)
                self.assertIsNone(error)

        self.assertIn("acostarse", GRAMATICA_ACCIONES)

    def test_tomar_cuchillo(self):
        env = SpaceshipEnv(seed=1)
        env.reset()
        env.step("ir oeste")

        state, _, _, message = env.step("tomar cuchillo")
        self.assertTrue(state.tiene_cuchillo)
        self.assertIn("Recoges", message)

        _, _, _, observation = env.step("observar")
        self.assertIn("Cuchillo de cocina", observation)

    def test_comandos_de_puerta_son_especificos(self):
        env = SpaceshipEnv(seed=1)

        for action in (
            "forzar puerta navegacion",
            "reparar puerta emergencia",
            "desbloquear puerta armeria",
        ):
            with self.subTest(action=action):
                verbo, _, error = env.parse_action(action)
                self.assertIsNotNone(verbo)
                self.assertIsNone(error)

    def test_tomar_objeto_especifico(self):
        env = SpaceshipEnv(seed=1)
        env.reset()
        env.step("ir oeste")

        _, _, _, message = env.step("tomar cuchillo")
        self.assertIn("cuchillo", message.lower())

    def test_usar_pantalla_en_entretencion(self):
        env = SpaceshipEnv(seed=1)
        env.state = env.initial_state()._replace(sala="entretencion")

        state, _, _, message = env.step("usar pantalla")
        self.assertEqual(state.sala, "entretencion")
        self.assertTrue(state.viendo_pelicula)
        self.assertTrue(state.alien_presente)
        self.assertIn("pantalla", message.lower())

    def test_usar_cuchillo_con_alien(self):
        env = SpaceshipEnv(seed=1)
        state = env.initial_state()._replace(
            tiene_cuchillo=True,
            alien_presente=True,
        )
        env.state = state

        state, _, done, message = env.step("usar cuchillo")
        self.assertTrue(done)
        self.assertEqual(state.resultado, "MUERTE")
        self.assertFalse(state.tiene_cuchillo)
        self.assertIn("se rompe", message.lower())

    def test_acostarse_en_cama(self):
        env = SpaceshipEnv(seed=1)
        env.reset()
        env.step("ir este")

        _, _, _, message = env.step("acostarse en cama")
        self.assertIn("Te acuestas en una cama", message)


if __name__ == "__main__":
    unittest.main()
