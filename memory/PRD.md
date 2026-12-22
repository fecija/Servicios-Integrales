# PRD – Gestión de Servicios Integrales

## Original problem statement
Especificación funcional completa (ver primer mensaje del usuario): app de gestión para empresa de servicios integrales (reformas, instalaciones, mantenimiento, conserjería, jardinería, limpieza). Clientes, lugares de trabajo, catálogo, presupuestos, trabajos, facturación (normativa española / Veri*Factu), contratos recurrentes, cobros, gastos, CENTRAL, personal y costes, informes de rentabilidad, usuarios/permisos, copias de seguridad. Funcionamiento 100% local en un ordenador, offline. "No comenzar a programar hasta que la propuesta haya sido revisada y aprobada."

## Decisiones del usuario (2026-12-22)
- Sistema operativo: Windows
- Veri*Factu: registro inalterable (huella encadenada, QR, log de eventos) ya; envío AEAT en fase posterior
- Seguridad Social: un único porcentaje global (editable)
- Primera entrega: Fases 1 y 2
- Sin datos de ejemplo

## Architecture (propuesta)
React (build estático) + FastAPI (Python) + MongoDB Community local en Windows. FastAPI sirve la interfaz en http://localhost. Auth local (bcrypt + JWT). PDF con ReportLab, Excel con openpyxl. Adjuntos y copias en disco local. Sin dependencias externas en tiempo de ejecución.

## Status
- 2026-12-22: Propuesta técnica presentada. PENDIENTE DE APROBACIÓN. Sin código escrito.

## Backlog
- P0: Fase 1 (config, clientes, lugares, catálogo, presupuestos, trabajos) + Fase 2 (facturación con registro SIF, contratos, cobros, gastos, CENTRAL)
- P1: Fase 3 personal; Fase 4 informes + exportación PDF/Excel
- P2: Fase 5 instalador Windows, pruebas, envío Veri*Factu a AEAT
