import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from langchain_core.messages import HumanMessage, AIMessage


class TestOrquestadorPlanAndExecute(unittest.TestCase):
    def test_deprecated_models_filtered(self):
        from plugins.asistente.backend.agents.base import DEPRECATED_MODELS
        self.assertIn("llama-3.3-70b-versatile", DEPRECATED_MODELS)
        self.assertIn("gemini-1.5-flash", DEPRECATED_MODELS)
        self.assertIn("gemini-2.5-flash", DEPRECATED_MODELS)
        self.assertNotIn("gemini-3.5-flash-lite", DEPRECATED_MODELS)
        self.assertNotIn("gemini-3.8-flash", DEPRECATED_MODELS)

    def test_fast_path_saludo_y_cancelacion(self):
        from plugins.asistente.backend.agents.planner import _fast_path_plan

        res_hola = _fast_path_plan("Hola!", "ALUMNA", hay_historial=False)
        self.assertIsNotNone(res_hola)
        self.assertEqual(res_hola["target_agent"], "agente_recepcionista")
        self.assertTrue(res_hola["es_consulta_simple"])

        res_humano = _fast_path_plan("Quiero hablar con una persona real por favor", "ALUMNA", hay_historial=True)
        self.assertIsNotNone(res_humano)
        self.assertEqual(res_humano["tools_planificadas"], ["derivar_a_atencion_humana"])

        msg_prop = '[En respuesta a tu aviso anterior: "¡Hola Deby! ✦ Consulta de Agenda: El turno del Viernes 27/11..."]\nCANCELAR'
        res_canc = _fast_path_plan(msg_prop, "DUENA", hay_historial=True)
        self.assertIsNotNone(res_canc)
        self.assertEqual(res_canc["target_agent"], "agente_direccion")
        self.assertEqual(res_canc["tools_planificadas"], ["responder_propuesta_cancelacion_duena"])

        # Una orden compuesta de DUENA jamás debe caer en Fast-Path
        res_comp = _fast_path_plan(
            "Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol",
            "DUENA",
            hay_historial=True,
        )
        self.assertIsNone(res_comp)

    def test_zero_trust_allowlist_alumna(self):
        from plugins.asistente.backend.agents.planner import _expandir_y_validar_tools
        from plugins.asistente.backend.agents.direccion_agent import DIRECCION_TOOLS

        valid_duena = {t.name for t in DIRECCION_TOOLS}
        # Aunque un prompt injection pida herramientas de dirección como ALUMNA, se bloquean
        filtradas = _expandir_y_validar_tools(
            ["obtener_reporte_facturacion", "renovar_o_asignar_plan_alumna", "consultar_turnos_disponibles"],
            rol="ALUMNA",
            valid_duena_names=valid_duena,
        )
        self.assertEqual(filtradas, ["consultar_turnos_disponibles"])

    def test_planner_descompone_pedido_compuesto_duena(self):
        from plugins.asistente.backend.agents.planner import (
            PlanOrquestacion,
            TareaPlan,
            planificar_orquestacion,
            formatear_plan_para_ejecutor,
        )
        from plugins.asistente.backend.agents.direccion_agent import DIRECCION_TOOLS

        plan_simulado = PlanOrquestacion(
            agente="agente_direccion",
            resumen_objetivo="Activar plan de 12 clases y agendar hoy 08:00 a Nelda Nelda y Sol",
            tareas=[
                TareaPlan(paso=1, tool="renovar_o_asignar_plan_alumna", descripcion="Activar plan 12 clases a Nelda Nelda", alumna="Nelda Nelda"),
                TareaPlan(paso=2, tool="renovar_o_asignar_plan_alumna", descripcion="Activar plan 12 clases a Sol", alumna="Sol"),
                TareaPlan(paso=3, tool="agendar_alumna_en_turno_duena", descripcion="Agendar a Nelda Nelda hoy 08:00", alumna="Nelda Nelda", fecha="hoy", hora="08:00"),
                TareaPlan(paso=4, tool="agendar_alumna_en_turno_duena", descripcion="Agendar a Sol hoy 08:00", alumna="Sol", fecha="hoy", hora="08:00"),
            ],
            tools_necesarias=["renovar_o_asignar_plan_alumna", "agendar_alumna_en_turno_duena"],
            es_consulta_simple=False,
        )

        mock_structured = MagicMock()
        mock_structured.invoke.return_value = plan_simulado
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value = mock_structured

        valid_duena = {t.name for t in DIRECCION_TOOLS}
        with patch("plugins.asistente.backend.agents.planner.get_llm_fast", return_value=mock_llm):
            res = planificar_orquestacion(
                last_user_msg="Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol",
                rol="DUENA",
                messages=[HumanMessage(content="Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol")],
                valid_duena_names=valid_duena,
            )

        self.assertEqual(res["target_agent"], "agente_direccion")
        self.assertEqual(len(res["plan_tareas"]), 4)
        self.assertIn("renovar_o_asignar_plan_alumna", res["tools_planificadas"])
        self.assertIn("agendar_alumna_en_turno_duena", res["tools_planificadas"])
        self.assertLessEqual(len(res["tools_planificadas"]), 8)
        self.assertFalse(res["es_consulta_simple"])

        checklist = formatear_plan_para_ejecutor(res["plan_resumen"], res["plan_tareas"])
        self.assertIn("Nelda Nelda", checklist)
        self.assertIn("Sol", checklist)
        self.assertIn("08:00", checklist)

    def test_planner_consulta_mixta_alumna(self):
        from plugins.asistente.backend.agents.planner import PlanOrquestacion, TareaPlan, planificar_orquestacion

        plan_mixto = PlanOrquestacion(
            agente="agente_finanzas",
            resumen_objetivo="Informar precios de planes y turnos disponibles mañana",
            tareas=[
                TareaPlan(paso=1, tool="obtener_planes_y_precios", descripcion="Consultar precios de planes"),
                TareaPlan(paso=2, tool="consultar_turnos_disponibles", descripcion="Ver horarios libres mañana", fecha="mañana"),
            ],
            tools_necesarias=["obtener_planes_y_precios", "consultar_turnos_disponibles"],
            es_consulta_simple=True,
        )
        mock_structured = MagicMock()
        mock_structured.invoke.return_value = plan_mixto
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value = mock_structured

        with patch("plugins.asistente.backend.agents.planner.get_llm_fast", return_value=mock_llm):
            res = planificar_orquestacion(
                last_user_msg="Hola! Cuanto sale el plan de 8 clases y que horarios tienen mañana?",
                rol="PROSPECTO",
                messages=[HumanMessage(content="Hola! Cuanto sale el plan de 8 clases y que horarios tienen mañana?")],
            )

        # Al ser mixta (turnos + finanzas), debe ir a agente_turnos (que tiene ambas) y no activar return-direct
        self.assertEqual(res["target_agent"], "agente_turnos")
        self.assertFalse(res["es_consulta_simple"])
        self.assertEqual(set(res["tools_planificadas"]), {"obtener_planes_y_precios", "consultar_turnos_disponibles"})

    def test_hitl_plan_pendiente_conserva_todas_las_tareas(self):
        from plugins.asistente.backend.graph.runner import _resolver_plan_pendiente_hitl

        conv = SimpleNamespace(
            rol_detectado="DUENA",
            metadata={
                "plan_pendiente": {
                    "mensaje_original": "Quiero activarle el plan de 12 clases a partir de hoy 8am a nelda nelda y sol",
                    "resumen_objetivo": "Activar plan 12 clases y agendar hoy 08:00 a Nelda Nelda y Sol",
                    "tareas": [
                        {"paso": 1, "tool": "renovar_o_asignar_plan_alumna", "descripcion": "Activar plan 12 clases a Nelda Nelda"},
                        {"paso": 2, "tool": "renovar_o_asignar_plan_alumna", "descripcion": "Activar plan 12 clases a Sol"},
                        {"paso": 3, "tool": "agendar_alumna_en_turno_duena", "descripcion": "Agendar Nelda hoy 08:00"},
                        {"paso": 4, "tool": "agendar_alumna_en_turno_duena", "descripcion": "Agendar Sol hoy 08:00"},
                    ],
                    "candidatos": [
                        {"id": "1", "nombre": "Nelda Nelda", "telefono": "116290"},
                        {"id": "2", "nombre": "Sol Schenone", "telefono": "110411"},
                    ],
                }
            },
            save=MagicMock(),
        )

        resp_inmediata, msg_enriquecido = _resolver_plan_pendiente_hitl(conv, "Sol schenone")
        self.assertIsNone(resp_inmediata)
        self.assertIsNotNone(msg_enriquecido)
        self.assertIn("Sol Schenone", msg_enriquecido)
        self.assertIn("plan de 12 clases", msg_enriquecido)
        self.assertNotIn("plan_pendiente", conv.metadata)

    def test_silenciador_auto_notificaciones_duena(self):
        from plugins.comunicaciones.backend.whatsapp_service import (
            set_silenciar_notificacion_telefono,
            _es_telefono_silenciado,
        )

        set_silenciar_notificacion_telefono("5491157691786")
        try:
            self.assertTrue(_es_telefono_silenciado("5491157691786"))
            self.assertTrue(_es_telefono_silenciado("+54 9 11 5769-1786"))
            self.assertFalse(_es_telefono_silenciado("5491199998888"))
        finally:
            set_silenciar_notificacion_telefono(None)
        self.assertFalse(_es_telefono_silenciado("5491157691786"))

    def test_historial_excluye_alertas_proactivas(self):
        from plugins.asistente.backend.graph.runner import AGENTES_EXCLUIDOS_HISTORIAL

        for agente in [
            "alerta_clase_una_alumna",
            "resumen_nocturno_duena",
            "consulta_cancelacion_duena",
            "notificacion_duena",
            "asistente_espera_activa",
            "fallback_error",
        ]:
            self.assertIn(agente, AGENTES_EXCLUIDOS_HISTORIAL)

    def test_build_graph_compila_limpio(self):
        from plugins.asistente.backend.graph.builder import build_asistente_graph
        graph = build_asistente_graph()
        self.assertIsNotNone(graph)
