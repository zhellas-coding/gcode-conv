const $ = id => document.getElementById(id);
let api, impresoras = [], archivos = [], origen = '', destino = '', archivo = '';
let turno = 0;  // descarta las vistas que llegan tarde, cuando ya se ha elegido otro archivo
let reemplazar = false, ocupado = false;

const impresora = () => impresoras.find(i => i.id === $('impresora').value);

function estado(texto, error = false) {
  $('estado').textContent = texto;
  $('estado').classList.toggle('error', error);
}

function actualizarBoton() {
  const imp = impresora();
  $('convertir').disabled = !(imp && !imp.error && archivo && destino);
}

function pintarCarpetas() {
  for (const [id, ruta] of [['origen', origen], ['destino', destino]]) {
    $(id).textContent = ruta || 'Sin elegir';
    $(id).title = ruta;
  }
  actualizarBoton();
}

function pintarLista() {
  const filtro = $('buscar').value.trim().toLowerCase();
  const visibles = archivos.filter(a => a.toLowerCase().includes(filtro));
  $('archivos').replaceChildren(...visibles.map(a => new Option(a, a, false, a === archivo)));
  if (!visibles.includes(archivo)) elegirArchivo('');  // no convertir un archivo que no se ve
}

async function refrescar() {
  if (!origen) return;
  const pedido = origen;
  const r = await api.listar(origen);
  if (pedido !== origen) return;
  const nuevos = r.error ? [] : r;
  if (r.error) estado(r.error, true);
  if (JSON.stringify(nuevos) === JSON.stringify(archivos)) return;
  archivos = nuevos;
  pintarLista();
}

function elegirArchivo(nombre) {
  if (nombre === archivo) return;
  archivo = nombre;
  actualizarBoton();
  if (nombre) estado('');
  dibujar();
}

function elegirImpresora() {
  const imp = impresora();
  $('retraccion').replaceChildren(...(imp.retracciones || []).map(([n, d]) => new Option(`${n} · ${d}`, n)));
  $('retraccion').value = '1';
  estado(imp.error || '', !!imp.error);
  actualizarBoton();
  dibujar();
}

async function cambiarCarpeta(cual) {
  const r = await api.elegir_carpeta(cual, cual === 'origen' ? origen : destino);
  if (!r) return;
  if (r.error) return estado(r.error, true);
  estado('');
  if (cual === 'origen') {
    origen = r;
    archivos = [];
    $('buscar').value = '';
    pintarLista();
    await refrescar();
  } else {
    destino = r;
  }
  pintarCarpetas();
}

// --- vista 3D ---

let visor;  // se crea al dibujar la primera pieza: si no hay 3D, el resto de la aplicación funciona

async function crearVisor() {
  const THREE = await import('three');
  const { OrbitControls } = await import('./three/OrbitControls.js');
  const caja = $('vista');
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(devicePixelRatio);
  caja.append(renderer.domElement);
  const escena = new THREE.Scene();
  const camara = new THREE.PerspectiveCamera(40, 1, 1, 5000);
  camara.up.set(0, 0, 1);
  const controles = new OrbitControls(camara, renderer.domElement);
  const render = () => renderer.render(escena, camara);
  controles.addEventListener('change', render);
  new ResizeObserver(() => {
    if (!caja.clientWidth || !caja.clientHeight) return;
    renderer.setSize(caja.clientWidth, caja.clientHeight);
    camara.aspect = caja.clientWidth / caja.clientHeight;
    camara.updateProjectionMatrix();
    render();
  }).observe(caja);

  let grupo;
  function limpiar() {
    if (!grupo) return;
    escena.remove(grupo);
    grupo.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); });
    grupo = null;
    render();
  }
  function mostrar(tramos, [ancho, fondo], min, max) {
    limpiar();
    grupo = new THREE.Group();
    const borde = [0, 0, 0, ancho, 0, 0, ancho, fondo, 0, 0, fondo, 0, 0, 0, 0];
    const cama = [];
    for (let x = 0; x <= ancho; x += 10) cama.push(x, 0, 0, x, fondo, 0);
    for (let y = 0; y <= fondo; y += 10) cama.push(0, y, 0, ancho, y, 0);
    const linea = (Tipo, puntos, color) => grupo.add(new Tipo(
      new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(puntos, 3)),
      new THREE.LineBasicMaterial({ color })));
    linea(THREE.LineSegments, cama, 0xcdd3da);
    linea(THREE.Line, borde, 0x66717e);

    // azul abajo, naranja arriba; el cambio se concentra en lo alto, donde acaban los dibujos interiores
    const abajo = new THREE.Color(0x12406b), medio = new THREE.Color(0x1d9a8a), arriba = new THREE.Color(0xe4570f);
    const colores = new Float32Array(tramos.length), c = new THREE.Color();
    for (let i = 0; i < tramos.length; i += 3) {
      const t = tramos[i + 2] / max[2];
      if (t < .9) c.lerpColors(abajo, medio, t / .9);
      else c.lerpColors(medio, arriba, Math.min(1, (t - .9) / .05));
      c.toArray(colores, i);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(tramos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(colores, 3));
    grupo.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ vertexColors: true })));
    escena.add(grupo);

    const cx = (min[0] + max[0]) / 2, cy = (min[1] + max[1]) / 2;
    const d = Math.max(max[0] - min[0], max[1] - min[1], 60) * 1.5;
    controles.target.set(cx, cy, 0);
    camara.position.set(cx, cy - d * .75, d);
    controles.update();
    render();
  }
  return { mostrar, limpiar };
}

async function dibujar() {
  const mio = ++turno, imp = impresora();
  visor?.then(v => { if (mio === turno) v.limpiar(); }, () => {});
  $('medidas').textContent = '';
  $('vista-texto').textContent = archivo ? 'Cargando...' : 'Elige un archivo para ver la pieza.';
  if (!archivo || !imp || imp.error) {
    if (imp?.error) $('vista-texto').textContent = '';
    return;
  }
  try {
    const r = await api.vista(imp.id, origen, archivo);
    if (mio !== turno) return;
    if (r.error) throw new Error(r.error);
    const tramos = new Float32Array(Uint8Array.from(atob(r.tramos), c => c.charCodeAt(0)).buffer);
    const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < tramos.length; i++) {
      min[i % 3] = Math.min(min[i % 3], tramos[i]);
      max[i % 3] = Math.max(max[i % 3], tramos[i]);
    }
    const mm = v => v.toLocaleString('es', { maximumFractionDigits: 1 });
    $('medidas').textContent = `${r.piezas} ${r.piezas === 1 ? 'pieza' : 'piezas'} · `
      + `${mm(max[0] - min[0])} x ${mm(max[1] - min[1])} x ${mm(max[2])} mm`;
    const v = await (visor ??= crearVisor());
    if (mio !== turno) return;
    v.mostrar(tramos, imp.cama, min, max);
    $('vista-texto').textContent = '';
  } catch (e) {
    if (mio === turno) $('vista-texto').textContent = `No se puede mostrar la pieza.\n${e.message}`;
  }
}

// --- conversión ---

function avisoDialogo(texto, pedirReemplazo = false) {
  reemplazar = pedirReemplazo;
  $('dialogo-aviso').textContent = texto;
  $('aceptar').textContent = pedirReemplazo ? 'Reemplazar' : 'Convertir';
}

function abrirDialogo() {
  const imp = impresora();
  $('dialogo-retraccion').textContent = $('retraccion').selectedOptions[0].text;
  $('nombre').value = `${archivo.replace(/\.gcode$/i, '')}${imp.patron}.${imp.extension}`;
  avisoDialogo('');
  $('dialogo').showModal();
  $('nombre').focus();
}

async function convertir(ev) {
  ev.preventDefault();
  if (ocupado) return;
  ocupado = $('aceptar').disabled = $('cancelar').disabled = $('nombre').disabled = true;
  const nombre = $('nombre').value.trim();
  const r = await api.convertir($('impresora').value, $('retraccion').value, origen, archivo, destino, nombre, reemplazar);
  ocupado = $('aceptar').disabled = $('cancelar').disabled = $('nombre').disabled = false;
  if (r.existe) return avisoDialogo('Ya existe un archivo con ese nombre. ¿Quieres reemplazarlo?', true);
  if (r.error) return avisoDialogo(r.error);
  $('dialogo').close();
  estado(`${nombre} creado. Impresión estimada: ${r.minutos} min, sin contar la preparación.`);
  refrescar();
}

// --- inicio ---

async function iniciar() {
  api = window.pywebview.api;
  const r = await api.inicio();
  if (r.error) return estado(r.error, true);
  impresoras = r.impresoras;
  $('impresora').replaceChildren(...impresoras.map(i => new Option(i.nombre, i.id)));
  const guardada = impresoras.find(i => i.id === r.ajustes.impresora);
  $('impresora').value = (guardada || impresoras.find(i => !i.error) || impresoras[0]).id;
  elegirImpresora();
  origen = r.ajustes.origen || '';
  destino = r.ajustes.destino || '';
  if (destino && !await api.existe_carpeta(destino)) {
    estado(`No encuentro la carpeta de destino ${destino}. Elige otra.`, true);
    destino = '';
  }
  pintarCarpetas();
  await refrescar();

  $('impresora').onchange = () => { elegirImpresora(); api.guardar_impresora($('impresora').value); };
  $('cambiar-origen').onclick = () => cambiarCarpeta('origen');
  $('cambiar-destino').onclick = () => cambiarCarpeta('destino');
  $('buscar').oninput = pintarLista;
  $('archivos').onchange = () => elegirArchivo($('archivos').value);
  $('convertir').onclick = abrirDialogo;
  $('cancelar').onclick = () => $('dialogo').close();
  $('dialogo').oncancel = ev => { if (ocupado) ev.preventDefault(); };
  $('nombre').oninput = () => avisoDialogo('');
  $('formulario').onsubmit = convertir;
  window.onfocus = () => { if (!$('dialogo').open) refrescar(); };
}

if (window.pywebview?.api?.inicio) iniciar();
else window.addEventListener('pywebviewready', iniciar);
