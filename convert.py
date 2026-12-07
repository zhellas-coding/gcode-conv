"""Convierte G-code de Cookie Cutters Slicer (Artillery Genius) a Bambu Lab A1 mini.

Uso: python convert.py entrada.gcode salida.gcode.3mf [--plantilla P.gcode.3mf]
     python convert.py entrada.gcode salida.gcode [--slot N]

  salida .gcode.3mf  recomendado: usa el AMS (el hueco se elige en la pantalla de
                     la impresora). Necesita una plantilla exportada de Bambu Studio
                     (por defecto, la indicada en impresora.ini).
  salida .gcode      G-code normal; la impresora pide cargar el filamento a mano.
  --slot N           solo para .gcode: hueco del AMS lite (0-3), por defecto 0.
  --retraccion N     usa el bloque [retraccionN] de impresora.ini, por defecto 1.
  --impresora X      usa la carpeta impresoras/X, por defecto a1mini.

Sustituye el inicio/fin de la Genius por los de la A1 mini, centra la pieza en la
cama, pasa la extrusión a relativa (M83), que es lo que usa Bambu, aplica la
retracción y los ajustes de primera capa de impresora.ini y añade el progreso (M73)
para la pantalla. El resto del cuerpo (capas, temperaturas, ventilador y
velocidades) se conserva tal cual.
"""
import argparse
import configparser
import hashlib
import math
import os
import re
import sys
import zipfile
from pathlib import Path

# en el .exe, impresoras/ está junto al ejecutable para poder editarla
IMPRESORAS = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent / 'impresoras'
WORD = re.compile(r'([XYE])(-?\d*\.?\d+)')
PRIME_Z = 0.3  # altura mínima al bajar a cada pieza: Cookie Cutters baja a Z0 y purga con el nozzle contra la cama
PRIME_F = 180  # mm/min máx. de la purga de cada pieza: la original (6 mm a 60 mm/s) es para bowden y en directo patina


def load_config(impresora='a1mini', retraccion=1):
    path = IMPRESORAS / impresora / 'impresora.ini'
    cp = configparser.ConfigParser(inline_comment_prefixes=(';',), interpolation=None)
    cp.BOOLEAN_STATES = {'si': True, 'sí': True, 'no': False}
    try:
        if not cp.read(path, encoding='utf-8-sig'):
            raise SystemExit(f'No encuentro el archivo de configuración {path}')
        cfg = {k: cp.getfloat(s, k) for s, keys in (
            ('cama', ('ancho', 'fondo', 'alto', 'margen')),
            (f'retraccion{retraccion}', ('longitud', 'velocidad', 'velocidad_recuperacion', 'extra')),
            ('cabezal', ('delante', 'detras', 'izquierda', 'derecha', 'altura', 'holgura')),
            ('primera_capa', ('flujo',))) for k in keys}
        cfg['nivelado'] = cp.getboolean('primera_capa', 'nivelado')
        for s, keys in (('general', ('nombre', 'start', 'end', 'plantilla', 'modelo')),
                        ('salida', ('patron_nombre', 'extension'))):
            cfg.update({k: cp.get(s, k) for k in keys})
        for k in ('start', 'end', 'plantilla'):
            cfg[k] = path.parent / cfg[k]
        nums = sorted(int(m.group(1)) for m in (re.fullmatch(r'retraccion(\d+)', s) for s in cp.sections()) if m)
        cfg['retracciones'] = {n: cp.get(f'retraccion{n}', 'descripcion', fallback='') or f'Retracción {n}'
                               for n in nums}
    except (configparser.Error, ValueError) as e:
        raise SystemExit(f'Error en {path}: {e}')
    if cfg['longitud'] < 0 or cfg['extra'] < 0 or cfg['velocidad'] <= 0 or cfg['velocidad_recuperacion'] <= 0:
        raise SystemExit(f'Error en {path}: la retracción y el extra deben ser >= 0 y las velocidades > 0')
    if cfg['extension'] not in ('3mf', 'gcode'):
        raise SystemExit(f'Error en {path}: la extensión de salida debe ser 3mf o gcode')
    if any(cfg[k] < 0 for k in ('delante', 'detras', 'izquierda', 'derecha', 'altura', 'holgura')):
        raise SystemExit(f'Error en {path}: las medidas del cabezal no pueden ser negativas')
    if not 50 <= cfg['flujo'] <= 200:
        raise SystemExit(f'Error en {path}: el flujo de primera capa debe estar entre 50 y 200 (%)')
    return cfg


def fmt(v, nd=3):
    s = f'{v:.{nd}f}'
    s = s.rstrip('0').rstrip('.') if '.' in s else s
    return '0' if s in ('', '-0') else s


def split_body(lines):
    """Devuelve (inicio, fin) del cuerpo: sin el start/end G-code de la Genius."""
    starts = [i for i, l in enumerate(lines) if l.startswith('; End of custom start GCode')]
    if not starts:
        starts = [i for i, l in enumerate(lines) if l.startswith('; *** Main G-Code ***')]
    ends = [i for i, l in enumerate(lines) if l.startswith('; *** End of main G-Code ***')]
    if not starts or not ends:
        raise SystemExit('No encuentro los marcadores de Cookie Cutters Slicer ("*** Main G-Code ***").')
    return starts[0], ends[-1] + 1


def scan(lines, body_start, body_end):
    """Temperaturas iniciales (las últimas fijadas antes de la primera extrusión) y bbox/Zmax del cuerpo."""
    nozzle = bed = None
    printing = False
    x0 = y0 = float('inf')
    x1 = y1 = zmax = float('-inf')
    for i, l in enumerate(lines):
        code = l.split(';')[0].split()
        if not code:
            continue
        if i >= body_start and code[0] == 'G1' and any(w[0] == 'E' for w in code[1:]) \
                and any(w[0] in 'XY' for w in code[1:]):
            printing = True
        if not printing and code[0] in ('M104', 'M109', 'M140', 'M190'):
            s = next((float(w[1:]) for w in code[1:] if w[0] == 'S'), 0)
            if s > 0:
                if code[0] in ('M104', 'M109'):
                    nozzle = s
                else:
                    bed = s
        if body_start <= i < body_end and code[0] in ('G0', 'G1'):
            w = {c[0]: float(c[1:]) for c in code[1:] if c[0] in 'XYZE'}
            if 'Z' in w:
                zmax = max(zmax, w['Z'])
            if 'E' in w and ('X' in w or 'Y' in w):
                if 'X' in w:
                    x0, x1 = min(x0, w['X']), max(x1, w['X'])
                if 'Y' in w:
                    y0, y1 = min(y0, w['Y']), max(y1, w['Y'])
    if nozzle is None or bed is None or x0 == float('inf'):
        raise SystemExit('No he podido deducir temperaturas o el área impresa del archivo.')
    return nozzle, bed, (x0, y0, x1, y1), zmax


def transform(lines, dx, dy, cfg):
    """Desplaza X/Y en modo absoluto, convierte E absoluta a relativa y aplica retracción y flujo de primera capa."""
    out, last_e, absolute = [], 0.0, True
    pending = 0.0  # mm retraídos por la última retracción original aún sin recuperar
    z, z1 = 0.0, None  # Z actual y Z de la primera capa (cada pieza secuencial vuelve a ella)
    for l in lines:
        code, sep, comment = l.partition(';')
        words = code.split()
        if not words:
            out.append(l)
            continue
        cmd = words[0]
        if cmd in ('M82', 'M83'):
            raise SystemExit(f'Cambio de modo de extrusión inesperado en el cuerpo: {l.strip()}')
        if cmd == 'G90':
            absolute = True
            # en el firmware de Bambu G90 también vuelve la E a absoluta, y nuestra E es relativa
            out += [l, 'M83 ; convert.py: E relativa tras G90']
            continue
        elif cmd == 'G91':
            absolute = False
        elif cmd == 'G92':
            last_e = next((float(w[1:]) for w in words[1:] if w[0] == 'E'), last_e)
        elif cmd in ('G0', 'G1') and absolute and {w[0] for w in words[1:]} in ({'E'}, {'E', 'F'}):
            # movimiento solo de E: retracción (negativo) o recuperación (positivo tras retraer)
            e = next(float(w[1:]) for w in words[1:] if w[0] == 'E')
            rel, last_e = e - last_e, e
            if rel < 0:
                pending = -rel
                code = f'{cmd} E{fmt(-cfg["longitud"], 5)} F{fmt(cfg["velocidad"] * 60, 0)}'
            elif pending:
                # conserva el extra de purga del original (recuperado - retraído) y suma el del .ini
                code = f'{cmd} E{fmt(rel - pending + cfg["longitud"] + cfg["extra"], 5)} F{fmt(cfg["velocidad_recuperacion"] * 60, 0)}'
                pending = 0.0
            else:
                f = min([float(w[1:]) for w in words[1:] if w[0] == 'F'] + [PRIME_F])
                code = f'{cmd} E{fmt(rel, 5)} F{fmt(f, 0)}'
        elif cmd in ('G0', 'G1'):
            axes = {w[0] for w in words[1:]}
            z_prev = z
            for w in words[1:]:
                if w[0] == 'Z':
                    z = float(w[1:]) if absolute else z + float(w[1:])
            extruding = 'E' in axes and axes & {'X', 'Y'}
            if extruding and z1 is None:
                z1 = z
            k = cfg['flujo'] / 100 if extruding and abs(z - z1) < 1e-6 else 1.0

            def sub(m):
                nonlocal last_e
                c, v = m.group(1), float(m.group(2))
                if c == 'E':
                    if not absolute:  # G91 también hace relativa la E
                        return m.group(0)
                    rel, last_e = v - last_e, v
                    return 'E' + fmt(rel * k, 5)
                if not absolute:
                    return m.group(0)
                return c + fmt(v + (dx if c == 'X' else dy))
            code = WORD.sub(sub, code)
            if absolute and 'E' not in axes and axes & {'X', 'Y'} and 'Z' in axes and z < z_prev:
                # bajada en diagonal hacia otra pieza: primero en horizontal a la altura actual y luego
                # en vertical, para no acercar el cabezal a las piezas ya impresas mientras baja;
                # sin bajar de PRIME_Z, para que la purga que sigue no se haga con el nozzle tocando la cama
                out.append(re.sub(r'\s*Z-?\d*\.?\d+', '', code).rstrip() + ' ; convert.py: horizontal y luego vertical')
                z = max(z, PRIME_Z)
                code = f'{cmd} Z{fmt(z)}'
        out.append(code + sep + comment)
    return out


def check_collisions(lines, cfg):
    """Impresión pieza a pieza: comprueba que el cabezal no pase sobre una pieza ya impresa.

    Mientras el cabezal está más bajo que una pieza anterior, su silueta (rectángulo de
    [cabezal] alrededor del nozzle, más la holgura) no puede solaparse con esa pieza.
    """
    pieces, segs, box = [], [], None  # box: x0, y0, x1, y1, zmax de lo extruido
    pos, absolute = (0.0, 0.0, 0.0), True
    for l in lines:
        if l.startswith('; *** End of main G-Code ***'):
            if box:
                pieces.append((box, segs))
            segs, box = [], None
            continue
        words = l.split(';')[0].split()
        if not words:
            continue
        if words[0] in ('G90', 'G91'):
            absolute = words[0] == 'G90'
        elif words[0] in ('G0', 'G1'):
            w = {c[0]: float(c[1:]) for c in words[1:] if c[0] in 'XYZE'}
            new = tuple(w.get(a, p) if absolute else p + w.get(a, 0) for a, p in zip('XYZ', pos))
            segs.append((pos, new))
            if w.get('E', 0) > 0 and ('X' in w or 'Y' in w):
                x, y, z = new
                box = (x, y, x, y, z) if box is None else \
                    (min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y), max(box[4], z))
            pos = new

    g = cfg['holgura']
    for k in range(1, len(pieces)):
        for j in range(k):
            bx0, by0, bx1, by1, bz = pieces[j][0]
            limit = bz + g - cfg['altura']  # con el nozzle por debajo, el cabezal queda más bajo que la pieza j
            for (x0, y0, z0), (x1, y1, z1) in pieces[k][1]:
                # subir en vertical nunca acerca el cabezal a nada (p. ej. al terminar la pieza anterior)
                if min(z0, z1) >= limit or (x0, y0) == (x1, y1) and z1 >= z0:
                    continue
                # parte del tramo que queda por debajo del límite
                t0, t1 = 0.0, 1.0
                if z0 != z1:
                    tc = (limit - z0) / (z1 - z0)
                    t0, t1 = (0.0, min(1.0, tc)) if z0 < limit else (max(0.0, tc), 1.0)
                xa, xb = sorted((x0 + (x1 - x0) * t0, x0 + (x1 - x0) * t1))
                ya, yb = sorted((y0 + (y1 - y0) * t0, y0 + (y1 - y0) * t1))
                if (xa - cfg['izquierda'] - g < bx1 and xb + cfg['derecha'] + g > bx0
                        and ya - cfg['delante'] - g < by1 and yb + cfg['detras'] + g > by0):
                    raise SystemExit(
                        f'Riesgo de choque: al imprimir la pieza {k + 1}, el cabezal pasaría por encima de la '
                        f'pieza {j + 1}, ya impresa (nozzle en X{fmt(x0 + (x1 - x0) * t0, 1)} '
                        f'Y{fmt(y0 + (y1 - y0) * t0, 1)} Z{fmt(z0 + (z1 - z0) * t0, 1)}).\n'
                        'Separa más las piezas en Cookie Cutters o revisa las medidas de [cabezal] en impresora.ini.')
    return len(pieces)


def add_progress(lines):
    """Añade M73 (progreso y minutos restantes) y marcas de capa para la pantalla de la impresora.

    Devuelve (líneas, segundos estimados, número de capas).
    """
    # shortcut: tiempo = distancia / velocidad, sin aceleraciones; si el restante se desvía mucho, modelarlas
    pos, f, absolute = {'X': 0.0, 'Y': 0.0, 'Z': 0.0}, 600.0, True
    times, layers, t, zl, hl = [], {}, 0.0, None, 0.0  # zl/hl: Z y altura de la última capa
    for i, l in enumerate(lines):
        times.append(t)
        words = l.split(';')[0].split()
        if not words:
            continue
        if words[0] in ('G90', 'G91'):
            absolute = words[0] == 'G90'
        elif words[0] in ('G0', 'G1'):
            w = {c[0]: float(c[1:]) for c in words[1:] if c[0] in 'XYZEF'}
            f = w.get('F', f)
            d2 = 0.0
            for a in 'XYZ':
                if a in w:
                    new = w[a] if absolute else pos[a] + w[a]
                    d2 += (new - pos[a]) ** 2
                    pos[a] = new
            t += (math.sqrt(d2) or abs(w.get('E', 0))) / f * 60
            # en espiral la Z sube en cada tramo: solo es capa nueva al subir una altura de capa
            # (o al bajar, cuando empieza otra pieza secuencial)
            if w.get('E', 0) > 0 and ('X' in w or 'Y' in w) and (
                    zl is None or pos['Z'] < zl - 1e-6 or pos['Z'] - zl >= hl - 1e-6 and pos['Z'] != zl):
                hl = pos['Z'] - zl if zl is not None and pos['Z'] > zl else 0.0
                zl = pos['Z']
                layers[i] = len(layers) + 1
    out, last_p = [], -1
    for i, l in enumerate(lines):
        if i in layers:
            out += [f'M73 L{layers[i]}', f'M991 S0 P{layers[i] - 1}']
        p = min(99, int(times[i] * 100 / t)) if t else 0
        if p != last_p:
            out.append(f'M73 P{p} R{math.ceil((t - times[i]) / 60)}')
            last_p = p
        out.append(l)
    return out + ['M73 P100 R0'], t, len(layers)


def convert(src_text, slot=0, cfg=None):
    """Devuelve (G-code para la A1 mini, segundos estimados de impresión)."""
    cfg = cfg or load_config()
    w, d, h, margin = cfg['ancho'], cfg['fondo'], cfg['alto'], cfg['margen']
    lines = src_text.splitlines()
    b0, b1 = split_body(lines)
    nozzle, bed, (x0, y0, x1, y1), zmax = scan(lines, b0, b1)
    dx, dy = w / 2 - (x0 + x1) / 2, d / 2 - (y0 + y1) / 2
    x0, x1, y0, y1 = x0 + dx, x1 + dx, y0 + dy, y1 + dy
    if x0 < margin or y0 < margin or x1 > w - margin or y1 > d - margin:
        raise SystemExit(f'La impresión mide {x1 - x0:.1f} x {y1 - y0:.1f} mm y no cabe en la cama de la {cfg["nombre"]} '
                         f'({w:.0f} x {d:.0f} mm, con {margin:.0f} mm de margen).')
    if zmax > h:
        raise SystemExit(f'La impresión mide {zmax:.1f} mm de alto y la {cfg["nombre"]} admite {h:.0f} mm.')

    zup = min(zmax + 100, h)
    vals = {
        'BED': fmt(bed, 0), 'SLOT': str(slot), 'NOZZLE': fmt(nozzle, 0),
        'NOZZLE_M20': fmt(nozzle - 20, 0), 'NOZZLE_M40': fmt(nozzle - 40, 0),
        'MINX': fmt(x0), 'MINY': fmt(y0), 'SIZEX': fmt(x1 - x0), 'SIZEY': fmt(y1 - y0),
        'ZEND': fmt(zmax + 0.4), 'CY': fmt((y0 + y1) / 2),
        'ZUP': fmt(zup), 'ZUP2': fmt(zmax + 98 if zmax + 100 < h else h),
        'G29FLAG': '' if cfg['nivelado'] else ';',
    }

    def fill(path):
        t = path.read_text(encoding='utf-8')
        for k, v in vals.items():
            t = t.replace('{' + k + '}', v)
        return t.splitlines()

    body = transform(lines[b0:b1], dx, dy, cfg)
    check_collisions(body, cfg)
    body, secs, nlayers = add_progress(body)
    hms = f'{int(secs // 3600)}h {int(secs % 3600 // 60)}m {int(secs % 60)}s'
    return '\n'.join(
        ['; HEADER_BLOCK_START', '; convert.py (gcode-conv)',
         f'; model printing time: {hms}; total estimated time: {hms}',
         f'; total layer number: {nlayers}', f'; max_z_height: {fmt(zmax)}', '; HEADER_BLOCK_END', '',
         # como Bambu Studio: inicio/fin "Custom" quedan fuera de su comprobación de límites de cama
         # (la purga se hace fuera de ella); sin esto desactiva "Imprimir placa"
         '; FEATURE: Custom']
        + fill(cfg['start'])
        + ['; MACHINE_START_GCODE_END',
           '; ===== convert.py: cuerpo original (Genius) desplazado '
           f'X{fmt(dx)} Y{fmt(dy)}, extrusión relativa, retracción {fmt(cfg["longitud"])} mm '
           f'a {fmt(cfg["velocidad"])}/{fmt(cfg["velocidad_recuperacion"])} mm/s, extra {fmt(cfg["extra"])} mm, '
           f'flujo 1ª capa {fmt(cfg["flujo"])}% =====',
           'M83', 'G92 E0', f'M190 S{fmt(bed, 0)}', f'M109 S{fmt(nozzle, 0)}', '; FEATURE: Outer wall']
        + body
        + ['; FEATURE: Custom', '; MACHINE_END_GCODE_START']
        + fill(cfg['end'])
    ) + '\n', secs


def pack_3mf(gcode, template, dest, secs, modelo):
    """Crea dest (.gcode.3mf) copiando la plantilla de Bambu Studio con nuestro G-code dentro."""
    try:
        zin = zipfile.ZipFile(template)
    except (OSError, zipfile.BadZipFile) as e:
        raise SystemExit(f'No puedo abrir la plantilla {template}: {e}\n'
                         'Expórtala desde Bambu Studio: lamina cualquier pieza para esta impresora con un solo '
                         'filamento PLA y usa "Exportar archivo de placa laminada" (ver README).')
    with zin:
        names = zin.namelist()
        si = zin.read('Metadata/slice_info.config').decode('utf-8') \
            if 'Metadata/slice_info.config' in names else ''
        if 'Metadata/plate_1.gcode' not in names or not si:
            raise SystemExit(f'{template} no es un .gcode.3mf laminado de Bambu Studio (falta plate_1.gcode).')
        if f'key="printer_model_id" value="{modelo}"' not in si:
            raise SystemExit(f'La plantilla {template} no está laminada para esta impresora (modelo {modelo}).')
        if any(re.match(r'Metadata/plate_\d+\.gcode$', n) and n != 'Metadata/plate_1.gcode' for n in names) \
                or si.count('<filament ') != 1:
            raise SystemExit(f'La plantilla {template} debe tener una sola placa y un solo filamento.')
        # Bambu Studio se cuelga al abrir un G-code sin su bloque de configuración:
        # se usan la cabecera y la configuración de la plantilla, con nuestros valores en la cabecera
        tpl = zin.read('Metadata/plate_1.gcode').decode('utf-8')
        m = re.search(r'; HEADER_BLOCK_START\n.*?; CONFIG_BLOCK_END\n', tpl, re.S)
        ours = re.search(r'; HEADER_BLOCK_START\n(.*?); HEADER_BLOCK_END\n', gcode, re.S)
        if not m or not ours:
            raise SystemExit(f'La plantilla {template} no tiene la cabecera y configuración de Bambu Studio.')
        head = m.group(0)
        for line in ours.group(1).splitlines():
            key = line.split(':')[0]
            if ':' in line:
                head = re.sub(rf'^{re.escape(key)}:.*$', lambda _: line, head, flags=re.M)
        gcode = head + '\n; EXECUTABLE_BLOCK_START\n' + gcode[ours.end():] + '; EXECUTABLE_BLOCK_END\n'
        data = gcode.encode('utf-8')
        md5 = hashlib.md5(data).hexdigest().upper()
        if 'Metadata/plate_1.gcode.md5' in names and zin.read('Metadata/plate_1.gcode.md5').strip().islower():
            md5 = md5.lower()  # mismo formato que la plantilla
        si = re.sub(r'(key="prediction" value=")[^"]*', rf'\g<1>{int(secs)}', si)
        with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                n = item.filename
                zout.writestr(item, data if n == 'Metadata/plate_1.gcode'
                              else md5 if n == 'Metadata/plate_1.gcode.md5'
                              else si if n == 'Metadata/slice_info.config'
                              else zin.read(n))
            if 'Metadata/plate_1.gcode.md5' not in names:
                zout.writestr('Metadata/plate_1.gcode.md5', md5)


def convert_file(src, dest, cfg, slot=0, plantilla=None):
    """Convierte src en dest (.gcode.3mf o .gcode según su extensión). Devuelve los segundos estimados."""
    src, dest = Path(src), Path(dest)
    if dest.resolve() == src.resolve():
        raise SystemExit('La salida no puede sobrescribir la entrada.')
    gcode, secs = convert(src.read_text(encoding='utf-8'), slot, cfg)
    tmp = dest.with_name(dest.name + '.tmp')  # si algo falla, no deja un archivo a medias ni pierde el anterior
    try:
        if dest.suffix.lower() == '.3mf':
            pack_3mf(gcode, plantilla or cfg['plantilla'], tmp, secs, cfg['modelo'])
        else:
            tmp.write_text(gcode, encoding='utf-8', newline='\n')
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return secs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entrada')
    ap.add_argument('salida')
    ap.add_argument('--slot', type=int, default=0, choices=range(4), help='solo .gcode: hueco del AMS lite (0-3)')
    ap.add_argument('--plantilla', type=Path,
                    help='solo .gcode.3mf: archivo laminado de Bambu Studio usado como plantilla')
    ap.add_argument('--impresora', default='a1mini', help='carpeta de impresoras/ (por defecto a1mini)')
    ap.add_argument('--retraccion', type=int, default=1, metavar='N',
                    help='bloque [retraccionN] de impresora.ini (por defecto 1)')
    a = ap.parse_args()
    if a.salida.lower().endswith('.3mf') and a.slot:
        raise SystemExit('Con .gcode.3mf el hueco del AMS se elige en la pantalla de la impresora: quita --slot.')
    secs = convert_file(a.entrada, a.salida, load_config(a.impresora, a.retraccion), a.slot, a.plantilla)
    print(f'OK -> {a.salida}  (impresión estimada: {int(secs // 60)} min, sin contar la preparación)')


if __name__ == '__main__':
    main()
