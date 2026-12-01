import { getJSON, atualizaStatus, msg } from "./estado.js";
import { $ } from "./util.js";
import { vista } from "./nuvem.js";

// ---------- área do objeto para a calibração ----------
// O usuário desenha um retângulo em volta do objeto na imagem. As coordenadas são
// frações da imagem exibida; o servidor converte para a orientação do sensor.
let calArea = null;   // {x0, y0, x1, y1} em frações
let calModo = false;

/** true enquanto o usuário desenha a área do objeto (a medição por toque fica desligada) */
export function emModoArea() { return calModo; }
let calArrasto = null;

function atualizaTextoArea() {
  $("cal-area-txt").textContent = calArea
    ? "área selecionada: " + Math.round((calArea.x1 - calArea.x0) * 100) + "% × " +
      Math.round((calArea.y1 - calArea.y0) * 100) + "% da imagem"
    : "sem área: o objeto será procurado automaticamente";
}

$("cal-area").onclick = () => {
  calModo = !calModo;
  $("cal-area").textContent = calModo ? "cancelar seleção" : "selecionar objeto na imagem";
  if (calModo) {
    vista("img");
    msg("Arraste um retângulo em volta do objeto na imagem.");
  } else {
    msg("");
  }
};

function fracaoNaImagem(ev) {
  const r = $("prev").getBoundingClientRect();
  return {
    fx: Math.min(Math.max((ev.clientX - r.left) / r.width, 0), 1),
    fy: Math.min(Math.max((ev.clientY - r.top) / r.height, 0), 1),
  };
}

function desenhaCaixa(a) {
  const c = $("cal-caixa");
  c.hidden = false;
  c.style.left = (a.x0 * 100) + "%";
  c.style.top = (a.y0 * 100) + "%";
  c.style.width = ((a.x1 - a.x0) * 100) + "%";
  c.style.height = ((a.y1 - a.y0) * 100) + "%";
}

$("wrap").addEventListener("pointerdown", (ev) => {
  if (!calModo) return;
  const p = fracaoNaImagem(ev);
  calArrasto = { x: p.fx, y: p.fy };
  $("wrap").setPointerCapture(ev.pointerId);
  desenhaCaixa({ x0: p.fx, y0: p.fy, x1: p.fx, y1: p.fy });
});

$("wrap").addEventListener("pointermove", (ev) => {
  if (!calModo || !calArrasto) return;
  const p = fracaoNaImagem(ev);
  desenhaCaixa({
    x0: Math.min(calArrasto.x, p.fx), y0: Math.min(calArrasto.y, p.fy),
    x1: Math.max(calArrasto.x, p.fx), y1: Math.max(calArrasto.y, p.fy),
  });
});

$("wrap").addEventListener("pointerup", (ev) => {
  if (!calModo || !calArrasto) return;
  const p = fracaoNaImagem(ev);
  const a = {
    x0: Math.min(calArrasto.x, p.fx), y0: Math.min(calArrasto.y, p.fy),
    x1: Math.max(calArrasto.x, p.fx), y1: Math.max(calArrasto.y, p.fy),
  };
  calArrasto = null;
  calModo = false;
  $("cal-area").textContent = "selecionar objeto na imagem";
  msg("");
  if (a.x1 - a.x0 < 0.02 || a.y1 - a.y0 < 0.02) {
    $("cal-caixa").hidden = true;
    calArea = null;
  } else {
    calArea = a;
    desenhaCaixa(a);
  }
  atualizaTextoArea();
});

$("cal-go").onclick = async () => {
  const q = new URLSearchParams({
    largura: $("cal-l").value, altura: $("cal-a").value, distancia: $("cal-d").value,
  });
  if (calArea) {
    q.set("x0", calArea.x0.toFixed(4));
    q.set("y0", calArea.y0.toFixed(4));
    q.set("x1", calArea.x1.toFixed(4));
    q.set("y1", calArea.y1.toFixed(4));
  }
  $("cal-res").textContent = "calibrando… mantenha o objeto parado";
  try {
    const r = await getJSON("/api/calibracao?" + q, { method: "POST" });
    mostraCalibracao(r);
    await mostraComparacao(r.objeto_mm);
  } catch (e) {
    $("cal-res").textContent = "Erro: " + e.message;
  }
};

// comparação entre distâncias: com o mesmo objeto, a focal não deve variar
export function mostraCalibracao(r) {
  const linhas = [
    "unidade: " + r.unidade_relativa + "  (1,0 = mm confirmado)",
    "profundidade medida: " + r.profundidade_medida_mm + " mm  (régua: " + r.distancia_regua_mm + " mm)",
    "distância focal efetiva: fx " + r.fx_com_regua + " px, fy " + r.fy_com_regua + " px",
    "campo de visão aproximado: fx " + r.fx_fov_aproximado + " px, fy " + r.fy_fov_aproximado + " px",
    "relação fx/fy: medida " + r.razao_fx_fy + ", esperada " + r.razao_esperada_fx_fy,
    "pixels do objeto: " + r.pixels_objeto + " · quadros: " + r.quadros_usados,
    "quando: " + r.quando,
  ];
  if (r.toca_a_borda) linhas.push("AVISO: o objeto toca a borda da imagem");
  const ok = Math.abs(r.unidade_relativa - 1) < 0.05;
  linhas.push(ok ? "unidade em mm confirmada" : "a unidade NÃO bate com mm: verifique antes de calibrar");
  $("cal-res").textContent = linhas.join("\n");
}

// comparação entre distâncias: com o mesmo objeto, a focal não deve variar
async function mostraComparacao(obj) {
  try {
    const c = await getJSON("/api/calibracao/comparacao?largura=" + obj.largura +
                            "&altura=" + obj.altura);
    const linhas = c.linhas.map((h) =>
      "  " + h.distancia_regua_mm + " mm → fx " + h.fx_com_regua + " px, fy " + h.fy_com_regua + " px");
    const atual = $("cal-res").textContent;
    $("cal-res").textContent = atual + "\n\ncomparação (mesmo objeto):\n" +
      (linhas.length ? linhas.join("\n") + "\n" : "") + c.veredito;
  } catch (e) { /* sem comparação */ }
}

export async function carregaCalibracao() {
  try {
    const r = await getJSON("/api/calibracao");
    if (r) mostraCalibracao(r);
  } catch (e) { /* sem calibração anterior */ }
}

$("ref").onclick = async () => {
  msg("");
  try {
    await getJSON("/api/referencia", { method: "POST" });
    msg("Piso vazio registrado. Um objeto mais perto que ele será detectado.");
  } catch (e) {
    msg("Erro: " + e.message);
  }
  atualizaStatus();
};
