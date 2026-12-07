# 001 · Interfaz gráfica para gcode-conv

| | |
|---|---|
| **Estado** | Aprobada e implementada |
| **Fecha** | 2026-12-08 |

## 1. Objetivo

Convertir archivos de Cookie Cutters Slicer sin usar la línea de comandos: elegir un archivo, ver la pieza, elegir la retracción y convertir.

La aplicación usa la misma lógica que `convert.py`. Con las mismas opciones, el archivo generado es idéntico al de la línea de comandos, que sigue funcionando.

### Fuera de alcance

- Editar los `.ini` desde la aplicación.
- Enviar archivos a la impresora.
- Impresoras que no sean Bambu Lab. El conversor genera órdenes propias de Bambu (progreso, capas, formato `.3mf`), así que otra marca necesitaría cambios en el código además de un `.ini`.
- Archivos que no vengan de Cookie Cutters Slicer.

## 2. Pantalla

```
┌──────────────────────────────────────────────────────────────────────┐
│ Impresora [Bambu Lab A1 mini ▾]                                      │
│ Origen    E:\...\gcode-samples                          [Cambiar...] │
│ Destino   E:\...\salida                                 [Cambiar...] │
├───────────────────────────┬──────────────────────────────────────────┤
│ Buscar [sergi           ] │                                          │
│                           │                                          │
│  P_Sergi#39.gcode         │              vista 3D                    │
│  P_Sergi#57.gcode         │         (girar, zoom, mover)             │
│  Sergi#03.gcode           │                                          │
│ ▸Sergi#45.gcode           │                                          │
│                           │  3 piezas · 98 x 120 x 12,8 mm           │
├───────────────────────────┴──────────────────────────────────────────┤
│ Retracción [1 · Configuración estándar ▾]              [ Convertir ] │
│ Sergi#45_A1mini.gcode.3mf creado. Impresión estimada: 33 min         │
└──────────────────────────────────────────────────────────────────────┘
```

Las medidas del dibujo son de ejemplo.

## 3. Requisitos

### Impresora

- **R1.** La lista muestra una entrada por cada carpeta de `impresoras/` que contenga un `impresora.ini`, con el `nombre` de su sección `[general]`.
- **R2.** Se recuerda la última impresora usada. Si ya no existe, se elige la primera.
- **R3.** Si un `.ini` tiene errores, esa impresora no se puede usar y se muestra el motivo. Las demás siguen disponibles.

### Carpetas y archivos

- **R4.** Origen y destino se eligen con el diálogo de carpetas de Windows.
- **R5.** Se recuerdan ambas al cerrar la aplicación. Si una ya no existe (por ejemplo, un USB desconectado), se avisa y se pide otra.
- **R6.** Se muestran los `.gcode` de la carpeta de origen por orden alfabético, sin entrar en subcarpetas.
- **R7.** Un cuadro de búsqueda filtra la lista por nombre, sin distinguir mayúsculas.
- **R8.** La lista se actualiza al volver a la ventana, para ver los archivos recién guardados.

### Retracción

- **R9.** La lista muestra los bloques `[retraccionN]` de la impresora, ordenados por número, como `N · descripcion`. Sin `descripcion`, se muestra `Retracción N`.
- **R10.** Al abrir la aplicación o cambiar de impresora se selecciona siempre la 1. Durante la sesión se mantiene la elegida.

### Conversión

- **R11.** `Convertir` solo está activo si hay impresora, archivo y destino.
- **R12.** Antes de convertir, un diálogo muestra la retracción elegida y el nombre de salida, que se puede editar. El nombre propuesto es:

  `<original sin .gcode>` + `patron_nombre` + `.` + `extension`

  Ejemplo: `Sergi#45.gcode` → `Sergi#45_A1mini.gcode.3mf`
- **R13.** No se aceptan nombres vacíos, con caracteres no válidos en Windows o con una extensión distinta de la configurada.
- **R14.** Si el archivo de salida ya existe, se pide confirmación para reemplazarlo.
- **R15.** El archivo original no se modifica nunca, aunque origen y destino sean la misma carpeta.
- **R16.** Al terminar se muestran el nombre creado y el tiempo estimado.
- **R17.** Si falla (no cabe en la cama, riesgo de choque, archivo no válido...), se muestra el mensaje del conversor y no queda ningún archivo a medias. Si ya había uno con ese nombre, se conserva.

### Vista 3D

- **R18.** Al seleccionar un archivo se dibuja su recorrido de impresión, sin los desplazamientos ni la purga inicial, centrado sobre la cama de la impresora elegida.
- **R19.** Se puede girar, acercar y mover con el ratón. El color cambia con la altura, para distinguir el perímetro de los dibujos interiores, que son más bajos.
- **R20.** Se muestran el número de piezas y las medidas del conjunto.
- **R21.** El archivo más grande de las muestras (3,5 MB, unos 117.000 tramos) aparece en menos de 2 segundos, sin bloquear la ventana.
- **R22.** Si un archivo no se puede dibujar, se indica en la zona de la vista. La aplicación sigue funcionando.
- **R23.** Funciona sin conexión a internet.

La vista dibuja líneas finas, no el grosor real del plástico. Sirve para reconocer la pieza, no para revisar la calidad de las uniones.

### Distribución

- **R24.** Funciona como `.exe` en equipos con Windows 10 u 11 sin Python. Se entrega como una carpeta que se copia entera.
- **R25.** `impresoras/` queda junto al `.exe`, para editar los `.ini` sin volver a crearlo.
- **R26.** Si falta WebView2, se muestra un aviso.

## 4. Carpeta de impresoras

```
impresoras/
  a1mini/
    impresora.ini               (antes a1mini.ini)
    a1mini_start.gcode
    a1mini_end.gcode
    plantilla_a1mini.gcode.3mf
```

Para añadir otra impresora Bambu se copia la carpeta y se adaptan sus archivos. Las rutas del `.ini` son relativas a su carpeta.

Cambios en el `.ini` respecto al actual:

```ini
[general]
nombre = Bambu Lab A1 mini
start = a1mini_start.gcode
end = a1mini_end.gcode
plantilla = plantilla_a1mini.gcode.3mf   ; nuevo: solo hace falta si extension = 3mf
modelo = N1                              ; nuevo: identificador de Bambu, ahora fijo en el código

[salida]                                 ; sin cambios
patron_nombre = _A1mini.gcode
extension = 3mf
```

## 5. Cambios en `convert.py`

- **C1.** Lee de la carpeta de la impresora la configuración, el inicio, el final, la plantilla y el modelo.
- **C2.** Nuevo parámetro `--impresora`, por defecto `a1mini`. Los comandos actuales siguen funcionando igual.
- **C3.** Las descripciones del `.ini` admiten el carácter `%`, que ahora provocaría un error.
- **C4.** El resultado de convertir las muestras no cambia respecto a la versión actual.

## 6. Propuesta técnica

| Opción | A favor | En contra |
|---|---|---|
| **pywebview + three.js** (recomendada) | Ventana propia, diálogos de Windows y 3D fluido. Reutiliza `convert.py` directamente. | Una dependencia de Python (`pywebview`) y la interfaz en HTML. |
| Tkinter | Viene con Python, sin instalar nada. | Sin 3D: girar 117.000 tramos iría a tirones. |
| PySide6 (Qt) | Interfaz nativa muy completa. | Instalación de cientos de MB y más código para el 3D. |

- **pywebview** abre una ventana con el motor de Edge (WebView2), que ya está en este equipo.
- **three.js** es la librería 3D habitual en web. Se guarda una copia en el proyecto (R23).
- Existe `gcode-preview`, un visor ya hecho, pero no se propone: estos archivos usan extrusión absoluta y varias piezas seguidas, y se necesita la cama y el centrado propios. Leer solo `G0`, `G1`, `G90`, `G91` y `G92` es poco código, porque ninguna muestra usa arcos (`G2`/`G3`).
- Los ajustes recordados se guardan en `%APPDATA%\gcode-conv\ajustes.json`, fuera de git.

## 7. Criterios de aceptación

1. `python test_convert.py` muestra `ok`, con pruebas nuevas para la carpeta de impresoras, el nombre de salida (R12, R13) y los fallos sin archivos a medias (R17).
2. Las muestras convertidas antes y después del cambio de carpetas dan el mismo G-code (C4).
3. `Sergi#45.gcode` con la retracción 2 da el mismo G-code desde la aplicación y desde la línea de comandos.
4. Al cerrar y abrir se conservan impresora, origen y destino, y la retracción vuelve a ser la 1.
5. Un archivo que no cabe en la cama muestra el error y no crea nada en el destino.
6. La vista 3D de `S1Ginkgo#02.gcode`, el archivo más grande, cumple R21.
7. Con la red desconectada, la aplicación abre y muestra la vista 3D.

## 8. Decisiones tomadas

| | Pregunta | Decisión |
|---|---|---|
| **D1** | ¿Tecnología? | pywebview + three.js |
| **D2** | ¿Convertir varios archivos a la vez? | No en la primera versión. Con varios, la confirmación pasaría a ser una lista de nombres y todos usarían la misma retracción. |
| **D3** | ¿Cómo se abre y en qué equipos? | Con un `.exe`, porque probablemente se usará en otro equipo (R24 a R26). |
| **D4** | ¿La retracción se mantiene al cambiar de archivo? | Sí, y se muestra en la confirmación. |

## 9. Plan de implementación

1. Carpeta `impresoras/` y cambios en `convert.py`, comparando las muestras antes y después.
2. Comprobar que `pywebview` se instala y abre una ventana con Python 3.14. Si falla, se revisa D1 antes de seguir.
3. Ventana con listas, carpetas, ajustes recordados y conversión.
4. Vista 3D.
5. `.exe` y README.

La aplicación ya es útil al acabar el paso 3. La vista 3D es opcional y no bloquea el resto.
