"""Interfaz gráfica de convert.py. Ver specs/001-interfaz-grafica.md.

Uso: python app.py
"""
import base64
import functools
import json
import mimetypes
import os
from array import array
from pathlib import Path

import convert

AJUSTES = Path(os.environ.get('APPDATA', Path.home())) / 'gcode-conv' / 'ajustes.json'


def leer_ajustes():
    try:
        d = json.loads(AJUSTES.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar_ajuste(clave, valor):
    AJUSTES.parent.mkdir(parents=True, exist_ok=True)
    AJUSTES.write_text(json.dumps({**leer_ajustes(), clave: valor}, ensure_ascii=False), encoding='utf-8')


def validar_nombre(nombre, extension):
    """Mensaje de error si nombre no sirve como archivo de salida, o None."""
    if not nombre.lower().endswith('.' + extension):
        return f'El nombre debe terminar en .{extension}'
    if not nombre[:-len(extension) - 1].strip():
        return 'Escribe un nombre.'
    if any(c in nombre for c in '/\\:') or os.path.isreserved(nombre):
        return 'El nombre no es válido en Windows. No puede llevar \\ / : * ? " < > |'
    return None


def recorrido(texto, cfg):
    """Tramos extruidos, colocados en la cama como al convertir: x0, y0, z0, x1, y1, z1 por tramo."""
    lines = texto.splitlines()
    b0, b1 = convert.split_body(lines)
    _, _, (x0, y0, x1, y1), _ = convert.scan(lines, b0, b1)
    dx, dy = cfg['ancho'] / 2 - (x0 + x1) / 2, cfg['fondo'] / 2 - (y0 + y1) / 2
    tramos, pos, absoluto = array('f'), {'X': 0.0, 'Y': 0.0, 'Z': 0.0, 'E': 0.0}, True
    for l in lines[b0:b1]:
        words = l.split(';')[0].split()
        if not words:
            continue
        if words[0] in ('G90', 'G91'):
            absoluto = words[0] == 'G90'
        elif words[0] in ('G0', 'G1', 'G92'):
            w = {c[0]: float(c[1:]) for c in words[1:] if c[0] in 'XYZE'}
            nueva = dict(pos)
            for k, v in w.items():
                nueva[k] = v if absoluto or words[0] == 'G92' else pos[k] + v
            if words[0] != 'G92' and nueva['E'] > pos['E'] and ('X' in w or 'Y' in w):
                tramos.extend((pos['X'] + dx, pos['Y'] + dy, pos['Z'], nueva['X'] + dx, nueva['Y'] + dy, nueva['Z']))
            pos = nueva
    if not tramos:
        raise SystemExit('El archivo no contiene nada que dibujar.')
    piezas = sum(l.startswith('; *** End of main G-Code ***') for l in lines)
    return tramos, piezas


def seguro(f):
    """Devuelve los fallos a la página como {'error': mensaje}; convert.py avisa de los suyos con SystemExit."""
    @functools.wraps(f)
    def g(*args):
        try:
            return f(*args)
        except UnicodeDecodeError:
            return {'error': 'El archivo no es un G-code de texto válido.'}
        except (Exception, SystemExit) as e:
            return {'error': str(e) or repr(e)}
    return g


class Api:
    """Funciones que llama web/app.js."""
    _ventana = None

    @seguro
    def inicio(self):
        impresoras = []
        for ini in sorted(convert.IMPRESORAS.glob('*/impresora.ini')):
            imp = {'id': ini.parent.name, 'nombre': ini.parent.name}
            try:
                cfg = convert.load_config(ini.parent.name)
                imp.update(nombre=cfg['nombre'], patron=cfg['patron_nombre'], extension=cfg['extension'],
                           cama=[cfg['ancho'], cfg['fondo']], retracciones=list(cfg['retracciones'].items()))
            except SystemExit as e:
                imp['error'] = str(e)
            impresoras.append(imp)
        if not impresoras:
            return {'error': f'No hay ninguna impresora en {convert.IMPRESORAS}'}
        return {'impresoras': impresoras, 'ajustes': leer_ajustes()}

    @seguro
    def guardar_impresora(self, impresora):
        guardar_ajuste('impresora', impresora)

    @seguro
    def elegir_carpeta(self, cual, actual):
        """cual: 'origen' o 'destino'. Devuelve la carpeta elegida, o None si se cancela."""
        import webview
        r = self._ventana.create_file_dialog(webview.FileDialog.FOLDER,
                                             directory=actual if actual and os.path.isdir(actual) else '')
        if not r:
            return None
        guardar_ajuste(cual, r[0])
        return r[0]

    @seguro
    def existe_carpeta(self, carpeta):
        return os.path.isdir(carpeta)

    @seguro
    def listar(self, origen):
        if not os.path.isdir(origen):
            return {'error': f'No encuentro la carpeta de origen {origen}. Elige otra.'}
        return sorted((p.name for p in Path(origen).iterdir() if p.suffix.lower() == '.gcode' and p.is_file()),
                      key=str.lower)

    @seguro
    def vista(self, impresora, origen, archivo):
        tramos, piezas = recorrido(Path(origen, archivo).read_text(encoding='utf-8'), convert.load_config(impresora))
        return {'tramos': base64.b64encode(tramos.tobytes()).decode(), 'piezas': piezas}

    @seguro
    def convertir(self, impresora, retraccion, origen, archivo, destino, nombre, reemplazar):
        cfg = convert.load_config(impresora, int(retraccion))
        error = validar_nombre(nombre, cfg['extension'])
        if error:
            return {'error': error}
        if not os.path.isdir(destino):
            return {'error': f'No encuentro la carpeta de destino {destino}. Elige otra.'}
        dest = Path(destino, nombre)
        if dest.exists() and not reemplazar:
            return {'existe': True}
        return {'minutos': int(convert.convert_file(Path(origen, archivo), dest, cfg) // 60)}


def main():
    import webview
    # en algunos equipos el registro de Windows da otro tipo a .js y Edge no cargaría los módulos
    mimetypes.add_type('text/javascript', '.js')
    api = Api()
    api._ventana = webview.create_window('Conversor de G-code', 'web/index.html', js_api=api,
                                         width=1150, height=780, min_size=(800, 560))

    def comprobar_webview2():
        if webview.renderer != 'edgechromium':
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, 'Falta Microsoft Edge WebView2 Runtime. Instálalo desde la web de '
                                             'Microsoft y vuelve a abrir el programa.', 'Conversor de G-code', 0x10)
            api._ventana.destroy()
    webview.start(comprobar_webview2)


if __name__ == '__main__':
    main()
