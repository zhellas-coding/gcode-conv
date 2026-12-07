# gcode-conv

Convierte archivos `.gcode` de **Cookie Cutters Slicer** preparados para la **Artillery Genius** en archivos para la **Bambu Lab A1 mini** (con AMS lite).

Lo que cambia y lo que se conserva:

- **Se cambia** el inicio y el final de la Genius por los de la A1 mini: carga de filamento desde el AMS, limpieza del nozzle, nivelado, línea de purga y calibración de flujo.
- **Se centra** la impresión en la cama de la A1 mini.
- **Se aplican** la retracción y los ajustes de primera capa configurados en [`a1mini.ini`](a1mini.ini).
- **Se añade** el progreso (porcentaje, tiempo restante y capa) para la pantalla de la impresora.
- **Se conserva** todo lo demás del original: capas, cambios de temperatura y ventilador por capa, y velocidades.

## Requisitos

- Python 3.8 o superior. No hace falta instalar nada más.
- Para generar archivos `.gcode.3mf` (recomendado), una **plantilla** exportada una sola vez desde Bambu Studio (ver abajo).

## Qué formato de salida usar

| Salida | AMS | Cómo se imprime |
|---|---|---|
| **`.gcode.3mf`** (recomendado) | Sí. El hueco del AMS se elige en la pantalla de la impresora, como con cualquier archivo de Bambu Studio. | Copiar a la tarjeta SD. |
| `.gcode` | No. La impresora pide cargar el filamento a mano en el extrusor. | Copiar a la tarjeta SD. Bambu Studio no abre `.gcode` normales. |

## Preparar la plantilla (una sola vez)

El `.gcode.3mf` es un paquete con metadatos de Bambu Studio que la impresora necesita para usar el AMS. En lugar de inventarlos, el conversor copia los de un archivo real exportado desde tu Bambu Studio y solo cambia el G-code de dentro.

1. En Bambu Studio, elige la impresora **Bambu Lab A1 mini (nozzle 0.4)**, la placa **Textured PEI** y **un solo filamento PLA**.
2. Añade cualquier pieza pequeña, por ejemplo un cubo (clic derecho en la placa → *Añadir primitiva* → *Cubo*).
3. Pulsa **Laminar placa**.
4. Menú **Archivo → Exportar → Exportar archivo de placa laminada** y guárdalo en la carpeta del proyecto como **`plantilla_a1mini.gcode.3mf`**.

En la pantalla de la impresora se verá la miniatura de la pieza de la plantilla (el cubo) en lugar del cortador. Es solo estético.

## Uso

Desde la carpeta del proyecto:

```
python convert.py <entrada.gcode> <salida.gcode.3mf> [--plantilla archivo.gcode.3mf] [--retraccion N]
python convert.py <entrada.gcode> <salida.gcode> [--slot N] [--retraccion N]
```

| Parámetro | Descripción |
|---|---|
| `entrada.gcode` | Archivo original de la Genius. No se modifica. |
| `salida` | Archivo que se genera. Su extensión decide el formato: `.gcode.3mf` o `.gcode`. No puede ser el mismo que la entrada. |
| `--plantilla` | Solo para `.gcode.3mf`. Plantilla de Bambu Studio. Por defecto `plantilla_a1mini.gcode.3mf` en la carpeta del proyecto. |
| `--slot N` | Solo para `.gcode`. Hueco del AMS lite: `0` a `3`. Por defecto `0`. En la práctica la impresora no usa el AMS con `.gcode` normales. |
| `--retraccion N` | Usa el bloque `[retraccionN]` de `a1mini.ini`. Por defecto `1`. |

Ejemplos:

```
python convert.py gcode-samples/1pieza.gcode salida/1pieza_A1mini.gcode.3mf
python convert.py gcode-samples/1pieza.gcode salida/1pieza_A1mini.gcode
```

Si todo va bien muestra `OK -> salida/...` y el tiempo estimado de impresión, sin contar la preparación (calentar, limpiar, nivelar), que suele añadir unos minutos. La carpeta de salida tiene que existir antes de lanzar el comando.

Para convertir todos los archivos de una carpeta de una vez (PowerShell):

```powershell
Get-ChildItem gcode-samples\*.gcode | ForEach-Object { python convert.py $_.FullName "salida\$($_.BaseName)_A1mini.gcode.3mf" }
```

## Configuración: `a1mini.ini`

```ini
[cama]
ancho = 180   ; mm
fondo = 180   ; mm
alto = 180    ; mm
margen = 2    ; mm libres hasta el borde

[retraccion1]
longitud = 0.8                ; mm
velocidad = 30                ; mm/s al retraer
velocidad_recuperacion = 30   ; mm/s al recuperar
extra = 0                     ; mm de filamento de más al recuperar

[retraccion2]                 ; se elige con --retraccion 2
longitud = 0.4
velocidad = 30
velocidad_recuperacion = 30
extra = 0.03

[cabezal]
delante = 20
detras = 75
izquierda = 30
derecha = 30
altura = 5
holgura = 3

[primera_capa]
nivelado = si
flujo = 100
```

- **Cama**: si la impresión no cabe (contando el margen) o es más alta que `alto`, el script se detiene con un mensaje y no genera nada.
- **Retracción**: se usa `[retraccion1]` salvo que elijas otro bloque con `--retraccion N`; puedes añadir los que quieras. Los valores de `[retraccion1]` son los del perfil oficial de Bambu Studio para la A1 mini. Sustituyen las retracciones normales del original (~1,41 mm a 40 mm/s). Al recuperar se mantiene el pequeño extra de purga que traía el original. La retracción de 2,5 mm al terminar cada pieza y la purga al empezar cada pieza no se tocan.
- **Cabezal**: medidas del cabezal de la A1 mini desde el centro del nozzle (delante = hacia el observador) y altura de su parte más baja sobre la punta del nozzle. Con archivos de varias piezas, que se imprimen una tras otra, el conversor comprueba que el cabezal nunca pase por encima de una pieza ya impresa mientras está más bajo que ella. `holgura` se suma a todas las medidas como margen de seguridad. Si hay riesgo, se detiene con `Riesgo de choque: ...` y no genera nada.
- **`nivelado`**: con `si`, la impresora nivela la cama antes de cada impresión. Con `no`, decide la impresora: con `.gcode.3mf` usa la opción de nivelado de su pantalla; con un `.gcode` normal probablemente no nivela.
- **`flujo`**: porcentaje de material en la primera capa de cada pieza. 100 deja el original. Súbelo a 110–115 si la base sale con huecos o se despega.

## Si la base no se pega bien

Los cortadores originales empiezan con una **primera capa muy fina, de 0,1 mm**. Sobre la placa texturada de la A1 mini eso deja poco margen. Por orden:

1. Deja `nivelado = si`. Es el valor por defecto.
2. Limpia la placa con agua y jabón (o alcohol isopropílico). La grasa de los dedos es la causa más habitual de mala adherencia.
3. Sube `flujo` en `[primera_capa]` a 110 y, si no basta, a 115.

## Si el dibujo interior se parte

En los cortadores con líneas interiores finas, la unión puede quedar débil donde el extrusor retrae o vuelve a empezar. Convierte esa pieza con el segundo bloque de retracción, que retrae menos y añade algo de material al recuperar:

```
python convert.py "gcode-samples/Sergi#45.gcode" "salida/Sergi#45_A1mini.gcode.3mf" --retraccion 2
```

Si aún se parte, sube `extra` en `[retraccion2]` a 0.05. Si salen bultos, bájalo; si salen hilos, sube `longitud`.

## Mensajes de error habituales

| Mensaje | Causa |
|---|---|
| `No encuentro los marcadores de Cookie Cutters Slicer` | El archivo no viene de Cookie Cutters Slicer, o tiene otro formato. |
| `La impresión mide ... y no cabe en la cama` | La pieza o el conjunto de piezas es más grande que la A1 mini. |
| `Error en a1mini.ini: ...` | Falta un valor en el `.ini` o no es válido. |
| `Riesgo de choque: al imprimir la pieza N ...` | Las piezas están demasiado juntas para el cabezal de la A1 mini. Sepáralas más en Cookie Cutters. |
| `No puedo abrir la plantilla ...` | Falta `plantilla_a1mini.gcode.3mf`. Ver *Preparar la plantilla*. |
| `La plantilla ... no está laminada para una A1 mini` / `debe tener una sola placa y un solo filamento` | Vuelve a exportar la plantilla siguiendo los pasos. |

## Antes de imprimir

- Con varias piezas, el conversor ya comprueba los choques del cabezal (ver `[cabezal]`), pero en la primera impresión de este tipo vigila el inicio de la segunda pieza.
- Se supone la **placa PEI texturada**, que es la que trae la A1 mini. Si usas la lisa, borra la línea `G29.1 Z-0.02` de [`a1mini_start.gcode`](a1mini_start.gcode).
- El tiempo restante que muestra la impresora es una estimación del conversor. Puede desviarse algo del real.

## Archivos del proyecto

| Archivo | Para qué sirve |
|---|---|
| `convert.py` | El conversor. |
| `a1mini.ini` | Configuración de la A1 mini: cama, retracción y primera capa. |
| `a1mini_start.gcode` / `a1mini_end.gcode` | Inicio y final de la A1 mini (del perfil de Bambu Studio, preparados para PLA). Los valores entre llaves `{...}` los rellena el conversor. |
| `plantilla_a1mini.gcode.3mf` | Plantilla exportada de Bambu Studio para generar `.gcode.3mf`. La creas tú (ver arriba). |
| `test_convert.py` | Comprobación rápida: `python test_convert.py` debe mostrar `ok`. |
| `gcode-samples/` | Archivos originales de ejemplo. |
| `salida/` | Archivos convertidos. |
