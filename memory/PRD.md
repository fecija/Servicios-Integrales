# PRD – Gestión de Servicios Integrales

## Original problem statement
Especificación funcional completa del usuario (primer mensaje): aplicación de gestión para empresa de servicios integrales (reformas, instalaciones, mantenimiento, conserjería, jardinería, limpieza) a comunidades, empresas y particulares. Clientes, lugares de trabajo, catálogo, presupuestos, trabajos/obras, facturación conforme a la normativa española (Veri*Factu), contratos recurrentes, cobros, gastos de explotación, CENTRAL, personal y costes, informes de rentabilidad (por trabajo, por lugar, general A–F), usuarios/permisos, copias de seguridad. Funcionamiento 100% local en un único ordenador, offline, acceso directo de escritorio, navegador local. "No comenzar a programar hasta que la propuesta haya sido revisada y aprobada."

## Decisiones del usuario
- Windows; MongoDB (aprobado tras comparar con SQLite); modalidad VERI*FACTU; envío AEAT en fase posterior; SS % general con excepción por trabajador y periodo; sin datos de ejemplo.
- Personal EXPLOTACIÓN / CENTRAL con clasificación histórica mensual; snapshot mensual de costes y asignaciones.
- Borradores sin número; emitidas inmodificables; rectificativas/anulaciones con trazabilidad.
- Gastos: introducir total; exento ≠ 0 %; IVA no deducible = coste.
- Copias diarias + manuales + previas a actualización/restauración, con verificación.

## Architecture
React (CRA) + FastAPI + MongoDB. Backend modules: core.py (db, auth JWT local, numeración, cálculo líneas), verifactu.py (huella SHA-256 alta/anulación según Orden HAC/1177/2024, QR, eventos encadenados, verificación), routes_auth, routes_master (maestros, empresa, logo, series, buscar, auditoría), routes_docs (presupuestos, trabajos, contratos, propuestas), routes_facturas (facturas, emitir, rectificar, anular, PDF, SIF, cobros, saldos), routes_gastos (gastos, adjuntos, dashboard), routes_backup (ZIP con manifest SHA-256, auto diaria, verificar, restaurar). Archivos (logo, PDFs emitidos, justificantes) guardados en Mongo `archivos` → incluidos en copias. Copias en DATA_DIR/backups o carpeta configurable.

## User personas
Gerente/administrador (todo), administrativo (introducción de datos), consulta (solo lectura).

## Implemented (2026-12-22) – Fases 1 y 2
- Setup inicial (admin + empresa), login local, usuarios y perfiles, auditoría.
- Configuración empresa, logo, tipos IVA, % SS, series configurables.
- Clientes (contactos, ficha 360°), lugares, catálogo, proveedores.
- Presupuestos con estados, PDF, convertir en trabajo / factura, trazabilidad.
- Trabajos con economía (presupuestado, facturado, cobrado, gastos, resultado, margen).
- Facturación: borradores, emisión con número correlativo, registro VERI*FACTU encadenado, QR, PDF conservado, rectificativas R1–R4 (I/S), anulación con registro, verificación de integridad, exportación, registro de eventos.
- Contratos recurrentes + propuestas de factura periódica (borrador, nunca automática).
- Cobros parciales/múltiples, exceso con confirmación (saldo a favor), anulación, antigüedad 1-30/31-60/61-90/>90, por cliente, del periodo.
- Gastos de explotación y CENTRAL con cálculo de IVA, deducibilidad, ISP, imputación, estado de pago, justificantes.
- Panel principal con KPIs y evolución 12 meses.
- Copias: manual, automática diaria, verificación, restauración con copia previa y aviso.
- Testing agent iteración 1: backend 90%→ corregido regex; frontend ~92%.

## Implemented (2026-12-22) – Fase 3 Personal
- routes_personal.py: trabajadores (ámbito EXPLOTACIÓN/CENTRAL, salario, complementos, otros, % SS propio), asignaciones exclusiva/compartida/sin imputar validadas (≤100 %, ≤ coste), CENTRAL sin asignaciones.
- Costes mensuales: líneas por trabajador y mes con HE, otros variables y % SS del periodo; meses abiertos se recalculan automáticamente; cierre congela copia histórica; reapertura solo admin con motivo (auditada).
- Informe de personal (por trabajador, mes, destino, no imputado, CENTRAL). Acceso restringido a admin o usuarios con "datos sensibles".
- Integración: personal imputado en economía del trabajo; panel con personal de explotación y CENTRAL en gastos generales.
- Testing iteración 2: 16/16 backend; corregidos meses no generados, carrera de respuestas en listas e importes no numéricos/negativos.

## Implemented (2026-12-22) – Fase 4 Informes
- routes_informes.py: /api/informes/{general|trabajos|lugares|clientes|servicios|mensual} por periodo (fechas), export /api/informes/export/{tipo}?formato=pdf|xlsx (también cobros y personal).
- General A–F (personal contado una vez, CENTRAL en E) + bloque de tesorería separado (cobrado, pendiente, gastos pagados/pendientes).
- Lugar: continuados vs puntuales, personal vía lugar/contrato/trabajo del lugar.
- Frontend pages/Informes.jsx con pestañas, selector de meses o fechas, comparativa entre periodos, gráfico mensual.
- IMPORTANTE: el usuario ya usa la vista previa con datos reales (usuario f.ecija, empresa "Vida Nueva"). Las pruebas de Fase 4 se hicieron en una base temporal en proceso (gi_tmp_informes_test, eliminada) y UI con respuestas simuladas; NO escribir datos de prueba en la base real.

## Implemented (2026-12-22) – Fase 5 Instalador Windows
- backend/server.py sirve la interfaz compilada si existe FRONTEND_BUILD (modo local, un único proceso en http://localhost:8765).
- backend/herramientas.py: copia | listar | verificar | restaurar <zip> (con copia previa obligatoria); routes_backup.restore_zip reutilizable.
- installer/windows: INSTALAR.bat, ACTUALIZAR.bat, scripts/instalar.ps1 (Python 3.11 + MongoDB por winget o desde carpeta requisitos, venv, .env con secreto aleatorio, accesos directos escritorio/menú Inicio, copia previa en actualizaciones), iniciar.vbs/iniciar.ps1, detener.ps1, recuperar.ps1, descargar_requisitos.ps1, LEEME.txt, requirements-local.txt (incluye tzdata), VERSION.
- installer/crear_paquete.sh: compila la interfaz sin scripts externos (index.local.html, API relativa /api) y genera installer/dist/GestionIntegral-Windows-<ver>.zip. Copia de descarga en frontend/public/descargas/.
- Verificado en Linux (base temporal): servir interfaz, rutas SPA, API, copia y restauración por herramienta. NO probado en un Windows real.

## Implemented (2026-12-26) – Libros de IVA
- routes_informes.py: /api/informes/emitidas (libro emitidas, anuladas listadas pero excluidas; rectificativas por sustitución restan el desglose original), /recibidas (gastos con NIF proveedor, deducible/no deducible), /iva (devengado + autorepercusión ISP − deducible, a ingresar/a compensar, detalle mensual); export PDF/Excel.
- Informes.jsx: pestañas Facturas emitidas, Facturas recibidas, IVA.
- Verificado en base temporal (cálculos correctos, 6 exportaciones 200). Paquete Windows 1.0.2.

## Implemented (2026-12-26) – Trabajos facturados salen de la lista activa
- Nuevo estado de trabajo "facturado"; sync_estado_trabajo tras emitir/anular facturas, convertir presupuesto en trabajo y cambio de importe presupuestado; sincronización al arrancar.
- Lista Trabajos y obras: filtro por defecto "Activos (en marcha)", además de cada estado y "Todos".
- Testing iteración 3 (base temporal): 8/8 backend tras corregir 2 casos límite, frontend 100 %. Paquete Windows 1.0.3.

## Implemented (2026-12-26) – Presupuestos facturados
- Estado automático "facturado" en presupuestos (facturas emitidas del presupuesto o de su trabajo ≥ base); vuelve a "aprobado" si se anula/rectifica. Filtros "Aprobado (pendiente de facturar)" y "Facturado".
- Protección contra doble facturación: bloquea facturar un presupuesto facturado o con borrador pendiente (trabajo/ordinaria/parcial con importe); pide confirmación si está facturado en parte.
- Testing iteración 4: 12/12 backend (base temporal), frontend 100 %. Paquete Windows 1.0.4.

## Implemented (2026-12-29) – Lectura de facturas de proveedor (opción C)
- lectura_facturas.py: POST /api/gastos/leer-factura (QR VERI*FACTU con OpenCV, texto PDF con pypdf; IA Gemini gemini-3-flash-preview solo si faltan datos), archivo pendiente, aviso de duplicados, proveedor por NIF; DELETE pendiente; /api/lectura/config (activar IA, clave local).
- Gastos: botón «Leer factura», panel de revisión, alta de proveedor, un gasto por tipo de IVA. Configuración: tarjeta de lectura.
- Instalador: pypdf/opencv en requirements-local; requirements-ia.txt opcional. Paquete 1.0.5. Testing iteración 5: 9/9 backend, frontend 95 % (corregido duplicado de proveedor al reintentar).

## Prioritized backlog
- P0: Fase 3 Personal (fichas, costes, SS, asignación exclusiva/compartida/no imputada, cierre mensual, datos sensibles).
- P0: Fase 4 Informes (trabajo, lugar, general A–F, personal, cobros, comparativas, PDF/Excel).
- P1: Reembolso/compensación de abonos de rectificativas; secuencia SIF con bloqueo; quitar rectificativa anulada de rectificada_por; pendiente_cobro sin excesos; selector de fechas dd/mm/aaaa; ocultar menú Sistema a no admin; etiquetas de badges (copias, usuarios inactivos).
- P2: Fase 5 instalador Windows (scripts, acceso directo, servir build estático), envío VERI*FACTU AEAT con certificado.

## Next tasks
Validación del usuario de Fases 1 y 2 → Fase 3.
