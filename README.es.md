# Shannon's Hoard

Comprobador local de electrónica pequeña: un circuito, el microcontrolador que lo lee, su firmware y su caja, comprobados juntos. [English](README.md)

![Shannon's Hoard](app-icon.png)

## Qué es

Shannon detecta los errores de cableado, de límites y de firmware que obligan a rehacer una placa, dice qué precisión tiene de verdad una cadena de sensor una vez contadas todas las tolerancias, genera la tabla de conversión del firmware que corresponde al circuito, da bandas de aceptación para la primera prueba física y dimensiona una caja para Vulcan's Hoard.

No es un editor de esquemas ni lanza KiCad: lee la exportación de netlist de KiCad o un diseño escrito en JSON.

## Qué hace

- **Editar desde el mapa de conexiones**: en la pestaña Componentes, al elegir una pieza se cambian su valor, su tolerancia y la red de cada patilla, y se añaden o se quitan piezas; el editor lo refleja. «Comprobar el diseño» lista los fallos, lleva a la pieza en el mapa y guarda la comprobación como registro.
- **Preguntas desde otras apps**: `shannon_case_fits` mide el hueco de una caja (STL) y dice qué placas guardadas caben y con cuánta holgura; `shannon_firmware_fits` dice si un programa usa las patillas que están conectadas; `shannon_part_needed` dice qué diseños necesitan una pieza por su nombre («resistencia 10k 1 %»).
- **Cambios propuestos**: un agente cambia un diseño con `shannon_edit_design`; en propuesta, cada valor, patilla o pieza se conserva o se descarta por separado debajo del diseño que toca o en el Hub, y cada cambio deja su revisión.
- **Cosas de la familia**: diseños y comprobaciones se ven con Espacio (el mapa dibujado), se llevan a otras apps y salen como CSV, SVG, JSON o informe en Markdown.

- **Objeto de diseño** (JSON): componentes (resistencia, condensador, termistor NTC, LED, conector, fuente, regulador, placa con microcontrolador, genérico), redes como listas `REF.PIN`, cadena de sensor (elemento, variable, rango, precisión objetivo, pin ADC), firmware y tamaño de placa. Los valores admiten `10k`, `4k7`, `100n`. Los que faltan (termistor sin beta, resistencia sin valor, fuente sin tensión) vuelven como preguntas.
- **Placas con las capacidades reales de cada pin**: ESP32 DevKit v1 (ADC1/ADC2, GPIO34, GPIO35, GPIO36 y GPIO39 solo de entrada, pines de arranque y límite de 3,6 V), Arduino Uno (A0-A5, lógica de 5 V) y Raspberry Pi Pico (GP26-28 con ADC). Los reguladores predefinidos son AMS1117-3.3, MCP1700-3.3 y LM7805. Para un regulador personalizado se pueden indicar la tensión de salida, la caída mínima de tensión y el límite de corriente.
- **Conectividad**: referencias o pines desconocidos, pines en dos redes (cortocircuitos), redes de un solo pin, redes pasivas flotantes y falta de masa del circuito. Se señalan los pines sin conectar de resistencias, condensadores, termistores NTC, LED, reguladores y fuentes de alimentación. La masa de cada placa con microcontrolador se comprueba por separado.
- **Comprobaciones eléctricas** por análisis nodal en continua. Las tensiones de los pines de señal se miden respecto a la masa de cada placa en 15 puntos a lo largo del rango del sensor, o a 25 °C si no se ha indicado un rango. El punto de funcionamiento nominal se calcula a 25 °C. Se comprueban las tensiones de alimentación, las redes alimentadas dos veces, la caída mínima de tensión, la sobrecarga y la disipación de los reguladores, además de la corriente de los LED y su conexión a pines solo de entrada. El presupuesto de potencia sigue las cargas por los reguladores en cascada y señala ciclos de alimentación.
- **Coherencia con el firmware** (C/C++ estilo Arduino para una sola placa). Resuelve los pines declarados mediante `#define`, `const` y `constexpr`, comprueba el uso y cableado del ADC, las salidas en pines solo de entrada, los conflictos de ADC2 con Wi-Fi y los pines sin cablear o sin usar, y detecta la resolución del ADC declarada en el código. El modelo del sensor usa la resolución de la placa o `sensor.adc_bits` si se indica en el diseño.
- **Estudio del sensor**: transferencia de la variable física al código ADC, resolución por LSB, Monte Carlo con las tolerancias del modelo (resistencias, R25 y beta del termistor NTC, tensiones de fuentes y reguladores), saturación y monotonía. Si la red de referencia ratiométrica de la placa está conectada y el diseño no fija `sensor.adc_ref`, cada simulación toma como referencia del ADC la tensión calculada de esa red. En los demás casos, la referencia tiene su propia tolerancia. El análisis del peor caso prueba todas las combinaciones de extremos hasta 12 parámetros, contando la referencia del ADC incluso en modo ratiométrico. Por encima de ese límite se usa el error máximo de Monte Carlo para estimar la precisión. Al comparar con la precisión objetivo se suma medio LSB expresado en la unidad de la variable física.
- **Tabla de firmware**: una cabecera C99 (`sensor_table.h`) con la tabla código-valor del circuito nominal y su función de interpolación, con el error de ida y vuelta.
- **Prueba física**: bandas de aceptación en los puntos de referencia del diseño o, por defecto, en el mínimo, el punto medio y el máximo del rango. Cada punto puede pasar, fallar, ser inestable, estar en un extremo del ADC (lo que puede indicar un sensor abierto o en cortocircuito) o ser desconocido. El veredicto general también comprueba la monotonía.
- **Caja**: caja abierta con fondo y orificio para el cable, más una tapa a juego, como especificaciones CAD (mm) para Vulcan's Hoard. Las dimensiones se calculan con la anchura, la profundidad y la altura del componente más alto indicadas en el diseño.
- **Biblioteca de diseños**: guarda un borrador con su nombre sin ejecutar nada, completo o no. Cada cambio guardado es una revisión que se puede volver a abrir. El editor conserva el borrador mientras se consultan registros y otros diseños.
- **Lista de componentes y mapa de conexiones**: una línea por referencia con valor, unidad, tolerancia, cantidad y pines, y las piezas iguales agrupadas con su total. El mapa dibuja cada componente sobre las redes que toca. Al elegir una pieza o una red se ve con qué se conecta, también desde un aviso de la comprobación. Una netlist parcial se puede inventariar: los valores que faltan se señalan. Descarga en CSV.
- **Comparación de diseños**: el editor frente a un diseño guardado, un registro o un ejemplo. Muestra piezas añadidas, retiradas y cambiadas, pines que cambian de red, cambios del sensor, la placa y el firmware, y las incidencias que aparecen o desaparecen.
- **Mediciones en CSV**: una plantilla con los puntos de prueba y sus bandas, y la lectura del archivo relleno (comas, punto y coma o tabuladores) con el mismo evaluador que las lecturas escritas a mano.
- **Importación de netlist de KiCad** (.net, exportación en expresiones S de KiCad 6–8). Identifica componentes por símbolo de biblioteca, valores y tolerancias de resistencias y condensadores desde el campo de valor, beta del termistor desde `10k B3950`, pines de ESP32/Uno/Pico desde sus funciones (`IO34` → `GPIO34`) y reguladores por referencia. La alimentación se indica expresamente. El diseño importado contiene componentes y redes, con preguntas sobre lo que el importador no ha podido deducir.
- **Soltar una netlist**: un `.net` soltado en cualquier punto de la mesa se importa con la alimentación escrita en la tarjeta de importación.
- **Cajas adjuntas**: un modelo 3D y su estudio térmico quedan unidos al registro del diseño para el que se hicieron. Shannon comprueba si la placa cabe en el modelo y si el estudio usó esa misma revisión de la geometría, y muestra sus temperaturas.
- **Registros** de las comprobaciones, estudios de sensor y evaluaciones de medidas completados, con el diseño exacto usado. Los registros de evaluación guardan también las lecturas.

El ejemplo incluido es un nodo de temperatura de máquina (ESP32, divisor con NTC de 10k en GPIO34, AMS1117 desde USB de 5 V y LED de estado). Pasa la comprobación sin incidencias. Con las tolerancias del ejemplo, el modelo cumple ±2,5 °C de 10 a 84 °C dentro del rango de −20 a 120 °C. Usa como referencias un baño de hielo, la temperatura ambiente medida con un termómetro de referencia y el agua hirviendo. Las comprobaciones detectan tres variantes con fallos (pin equivocado en el firmware, divisor alimentado a 5 V o LED en un pin solo de entrada).

## Cómo ejecutarlo

Requiere Python 3.11 o superior. Para las pruebas, instala `".[test]"` y ejecuta `python -m pytest`.

Windows:

```powershell
git clone https://github.com/Luissalet/ShannonsHoard.git
cd ShannonsHoard
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m shannon   # http://127.0.0.1:5245
```

Linux y macOS:

```sh
git clone https://github.com/Luissalet/ShannonsHoard.git
cd ShannonsHoard
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m shannon   # http://127.0.0.1:5245
```

La interfaz web está en español y en inglés, según el navegador. Se elige un ejemplo o un diseño vacío, se edita el diseño en JSON o se importa un archivo `.net`, y se lanza una comprobación o un estudio del sensor; la cuenta de errores y avisos sigue cada cambio. **Firmware** tiene el código del diseño, los pines que usa y `sensor_table.h`, y una incidencia del firmware lleva a su línea. **Caja** tiene el tamaño de la placa, el dibujo de la caja, `enclosure.cad.json` y `lid.cad.json`. **Sensor** admite lecturas de prueba y **Registros** abre los informes guardados.

Usa `python -m shannon --port PORT` para cambiar el puerto local. Define `SHANNON_DATA` para usar un mismo directorio de datos personalizado en HTTP y MCP. El directorio predeterminado es `data/` junto al paquete, con los informes en `records/`.

## API HTTP

| Método | Ruta | Para qué |
| --- | --- | --- |
| GET | `/` | interfaz web |
| GET | `/api/health` | identificador de servicio `shannon-hoard` y versión |
| GET | `/api/parts` | placas con capacidades de pin y reguladores |
| GET | `/api/examples`, `/api/examples/{id}` | diseño resuelto y variantes rotas (`machine_sensor:wrong_pin`, …) |
| POST | `/api/check` | `{design}` → incidencias, punto de funcionamiento, presupuesto de potencia, uso de pines del firmware |
| POST | `/api/sensor` | `{design, samples, seed}` → transferencia, errores, rango de precisión, tabla de firmware y plan de pruebas. Por defecto usa 2000 muestras y semilla 7. Admite de 100 a 20 000 muestras. |
| POST | `/api/firmware/header` | `{design}` → `sensor_table.h` |
| POST | `/api/measurements` | `{design, readings: [{value, codes}], noise_lsb}` → veredictos y plan de pruebas. Una lectura también puede usar un solo `code`. El margen de ruido predeterminado es de 4 LSB. |
| POST | `/api/enclosure` | `{design, wall, clearance, cable_hole}` → especificaciones CAD de Vulcan. Las dimensiones son opcionales y valen 2, 1,5 y 6 mm por defecto, respectivamente. |
| POST | `/api/import/kicad` | `{netlist, name, supplies: [{net, voltage, tolerance, max_ma}]}` → diseño, estado y preguntas. `name` y `supplies` son opcionales. |
| POST | `/api/measurements/template.csv`, `/api/measurements/csv` | plantilla con los puntos de prueba; `{design, csv_text}` → veredictos de la plantilla rellena |
| GET, POST | `/api/designs` | buscar por nombre (`q`); guardar `{design, name, design_id}`. Con `design_id` añade una revisión. |
| GET, DELETE | `/api/designs/{id}` | diseño en su última revisión o en `?revision=`, con su historial |
| POST | `/api/components`, `/api/components.csv` | `{design}` → líneas, grupos y redes |
| GET | `/api/components/{pieza}` | diseños guardados que usan esa pieza y con qué referencias |
| POST | `/api/compare` | `{before, after}`, cada uno un diseño o una dirección de familia |
| POST | `/api/designs/{id}/send/parts`, `/send/table`, `/build-enclosure`, `/publish` | enviar un lote al taller, guardar la tabla en un proyecto, crear la caja en 3D y publicar en la memoria central. También con `/api/records/{id}/…`. |
| GET | `/api/designs/{id}/deliveries` | lo enviado desde un diseño, con sus recibos |
| GET | `/api/records?limit=100`, `/api/records/{id}` | comprobaciones, estudios y evaluaciones de medidas guardados. `DELETE` borra uno y `/enclosures` lista sus cajas. |

Las comprobaciones, los estudios, la generación de cabeceras, la evaluación de medidas y la generación de cajas devuelven HTTP 422 con los detalles si el diseño es inválido o está incompleto. La importación de KiCad devuelve su estado y las preguntas en el cuerpo de la respuesta.

## Límites

El modelo solo analiza continua y omite transitorios, filtrado, ruido, autocalentamiento del termistor y efectos de muestreo del ADC. El presupuesto de potencia tiene en cuenta los LED y las salidas del microcontrolador fuera del análisis nodal. El ADC del ESP32 se modela ideal y lineal. El real necesita calibración. La biblioteca describe tres placas y ofrece tres reguladores predefinidos. Las comprobaciones de firmware se basan en patrones de código estilo Arduino. Una simulación no demuestra cómo se comporta una placa real ni certifica que cumpla una norma. Las bandas de prueba permiten comparar las lecturas reales con el modelo.

## Conexión con Faustus y Hoard Hub

`faustus-plugin.json` registra la app como plugin de Faustus. El Hub arranca la aplicación web de forma explícita, en un puerto que se adapta si el predeterminado está ocupado. El panel envía el borrador actual del circuito (incluido JSON incompleto) y la entrada exacta y el resumen del resultado de la última petición POST con respuesta JSON. La descarga de la cabecera de firmware usa una respuesta de texto. La conversación, el modelo y las herramientas se quedan en Faustus.

El bloque `x-knowledge` del manifiesto dice a la memoria central de la familia qué sabe esta app: los tipos que escribe (`design`, `record`); no emite eventos. Ver docs/KNOWLEDGE.md del Hub.

El panel usa `GET /api/copilot/info`, `GET /api/copilot/panel.js`, `GET /api/copilot/launcher.js` y `POST /api/copilot/proxy`. La URL de Faustus se puede configurar con `SHANNON_FAUSTUS_URL` o con la variable compartida `HOARD_FAUSTUS_URL`. El panel admite `HOARD_FAUSTUS_TOKEN` para autenticarse con Faustus.

**Abrir por dirección.** Los diseños, los registros y los ejemplos tienen direcciones de familia. Al abrirlos, el editor carga el diseño si no hay un borrador propio sin guardar. Cada tipo de pieza tiene además su dirección (`hoard://shannon/component/resistor-10k-1pct`), igual en todos los diseños, para que el inventario reconozca las existencias. Con el localizador `design:<id>:<referencia>` abre el diseño y señala el componente en el mapa. Los registros públicos con nombres distintivos pueden mostrar elementos relacionados de la memoria central.

**Entregas.** `plan_from_parts` lleva al taller una línea por referencia, con la cantidad y la fecha del lote. `register_design_table` guarda la lista en un proyecto de Atlas con la revisión del diseño. `attach_enclosure` recibe la caja y el estudio térmico. Si el destino está parado, la página ofrece arrancarlo y enviar. Un reintento recupera la entrega anterior en lugar de duplicarla.

MCP (stdio, `python -m shannon.mcp_server`) no arranca ninguna aplicación HTTP. Una llamada va a la app si está abierta y se contesta ahí mismo si está cerrada; en los dos casos queda en su historial, se puede deshacer, y un agente que solo propone deja una propuesta.

| Grupo | Herramientas |
| --- | --- |
| Lecturas puras (indicación de solo lectura, disponibles en modo Plan de Faustus y sin crear registros ni archivos) | `shannon_examples`, `shannon_parts`, `shannon_firmware_header`, `shannon_enclosure` |
| Comprobaciones, estudios y evaluaciones de medidas (guardan registros) | `shannon_check`, `shannon_sensor_study`, `shannon_evaluate_measurements` |
| Importación de KiCad desde la ruta de un `.net` o el texto de la netlist | `shannon_import_kicad` |
| Registros | `shannon_records`, `shannon_delete_record`, `shannon_enclosures` |
| Diseños y componentes | `shannon_designs`, `shannon_save_design`, `shannon_edit_design`, `shannon_delete_design`, `shannon_components`, `shannon_component_uses`, `shannon_compare_designs` |
| Preguntas | `shannon_case_fits`, `shannon_firmware_fits`, `shannon_part_needed` |
| Mediciones en CSV | `shannon_measurement_template`, `shannon_evaluate_measurements_csv` |
| Familia | `attach_enclosure`, `family_delivery_get`, `shannon_design_choices`, `shannon_project_choices`, `shannon_send_parts`, `shannon_send_table`, `shannon_build_enclosure`, `shannon_deliveries`, `shannon_publish`, `shannon_health` |

La aplicación en marcha sirve las mismas herramientas en `/api/agent/tools` y `/api/agent/call` para el Hub.

El plugin declara `electronics-wiring-check`, `spec-driven-development` y `verification-loop` en su bloque de skills. Se eligen en la pestaña Skills del Hub. Cuando la app tiene copias locales, MCP nombra las skills al conectar y ofrece prompts `skill-<slug>`. Usa `skills_list` y `skill_read` para listarlas y leerlas, y `skills_library` y `skills_assign` para buscarlas y asignarlas. `SHANNON_DATA_DIR` permite indicar al conector MCP de skills otro directorio para estas copias. `HOARD_SKILLS=0` desactiva el conector.

## Estructura del proyecto

| Ruta | Contenido |
| --- | --- |
| `shannon/circuit.py`, `shannon/analysis.py` | Modelo de netlist y análisis nodal en continua |
| `shannon/design.py`, `shannon/parts.py` | Objeto de diseño y biblioteca de placas y reguladores |
| `shannon/firmware.py` | Análisis de pines del firmware y generación de la cabecera |
| `shannon/kicad.py` | Importación de netlist de KiCad |
| `shannon/service.py`, `shannon/app.py`, `shannon/static/` | Servicio, API HTTP y página web |
| `shannon/library.py`, `shannon/bom.py`, `shannon/compare.py` | Biblioteca de diseños, lista de componentes y comparación |
| `shannon/asks.py`, `shannon/phrases.py` | Preguntas de otras apps; los hallazgos en español |
| `shannon/family_materials.py`, `shannon/design_proposals.py` | Cosas y materiales para la familia; cambios propuestos a un diseño |
| `shannon/handoffs.py` | Entregas con las demás aplicaciones |
| `shannon/mcp_server.py`, `shannon/agent_bridge.py` | Servidor MCP y su ruta HTTP para el Hub |
| `shannon/hoard_link/` | Código compartido de la familia Hoard |
| `tests/` | Pruebas. Dos compilan cabeceras C99 generadas con `gcc` o `cc` y se omiten cuando no está disponible ninguno de los dos comandos. |
| `docs/` | Notas de investigación (en español) |

## Créditos

Python con NumPy; la cabecera generada es C99 estándar.
