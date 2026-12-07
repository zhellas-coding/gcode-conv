"""python test_convert.py  — comprobación mínima del conversor."""
import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path

import app
import convert as conv
from convert import convert, convert_file, load_config, pack_3mf

SRC = """\
M104 S180
M190 S60
G28
M109 S235
G1 X0 Y0 E12.5
; *** Main G-Code ***
G92 E0
G1 Z0.1 F3000
G1 X80 Y80 E1.0 F1470
G1 X100 Y120 E3.5
G1 E2.0874 F2400
G1 Z0.2 F3000
G1 X95 Y100 F9000
G1 E3.5189 F3600
G1 X90 Y90 E1.0189
G1 X85 Y85 E1.5
M104 S215
G91
G0 F3000 Z5
G90
G1 X95 Y95 Z0.0 F9000.0
G92 E0
G1 E6.0 F3600.0
G1 Z13.8
; *** End of main G-Code ***
M104 S0
"""

BASE = dict(load_config(), longitud=0.8, velocidad=30, velocidad_recuperacion=30, extra=0, flujo=100, nivelado=True,
            delante=20, detras=75, izquierda=30, derecha=30, altura=5, holgura=3)
out, secs = convert(SRC, slot=2, cfg=BASE)
body = out[out.index('cuerpo original'):out.rindex('Bambu Lab A1 mini 0.4 machine')]
assert 'G28\n' not in body and 'E12.5' not in out          # start de la Genius fuera
assert 'G1 X80 Y70 E1 F1470' in body                       # centrado: dx=0, dy=-10
assert 'G1 X100 Y110 E2.5' in body                         # E relativa
assert 'G1 E-0.8 F1800\n' in body                          # retracción de a1mini.ini (1.4126 -> 0.8 @30mm/s)
assert 'G1 E0.8189 F1800\n' in body                        # recuperación + extra original de 0.0189
assert 'G1 X90 Y80 E-2.5' in body                          # retracción con desplazamiento intacta
assert 'G1 E6 F180\n' in body                              # purga sin retracción previa: misma E, más lenta
assert 'G0 F3000 Z5' in body and 'M104 S215' in body       # G91 y temperaturas intactos
assert '\nG90\nM83 ; convert.py' in body                   # G90 vuelve la E a absoluta en Bambu: se repone M83
h = body.index('G1 X95 Y85 F9000.0 ; convert.py: horizontal y luego vertical')  # bajada diagonal dividida
assert h < body.index('\nG1 Z0.3\n') < body.index('G1 E6')        # y sin bajar a Z0: purga a 0,3 mm
assert '\nG1 Z0\n' not in body
assert 'M620 S2A' in out and 'M190 S60' in out and 'M109 S235' in out
assert '\nM1002 set_flag g29_before_print_flag=1' in out   # nivelado forzado por defecto
assert '{' not in out
assert 'BambuStudio' not in out  # Bambu Studio lo toma como G-code propio y exige su bloque de config
# marcas de tipo como Bambu Studio: inicio y fin "Custom", pieza como pared
assert out.index('; FEATURE: Custom') < out.index('M620 S2A') < out.index('; FEATURE: Outer wall') \
    < out.index('G1 X80 Y70') < out.rindex('; FEATURE: Custom') < out.index('; MACHINE_END_GCODE_START') \
    < out.index('M620 S255')
# progreso: dos capas, M73 al principio y al final, cabecera con el total
assert body.index('M73 L1') < body.index('G1 X80 Y70') and 'M73 L2\nM991 S0 P1' in body
assert 'M73 P0 R' in body and body.count('M73 P100') == 1 and 'M73 P100 R0\n; FEATURE: Custom' in out and secs > 0
assert '; total layer number: 2' in out

cfg = dict(BASE, longitud=0.5, velocidad=25, velocidad_recuperacion=20, flujo=110, nivelado=False)
out, _ = convert(SRC, cfg=cfg)
assert 'G1 E-0.5 F1500\n' in out and 'G1 E0.5189 F1200\n' in out
assert 'G1 X80 Y70 E1.1 F1470' in out                      # flujo 110% solo en la primera capa
assert 'G1 X100 Y110 E2.75' in out and 'G1 X90 Y80 E-2.5' in out and 'G1 X85 Y75 E0.4811' in out
assert ';M1002 set_flag g29_before_print_flag=1' in out

# bloques de retracción: 1 por defecto, otro a elegir, y error claro si no existe
out2, _ = convert(SRC, cfg=dict(BASE, longitud=0.4, extra=0.03))
assert 'G1 E-0.4 F1800\n' in out2 and 'G1 E0.4489 F1800\n' in out2   # 0.4 + 0.0189 original + 0.03
assert 'G1 E6 F180\n' in out2                              # el extra no toca la purga de inicio de pieza
assert load_config() == load_config(retraccion=1) != load_config(retraccion=2)
try:
    load_config(retraccion=99)
    raise AssertionError('aceptó un bloque de retracción inexistente')
except SystemExit as e:
    assert 'retraccion99' in str(e), e

# choques en impresión pieza a pieza: pieza 1 en X50-60 Y50-60 de 10 mm de alto, pieza 2 a la derecha
def two_pieces(x, y=50):
    return f"""M104 S180\nM190 S60\nM109 S235
; *** Main G-Code ***\nG92 E0\nG1 Z0.1\nG1 X50 Y50 E1\nG1 X60 Y60 E2\nG1 X50 Y50 Z10 E3
; *** End of main G-Code ***\nG0 Z18\nG0 X{x} Y{y}
; *** Main G-Code ***\nG92 E0\nG1 X{x} Y{y} Z0.1\nG1 X{x + 10} Y{y + 10} E1
; *** End of main G-Code ***\n"""

convert(two_pieces(100), cfg=BASE)                 # 40 mm de hueco > 30 + 3 a la izquierda del cabezal
convert(two_pieces(55, 140), cfg=BASE)             # detrás: el cabezal solo asoma 20 + 3 hacia delante
for x, y in ((85, 50), (55, 75)):                  # 25 mm a la izquierda / 15 mm delante: choca
    try:
        convert(two_pieces(x, y), cfg=BASE)
        raise AssertionError(f'no detectó el choque en X{x} Y{y}')
    except SystemExit as e:
        assert 'pieza 2' in str(e) and 'pieza 1' in str(e), e
convert(two_pieces(85), cfg=dict(BASE, altura=14))  # cabezal más alto que pieza + holgura: no choca
# bajada en diagonal que empieza encima de la pieza 1: sin dividirla en horizontal + vertical chocaría
convert(two_pieces(100).replace('G0 X100 Y50\n', 'G0 X55 Y55\n').replace('G1 X100 Y50 Z0.1', 'G1 X100 Y50 Z0.1 F9000'),
        cfg=BASE)

# empaquetado .gcode.3mf con una plantilla mínima de A1 mini
with tempfile.TemporaryDirectory() as tmp:
    tpl, dest = Path(tmp, 'tpl.gcode.3mf'), Path(tmp, 'out.gcode.3mf')
    with zipfile.ZipFile(tpl, 'w') as z:
        z.writestr('Metadata/plate_1.gcode', '; HEADER_BLOCK_START\n; BambuStudio 02.07.01.62\n'
                   '; model printing time: 1m; total estimated time: 2m\n; total layer number: 9\n'
                   '; filament: 1\n; HEADER_BLOCK_END\n\n; CONFIG_BLOCK_START\n; layer_height = 0.2\n'
                   '; CONFIG_BLOCK_END\n\n; EXECUTABLE_BLOCK_START\nG1 X0\n; EXECUTABLE_BLOCK_END\n')
        z.writestr('Metadata/plate_1.gcode.md5', 'ABC')
        z.writestr('Metadata/slice_info.config', '<config><plate><metadata key="printer_model_id" value="N1"/>'
                   '<metadata key="prediction" value="1"/><filament id="1" type="PLA"/></plate></config>')
        z.writestr('Metadata/plate_1.png', b'png')
    pack_3mf(out, tpl, dest, 754, 'N1')
    with zipfile.ZipFile(dest) as z:
        g = z.read('Metadata/plate_1.gcode').decode()
        # cabecera y configuración de la plantilla, con nuestros valores; después nuestro G-code
        assert g.startswith('; HEADER_BLOCK_START\n; BambuStudio 02.07.01.62\n; model printing time: 0h')
        assert '; total layer number: 2\n; filament: 1\n' in g and '; layer_height = 0.2\n; CONFIG_BLOCK_END' in g
        assert '; max_z_height: 13.8\n' not in g  # la plantilla no la tenía: no se inventa
        assert g.endswith(out[out.index('; HEADER_BLOCK_END\n') + 19:] + '; EXECUTABLE_BLOCK_END\n')
        assert '; EXECUTABLE_BLOCK_START\n' in g and 'G1 X0\n' not in g
        assert z.read('Metadata/plate_1.gcode.md5').decode() == hashlib.md5(g.encode()).hexdigest().upper()
        assert 'value="754"' in z.read('Metadata/slice_info.config').decode()
        assert z.read('Metadata/plate_1.png') == b'png'

# impresoras en carpetas propias, con "%" y BOM en el .ini
with tempfile.TemporaryDirectory() as tmp:
    original, conv.IMPRESORAS = conv.IMPRESORAS, Path(tmp)
    try:
        shutil.copytree(original / 'a1mini', Path(tmp, 'otra'))
        ini = Path(tmp, 'otra', 'impresora.ini')
        t = ini.read_text(encoding='utf-8').replace('nombre = Bambu Lab A1 mini', 'nombre = Otra') \
            .replace('descripcion = Configuración estándar', 'descripcion = Flujo 100%')
        ini.write_text(t, encoding='utf-8-sig')
        cfg = load_config('otra')
        assert cfg['nombre'] == 'Otra' and cfg['retracciones'][1] == 'Flujo 100%' and cfg['start'].parent == ini.parent
        Path(tmp, 'rota').mkdir()
        Path(tmp, 'rota', 'impresora.ini').write_text('sin secciones')
        otra, rota = app.Api().inicio()['impresoras']  # una impresora mal configurada no impide usar las demás
        assert 'error' not in otra and 'Error en' in rota['error']
    finally:
        conv.IMPRESORAS = original

# nombre de salida
assert app.validar_nombre('Sergi#45_A1mini.gcode.3mf', '3mf') is None
for malo in ('', '.3mf', 'a.gcode', 'a/b.3mf', '..\\a.3mf', 'a:b.3mf', 'a?.3mf', 'CON.3mf'):
    assert app.validar_nombre(malo, '3mf'), malo

# convertir desde la interfaz: pide permiso para reemplazar y, si falla, conserva lo que había
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp, 'a.gcode').write_text(SRC, encoding='utf-8')
    Path(tmp, 'grande.gcode').write_text(SRC.replace('X100 Y120', 'X500 Y120'), encoding='utf-8')
    api, dest = app.Api(), Path(tmp, 'a.3mf')
    assert 'minutos' in api.convertir('a1mini', '1', tmp, 'a.gcode', tmp, 'a.3mf', False)
    antes = dest.read_bytes()
    assert api.convertir('a1mini', '1', tmp, 'a.gcode', tmp, 'a.3mf', False) == {'existe': True}
    assert 'no cabe' in api.convertir('a1mini', '1', tmp, 'grande.gcode', tmp, 'a.3mf', True)['error']
    try:
        convert_file(Path(tmp, 'a.gcode'), dest, load_config(), plantilla=Path(tmp, 'a.gcode'))  # falla al empaquetar
        raise AssertionError('aceptó una plantilla no válida')
    except SystemExit:
        pass
    assert dest.read_bytes() == antes and api.listar(tmp) == ['a.gcode', 'grande.gcode']
    assert sorted(p.name for p in Path(tmp).iterdir()) == ['a.3mf', 'a.gcode', 'grande.gcode']

# vista 3D: solo lo extruido, centrado como al convertir
tramos, piezas = app.recorrido(SRC, BASE)
assert piezas == 1 and len(tramos) == 3 * 6 and [round(v, 1) for v in tramos[6:12]] == [80, 70, .1, 100, 110, .1]
print('ok')
