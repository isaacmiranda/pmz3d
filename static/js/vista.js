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
  const r = configAtual ? (configAtual.rot + 90) % 360 : 0;
  ajusta({ rot: r });
};
$("esp-h").onclick = () => ajusta({ fh: configAtual && configAtual.fh ? 0 : 1 });
$("esp-v").onclick = () => ajusta({ fv: configAtual && configAtual.fv ? 0 : 1 });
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

function mostraCalibracao(r) {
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

// ---------- medição por toque na imagem ----------

$("wrap").addEventListener("click", async (ev) => {
  if (calModo) return;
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
  if (NV.ativa) return;
  setTimeout(() => { if (!NV.ativa) $("prev").src = "/stream.mjpg?" + Date.now(); }, 2000);
};
