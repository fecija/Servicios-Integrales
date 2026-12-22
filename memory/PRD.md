# PRD – Gestión de Servicios Integrales

## Original problem statement
Especificación funcional completa (ver primer mensaje del usuario): app de gestión para empresa de servicios integrales (reformas, instalaciones, mantenimiento, conserjería, jardinería, limpieza). Clientes, lugares de trabajo, catálogo, presupuestos, trabajos, facturación (normativa española / Veri*Factu), contratos recurrentes, cobros, gastos, CENTRAL, personal y costes, informes de rentabilidad, usuarios/permisos, copias de seguridad. Funcionamiento 100% local en un ordenador, offline. "No comenzar a programar hasta que la propuesta haya sido revisada y aprobada."

## Decisiones del usuario
- 2026-12-22: Windows; registro SIF ya y envío AEAT después; SS % global (ahora: con excepción por trabajador y periodo); primera entrega Fases 1 y 2; sin datos de ejemplo.
- 2026-12-22 (revisión): personal EXPLOTACIÓN / CENTRAL con clasificación histórica mensual; snapshot mensual de costes y asignaciones; borradores sin número; facturas emitidas inmodificables; distinguir VERI*FACTU / NO VERI*FACTU; exento vs 0 %; informes separan resultado, facturado, cobrado, pendiente, gastos pagados/pendientes; IVA no deducible = coste; copias diarias + manuales + previas a actualización/restauración, con verificación de integridad.

## Architecture (propuesta)
React (build estático) + FastAPI + MongoDB Community local (Windows). Auth local bcrypt+JWT. ReportLab/openpyxl. Adjuntos y copias en disco local. SQLite valorada; recomendación: MongoDB (ver respuesta).

## Status
- 2026-12-22: Propuesta revisada presentada. PENDIENTE DE APROBACIÓN. Sin código escrito.

## Backlog
- P0: Fase 1 + Fase 2 (facturación con registro SIF completo, contratos, cobros, gastos, CENTRAL)
- P1: Fase 3 personal; Fase 4 informes + PDF/Excel
- P2: Fase 5 instalador Windows; envío VERI*FACTU / firma NO VERI*FACTU con certificado
