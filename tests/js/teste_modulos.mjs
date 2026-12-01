// Teste de carregamento dos módulos da página, com DOM falso. Rode com: node tests/js/teste_modulos.mjs
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const cache = {};
const el = (id) => ({
  id, textContent: "", value: "", checked: false, hidden: false, className: "", src: "",
  style: {}, width: 300, height: 225, clientWidth: 300, clientHeight: 225,
  classList: { toggle() {}, add() {}, remove() {} },
  setAttribute() {}, removeAttribute() {}, addEventListener() {}, append() {},
  setPointerCapture() {}, focus() {},
  getBoundingClientRect() { return { left: 0, top: 0, width: 300, height: 225 }; },
  getContext() { return { setTransform() {}, fillRect() {}, fillStyle: "" }; },
  onclick: null, onchange: null, onerror: null,
});
globalThis.document = {
  getElementById: (id) => (cache[id] ??= el(id)),
  createElement: () => el("novo"), activeElement: null,
};
globalThis.window = { addEventListener() {}, devicePixelRatio: 1 };
globalThis.requestAnimationFrame = () => 1;
globalThis.setInterval = () => 0;
globalThis.fetch = async () => ({
  ok: true, status: 200, headers: { get: () => null },
  json: async () => ({ fps: 30, alcance_mm: 4000, centro_mm: 300, quadros_recebidos: 1, fila: 0,
    config: { rot: 180, fh: false, fv: false, filtro: 1 }, gatilho: { automatico: false, estado: "OCIOSO", modo: "MOVIMENTO" },
    gravando: null, presenca: null, referencia: false, mm: 1, x: 0, y: 0 }),
  arrayBuffer: async () => new ArrayBuffer(0),
});
globalThis.URLSearchParams = URLSearchParams;

const erros = [];
try {
  const here = path.dirname(fileURLToPath(import.meta.url));
  await import(pathToFileURL(path.join(here, "../../static/js/main.js")).href);
} catch (e) { erros.push("carregamento: " + e.message); }
await new Promise((r) => setTimeout(r, 50));

// dispara os handlers registrados em cada elemento, para pegar nomes não declarados em tempo de execução
for (const [id, e] of Object.entries(cache)) {
  for (const h of ["onclick", "onchange"]) {
    if (typeof e[h] === "function") {
      try { await e[h]({ target: e, clientX: 10, clientY: 10, ctrlKey: false, deltaY: 0, pointerId: 1 }); }
      catch (err) { erros.push(`${id}.${h}: ${err.message}`); }
    }
  }
}
await new Promise((r) => setTimeout(r, 50));
// os botões precisam estar ligados depois do carregamento
const ligados = ["foto", "ini", "par", "ref", "gira", "modo-exib", "cam"].filter(
  (id) => typeof (cache[id]?.onclick ?? cache[id]?.onchange) !== "function");
if (ligados.length) erros.push("sem handler: " + ligados.join(", "));
// texto das pendências de conferência (função pura)
const aqui = path.dirname(fileURLToPath(import.meta.url));
const { textoPendencia } = await import(
  pathToFileURL(path.join(aqui, "../../static/js/conferencia.js")).href);
if (textoPendencia({ id_animal: "UNKNOWN", peso_kg: 28.5, responsavel: "Ana" }) !== "UNKNOWN · 28.5 kg · Ana")
  erros.push("texto da pendência de conferência");
if (textoPendencia({ id_animal: "900123", peso_kg: null, responsavel: "" }) !== "900123 · sem peso · sem responsável")
  erros.push("texto da pendência sem peso");
// regra dos botões de captura: depende da câmera e da gravação (função pura)
const here = path.dirname(fileURLToPath(import.meta.url));
const { estadoBotoesCamera } = await import(
  pathToFileURL(path.join(here, "../../static/js/operacao.js")).href);
const semCamera = estadoBotoesCamera(false, null);
if (!semCamera.ref || !semCamera.foto || !semCamera.par) erros.push("câmera desligada não bloqueou");
const ligadaParada = estadoBotoesCamera(true, null);
if (ligadaParada.ref || ligadaParada["cal-go"]) erros.push("câmera ligada deixou o piso vazio bloqueado");
if (!ligadaParada.par) erros.push("Parar deveria estar bloqueado sem gravação");
const gravando = estadoBotoesCamera(true, { parando: false });
if (!gravando.ini || !gravando.foto || gravando.par) erros.push("gravando deveria bloquear Gravar e Foto e liberar Parar");
const parando = estadoBotoesCamera(true, { parando: true });
if (!parando.par) erros.push("com parada pedida, Parar deveria estar bloqueado");
console.log(erros.length ? "ERROS:\n  " + erros.join("\n  ") : "ok: módulos carregam e handlers executam sem erro");
process.exit(erros.length ? 1 : 0);
