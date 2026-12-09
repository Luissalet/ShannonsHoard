# Shannon's Hoard

Comprobador local de electrónica pequeña: un circuito, el microcontrolador que lo lee, su firmware y su caja, comprobados juntos. [English](README.md)

![Shannon's Hoard](app-icon.png)

## Qué es

Shannon detecta los errores de cableado, de límites y de firmware que obligan a rehacer una placa, dice qué precisión tiene de verdad una cadena de sensor una vez contadas todas las tolerancias, genera la tabla de conversión del firmware que corresponde al circuito, da bandas de aceptación para la primera prueba física y dimensiona una caja para Vulcan's Hoard.

No es un editor de esquemas ni lanza KiCad: lee la exportación de netlist de KiCad o un diseño escrito en JSON.

## Qué hace

- **Objeto de diseño** (JSON): componentes (resistencia, condensador, termistor NTC, LED, conector, fuente, regulador, placa con microcontrolador, genérico), redes como listas `REF.PIN`, cadena de sensor (elemento, variable, rango, precisión objetivo, pin ADC), firmware y tamaño de placa. Los valores admiten `10k`, `4k7`, `100n`. Los que faltan (termistor sin beta, resistencia sin valor, fuente sin tensión) vuelven como preguntas.
- **Placas con las capacidades reales de cada pin**: ESP32 DevKit v1 (ADC1/ADC2, GPIO34, GPIO35, GPIO36 y GPIO39 solo de entrada, pines de arranque y límite de 3,6 V), Arduino Uno (A0-A5, lógica de 5 V) y Raspberry Pi Pico (GP26-28 con ADC). Los reguladores predefinidos son AMS1117-3.3, MCP1700-3.3 y LM7805. Para un regulador personalizado se pueden indicar la tensión de salida, la caída mínima de tensión y el límite de corriente.
- **Conectividad**: referencias o pines desconocidos, pines en dos redes (cortocircuitos), redes de un solo pin, redes pasivas flotantes y falta de masa del circuito. Se señalan los pines sin conectar de resistencias, condensadores, termistores NTC, LED, reguladores y fuentes de alimentación. La masa de cada placa con microcontrolador se comprueba por separado.
- **Comprobaciones eléctricas** por análisis nodal en continua. Las tensiones de los pines de señal se miden respecto a la masa de cada placa en 15 puntos a lo largo del rango del sensor, o a 25 °C si no se ha indicado un rango. El punto de funcionamiento nominal se calcula a 25 °C. Se comprueban las tensiones de alimentación, las redes alimentadas dos veces, la caída mínima de tensión, la sobrecarga y la disipación de los reguladores, además de la corriente de los LED y su conexión a pines solo de entrada. El presupuesto de potencia sigue las cargas por los reguladores en cascada y señala ciclos de alimentación.
- **Coherencia con el firmware** (C/C++ estilo Arduino para una sola placa). Resuelve los pines declarados mediante `#define`, `const` y `constexpr`, comprueba el uso y cableado del ADC, las salidas en pines solo de entrada, los conflictos de ADC2 con Wi-Fi y los pines sin cablear o sin usar, y detecta la resolución del ADC declarada en el código. El modelo del sensor usa la resolución de la placa o `sensor.adc_bits` si se indica en el diseño.
- **Estudio del sensor**: transferencia de la variable física al código ADC, resolución por LSB, Monte Carlo con las tolerancias del modelo (resistencias, R25 y beta del termistor NTC, tensiones de fuentes y reguladores), saturación y monotonía. Si la red de referencia ratiométrica de la placa está conectada y el diseño no fija `sensor.adc_ref`, cada simulación toma como referencia del ADC la tensión calculada de esa red. En los demás casos, la referencia tiene su propia tolerancia. El análisis del peor caso prueba todas las combinaciones de extremos hasta 12 parámetros, contando la referencia del ADC incluso en modo ratiométrico. Por encima de ese límite se usa el error máximo de Monte Carlo para estimar la precisión. Al comparar con la precisión objetivo se suma medio LSB expresado en la unidad de la variable física.
- **Tabla de firmware**: una cabecera C99 (`sensor_table.h`) con la tabla código-valor del circuito nominal y su función de interpolación, con el error de ida y vuelta.
- **Prueba física**: bandas de aceptación en los puntos de referencia del diseño o, por defecto, en el mínimo, el punto medio y el máximo del rango. Cada punto puede pasar, fallar, ser inestable, estar en un extremo del ADC (lo que puede indicar un sensor abierto o en cortocircuito) o ser desconocido. El veredicto general también comprueba la monotonía.
- **Caja**: caja abierta con fondo y orificio para el cable, más una tapa a juego, como especificaciones CAD (mm) para Vulcan's Hoard. Las dimensiones se calculan con la anchura, la profundidad y la altura del componente más alto indicadas en el diseño.
- **Importación de netlist de KiCad** (.net, exportación en expresiones S de KiCad 6–8). Identifica componentes por símbolo de biblioteca, valores y tolerancias de resistencias y condensadores desde el campo de valor, beta del termistor desde `10k B3950`, pines de ESP32/Uno/Pico desde sus funciones (`IO34` → `GPIO34`) y reguladores por referencia. La alimentación se indica expresamente. El diseño importado contiene componentes y redes, con preguntas sobre lo que el importador no ha podido deducir.
- **Registros** de las comprobaciones, estudios de sensor y evaluaciones de medidas completados, con el diseño exacto usado. Los registros de evaluación guardan también las lecturas.

El ejemplo incluido es un nodo de temperatura de máquina (ESP32, divisor con NTC de 10k en GPIO34, AMS1117 desde USB de 5 V y LED de estado). Pasa la comprobación sin incidencias. Con las tolerancias del ejemplo, el modelo cumple ±2,5 °C de 10 a 84 °C dentro del rango de −20 a 120 °C. Usa como referencias un baño de hielo, la temperatura ambiente medida con un termómetro de referencia y el agua hirviendo. Las comprobaciones detectan tres variantes con fallos (pin equivocado en el firmware, divisor alimentado a 5 V o LED en un pin solo de entrada).

## Cómo ejecutarlo

Requiere Python 3.11 o superior. El extra `test` instala las dependencias de las pruebas.

```
python -m venv .venv
.venv\Scripts\pip install -e .[test]
.venv\Scripts\python -m shannon            # http://127.0.0.1:5245
.venv\Scripts\python -m pytest
```

La interfaz web está en inglés. Elige un ejemplo, edita el diseño JSON o importa un archivo `.net` y ejecuta la comprobación o el estudio del sensor. Introduce las lecturas de prueba en **Sensor**, descarga `sensor_table.h`, `enclosure.cad.json` y `lid.cad.json` desde **Firmware** y **Enclosure**, y abre los informes guardados desde **Records**.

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
| GET | `/api/records?limit=100`, `/api/records/{id}` | comprobaciones, estudios y evaluaciones de medidas guardados |

Las comprobaciones, los estudios, la generación de cabeceras, la evaluación de medidas y la generación de cajas devuelven HTTP 422 con los detalles si el diseño es inválido o está incompleto. La importación de KiCad devuelve su estado y las preguntas en el cuerpo de la respuesta.

## Límites

El modelo solo analiza continua y omite transitorios, filtrado, ruido, autocalentamiento del termistor y efectos de muestreo del ADC. El presupuesto de potencia tiene en cuenta los LED y las salidas del microcontrolador fuera del análisis nodal. El ADC del ESP32 se modela ideal y lineal. El real necesita calibración. La biblioteca describe tres placas y ofrece tres reguladores predefinidos. Las comprobaciones de firmware se basan en patrones de código estilo Arduino. Una simulación no demuestra cómo se comporta una placa real ni certifica que cumpla una norma. Las bandas de prueba permiten comparar las lecturas reales con el modelo.

## Conexión con Faustus y Hoard Hub

`faustus-plugin.json` registra la app como plugin de Faustus. El Hub arranca la aplicación web de forma explícita, en un puerto que se adapta si el predeterminado está ocupado. El panel envía el borrador actual del circuito (incluido JSON incompleto) y la entrada exacta y el resumen del resultado de la última petición POST con respuesta JSON. La descarga de la cabecera de firmware usa una respuesta de texto. La conversación, el modelo y las herramientas se quedan en Faustus.

El panel usa `GET /api/copilot/info`, `GET /api/copilot/panel.js`, `GET /api/copilot/launcher.js` y `POST /api/copilot/proxy`. La URL de Faustus se puede configurar con `SHANNON_FAUSTUS_URL` o con la variable compartida `HOARD_FAUSTUS_URL`. El panel admite `HOARD_FAUSTUS_TOKEN` para autenticarse con Faustus.

**Abrir por dirección.** Cada registro guardado tiene la dirección `hoard://shannon/record/<id>`. El bloque `x-family.open` del manifiesto la traduce a `/?record=<id>`, de modo que el Hub y las demás apps abren ese registro: la página lo muestra en la pestaña Records y carga su diseño en el editor. Los identificadores de la pestaña Records enlazan a esa misma dirección, y un identificador desconocido se indica como tal. La app no consulta nada sobre un registro en la memoria de la familia.

MCP (stdio, `python -m shannon.mcp_server`) no arranca ninguna aplicación HTTP.

| Grupo | Herramientas |
| --- | --- |
| Lecturas puras (indicación de solo lectura, disponibles en modo Plan de Faustus y sin crear registros ni archivos) | `shannon_examples`, `shannon_parts`, `shannon_firmware_header`, `shannon_enclosure` |
| Comprobaciones, estudios y evaluaciones de medidas (guardan registros) | `shannon_check`, `shannon_sensor_study`, `shannon_evaluate_measurements` |
| Importación de KiCad desde la ruta de un `.net` o el texto de la netlist | `shannon_import_kicad` |
| Registros | `shannon_records` |

El plugin declara `electronics-wiring-check`, `spec-driven-development` y `verification-loop` en su bloque de skills. Se eligen en la pestaña Skills del Hub. Cuando la app tiene copias locales, MCP nombra las skills al conectar y ofrece prompts `skill-<slug>`. Usa `skills_list` y `skill_read` para listarlas y leerlas, y `skills_library` y `skills_assign` para buscarlas y asignarlas. `SHANNON_DATA_DIR` permite indicar al conector MCP de skills otro directorio para estas copias. `HOARD_SKILLS=0` desactiva el conector.

## Estructura del proyecto

| Ruta | Contenido |
| --- | --- |
| `shannon/circuit.py`, `shannon/analysis.py` | Modelo de netlist y análisis nodal en continua |
| `shannon/design.py`, `shannon/parts.py` | Objeto de diseño y biblioteca de placas y reguladores |
| `shannon/firmware.py` | Análisis de pines del firmware y generación de la cabecera |
| `shannon/kicad.py` | Importación de netlist de KiCad |
| `shannon/service.py`, `shannon/app.py`, `shannon/static/` | Servicio, API HTTP y página web |
| `shannon/mcp_server.py` | Servidor MCP |
| `shannon/hoard_link/` | Código compartido de la familia Hoard |
| `tests/` | Pruebas. Dos compilan cabeceras C99 generadas con `gcc` o `cc` y se omiten cuando no está disponible ninguno de los dos comandos. |
| `docs/` | Notas de investigación (en español) |

## Créditos

Python con NumPy; la cabecera generada es C99 estándar.
