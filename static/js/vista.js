import { getJSON, atualizaStatus, estadoCamera, msg } from "./estado.js";
import { modoAtual } from "./modo.js";
import { $ } from "./util.js";
import { NV, baixaNuvem } from "./nuvem.js";
import { emModoArea } from "./calibracao.js";

// ---------- orientação, média e referência ----------

async function ajusta(params) {
  msg("");
  try {
    await getJSON("/api/config?" + new URLSearchParams(params), { method: "POST" });
  } catch (e) {
    msg("Erro: " + e.message);
  }
  await atualizaStatus();
  if (NV.ativa) baixaNuvem();
}

$("gira").onclick = () => {
  const r = estadoCamera.config ? (estadoCamera.config.rot + 90) % 360 : 0;
  ajusta({ rot: r });
};
$("esp-h").onclick = () => ajusta({ fh: estadoCamera.config && estadoCamera.config.fh ? 0 : 1 });
$("esp-v").onclick = () => ajusta({ fv: estadoCamera.config && estadoCamera.config.fv ? 0 : 1 });
$("filtro").onchange = (ev) => ajusta({ filtro: ev.target.value });

$("gat").onchange = async (ev) => {
  const ligar = ev.target.checked;
  msg("");
  try {
    await getJSON("/api/gatilho?ativo=" + (ligar ? 1 : 0), { method: "POST" });
    msg(ligar ? "Gatilho automático ligado." : "Gatilho automático desligado.");
  } catch (e) {
    ev.target.checked = false;
    msg("Erro: " + e.message);
  }
  atualizaStatus();
};


// ---------- medição por toque na imagem ----------

$("wrap").addEventListener("click", async (ev) => {
  if (emModoArea()) return;
  const img = $("prev");
  const r = img.getBoundingClientRect();
  const fx = (ev.clientX - r.left) / r.width;
  const fy = (ev.clientY - r.top) / r.height;
  if (fx < 0 || fx > 1 || fy < 0 || fy > 1) return;
  const m = $("marca");
  m.hidden = false;
  m.style.left = (fx * 100) + "%";
  m.style.top = (fy * 100) + "%";
  try {
    const j = await getJSON("/api/ponto?fx=" + fx.toFixed(4) + "&fy=" + fy.toFixed(4));
    $("ponto").textContent = j.mm == null ? "sem leitura" : Math.round(j.mm) + " mm";
  } catch (e) {
    $("ponto").textContent = "erro";
  }
});

// se o stream cair (ex.: servidor reiniciado), tenta de novo
$("prev").onerror = () => {
  if (NV.ativa || modoAtual() !== "real") return;
  setTimeout(() => { if (!NV.ativa && modoAtual() === "real") $("prev").src = "/stream.mjpg?" + Date.now(); }, 2000);
};
