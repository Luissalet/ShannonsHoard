# Shannon's Hoard — capacidades para Faustus

Preguntas: `shannon_case_fits` (¿cabe mi placa en esta caja?, STL), `shannon_firmware_fits` (¿encaja este programa con mi placa?) y `shannon_part_needed` (¿qué circuito necesita esta pieza?). Contestan con una frase y no guardan nada.

Cambiar un diseño: `shannon_edit_design` con solo lo que cambia (pieza por referencia, red por nombre). Conserva la revisión anterior; en propuesta, cada valor se conserva o se descarta. Los hallazgos llevan `message_es`.

Lecturas MCP declaradas: shannon_examples, shannon_parts, shannon_firmware_header y shannon_enclosure. Devuelven datos o artefactos enmemoria, sin guardar ficheros/registros, y están disponibles en modoPlan. Check, estudio y evaluación de medidas conservan su persistencia. Sin cambios de permisos en Faustus. Conjunto40pruebas positivas y2omitidas por detección específica deGCC/cc.

Integración de familia1988: panel canónico mediante `/api/copilot`, borrador actual y última operación con su entrada exacta. Usa la conversación y los modelos globales de Faustus. Descubrir MCP no arranca HTTP; el Hub dispone de arranque explícito con puerto adaptable. Las herramientas se exponen por MCP stdio y, con la aplicación en marcha, en `/api/agent/tools` y `/api/agent/call`.

Estado: v0.1.0, integrado en main y visible en el Hub (arranque explícito). Arranque explícito `python -m shannon` (puerto 5245). MCP stdio `python -m shannon.mcp_server`.

Correcciones1983 y familia1988 integradas conecosystem1936, sin revisión aprobada nueva; conservar los votos históricos. Espacio propio shannon y proyectoFaustus74d2bc0f38db.38pruebas pasan,2omitidas por detección específica deGCC/cc;8regresiones de revisión incluyen MCPstdio real. Interfaz probada enBrave con circuitos inventados.

## Puede
- Comprobar conectividad, límites eléctricos (análisis nodal en continua en todo el rango del sensor), reguladores, corrientes y presupuesto de potencia.
- Comprobar que el firmware Arduino usa los pines como están cableados (ADC, solo entrada, ADC2 con Wi-Fi, pines sin usar o sin cablear).
- Estudiar la cadena de sensor con Monte Carlo y peor caso y decir dónde se cumple la precisión.
- Generar la tabla de conversión en C del circuito y bandas de aceptación para la prueba física; evaluar lecturas reales.
- Generar caja y tapa como especificación CAD de Vulcan.
- Importar netlists de KiCad (.net) sin lanzar KiCad.
- Guardar diseños con revisiones (`shannon_save_design`, `shannon_designs`), completos o no, sin ejecutar nada.
- Listar componentes con valores, unidades, tolerancias, pines y piezas iguales agrupadas (`shannon_components`), y buscar qué diseños usan una pieza (`shannon_component_uses`).
- Comparar dos diseños por dirección o en línea (`shannon_compare_designs`), con las incidencias que aparecen o desaparecen.
- Generar la plantilla de mediciones y evaluar el CSV relleno (`shannon_measurement_template`, `shannon_evaluate_measurements_csv`).
- Recibir la caja y el estudio térmico de un diseño (`attach_enclosure`), comprobar si la placa cabe y si el estudio usó esa revisión del modelo.
- Enviar un lote al taller (`shannon_send_parts`), la tabla de componentes a un proyecto (`shannon_send_table`) y la caja al estudio 3D (`shannon_build_enclosure`). `shannon_deliveries` devuelve los recibos.
- Publicar diseños y comprobaciones en la memoria central (`shannon_publish`).

La falta de masa de una placa impide afirmar que el diseño está limpio; no se inventa su punto de operación. Tensiones de pin/alimentación referidas a la masa de la placa. Presupuesto de reguladores externos y de placa propagado desde las cargas, independiente del orden de componentes; ciclos de alimentación explícitos. Registros únicos y publicación atómica incluso con mediciones distintas en el mismo segundo, sin dejar de leer IDs anteriores.

`x-family.open` resuelve `hoard://shannon/record/<id>` y `hoard://shannon/example/<id>`. Las listas de `shannon_records` y `shannon_examples` incluyen las direcciones. `GET /api/records/{id}/related` consulta la memoria central con el nombre guardado de un registro público que tenga dos términos distintivos.

## No puede (todavía)
- Transitorios, filtros, ruido, autocalentamiento, no linealidad real del ADC del ESP32.
- Más placas, sensores activos (I2C/SPI), motores o actuadores.
- Leer firmware que no sea estilo Arduino; compilar firmware.

## Herramientas MCP
shannon_examples, shannon_parts, shannon_check, shannon_sensor_study, shannon_firmware_header, shannon_evaluate_measurements, shannon_enclosure, shannon_import_kicad, shannon_records, shannon_delete_record, shannon_enclosures, shannon_designs, shannon_save_design, shannon_delete_design, shannon_components, shannon_component_uses, shannon_compare_designs, shannon_measurement_template, shannon_evaluate_measurements_csv, shannon_design_choices, shannon_project_choices, shannon_send_parts, shannon_send_table, shannon_build_enclosure, shannon_deliveries, shannon_publish, shannon_health, attach_enclosure, family_delivery_get.

Las piezas tienen dirección propia (`hoard://shannon/component/resistor-10k-1pct`), la misma en todos los diseños. Home Hoard reconoce así sus existencias. El localizador `design:<id>:<referencia>` o `record:<id>:<referencia>` señala el componente en el mapa de conexiones.

Contraste C adicional: los dos headers generados compilan y se ejecutan conMSVC enC11, /W4 /WX; valores de calibración y sensores abiertos/cortocircuitados pasan. Las dos omisiones depytestGCC se conservan como tales.

Conector nativo permanentec157889e-09ea-46cd-b296-6182e2a5effd, servidorMCP0605ea67, 9herramientas conectado desdeMain. La aplicación HTTP conserva su parada manual; stdio funciona sin arrancarla. Datos QA aislados y ninguna inferencia solicitada para comprobar estos helpers.

## Skills for the agents that connect

This app carries procedures from the skill library of the family's workspace for the agents that connect to it: `electronics-wiring-check`, `spec-driven-development`, `verification-loop`. They are named in what an agent reads on connecting, read with `skills_list` and `skill_read`, searched and assigned with `skills_library` and `skills_assign`, and offered as prompts. The person chooses them on the skills page (`/api/agent/skills/page`) or in the hub's Skills tab; the `skills` block of `faustus-plugin.json` holds what the app asks for by default.
