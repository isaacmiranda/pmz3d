// Estado da câmera, cabeçalho, passos da presença, sessões e ações de gravação.
import { estadoBotoesCamera, mostraGravacao, mostraOperacao, mostraSemGravacao } from "./operacao.js";
import { estadoImagem, modoAtual } from "./modo.js";
import { $ } from "./util.js";

/** Idade do último quadro acima da qual a câmera é considerada parada (s). */
const CAMERA_PARADA_S = 3;

export function msg(t) {
  $("msg").textContent = t || "";
}

export function pill(id, nivel, texto) {
  const el = $(id);
  el.className = "pill" + (nivel ? " " + nivel : "");
  el.textContent = texto;
}

export function tempo(s) {
  s = Math.floor(s);
  return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}

/** Tamanho em MB ou GB, com vírgula decimal (padrão brasileiro). */
export function tamanho(b) {
  if (b == null) return "—";
  if (b >= 1e9) return (b / 1e9).toFixed(2).replace(".", ",") + " GB";
  if (b >= 1e6) return (b / 1e6).toFixed(1).replace(".", ",") + " MB";
  return Math.max(1, Math.round(b / 1e3)) + " kB";
}

export async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erro || "erro " + r.status);
  return j;
}

/** Configuração de visualização atual, vinda do servidor (vale para todos os navegadores). */
export const estadoCamera = { config: null };

function atualizaCabecalho(s) {
  const idade = s.quadro_ha_s;
  const parada = idade == null || idade > CAMERA_PARADA_S;
  const sufixo = modoAtual() === "resumo" ? " · atualiza a cada 5 s" : "";
  if (parada) {
    pill("p-con", "err", "câmera sem quadros" + sufixo);
  } else {
    pill("p-con", "ok", "câmera ao vivo · último quadro há " +
      String(idade).replace(".", ",") + " s" + sufixo);
  }
  pill("p-alc", "", "alcance " + s.alcance_mm + " mm");
  const d = s.operacao && s.operacao.disco;
  if (d) pill("p-disco", "", "disco " + d.livre_gb.toFixed(1).replace(".", ",") + " GB livres");
  const g = s.gravando;
  if (g) {
    pill("p-gravacao", "err", "gravando " + tempo(g.decorrido_s) + " · " +
      (g.modo_gravacao === "PARADO" ? "taxa reduzida" : "taxa cheia"));
  } else {
    pill("p-gravacao", "", "não está gravando");
  }
}

/** Câmera desligada por padrão: sem ela, captura, calibração e gatilho ficam bloqueados. */
function atualizaCamera(ligada, gravando) {
  $("cam").textContent = ligada ? "Desligar câmera" : "Ligar câmera";
  $("cam").disabled = false;
  $("cam-estado").textContent = ligada
    ? "ligada: captura liberada."
    : "desligada: ligue para liberar foto, gravação e calibração.";
  estadoImagem.ligada = ligada;
  $("prev-vazio").hidden = ligada;
  for (const [id, desabilitado] of Object.entries(estadoBotoesCamera(ligada, gravando))) {
    $(id).disabled = desabilitado;
  }
}

function atualizaPresenca(s) {
  $("ref-txt").textContent = "piso vazio: " + (s.referencia ? "definido" : "não definido");
  const p = s.presenca;
  const pres = $("pres");
  if (p == null) {
    pres.textContent = s.referencia ? "aguardando quadros" : "—";
    pres.className = "";
  } else {
    const pct = Math.round(p.fracao * 100);
    pres.textContent = p.ativo
      ? "objeto detectado (" + pct + "% da cena)"
      : "cena vazia (" + pct + "% da cena)";
    pres.className = p.ativo ? "ativo" : "";
  }
  const gt = s.gatilho;
  $("gat").checked = gt.automatico;
  $("gat-txt").textContent = gt.automatico
    ? "ligada · estado: " + gt.estado.toLowerCase() + (gt.sessao_auto ? " · passagem " + gt.sessao_auto : "")
    : "desligada";
  marcaPasso(1, s.referencia);
  marcaPasso(2, s.referencia && p != null);
  marcaPasso(3, gt.automatico);
}

/** Marca o passo do fluxo de presença como feito, ou como o próximo a fazer. */
function marcaPasso(n, feito) {
  const li = $("passo-" + n);
  const anterior = n === 1 || li.dataset.anterior === "1";
  li.className = feito ? "feito" : anterior ? "atual" : "";
  li.dataset.anterior = feito ? "1" : "0";
}

export async function atualizaStatus() {
  try {
    const s = await getJSON("/api/status");
    atualizaCabecalho(s);
    $("alc-lbl").textContent = s.alcance_mm + " mm";
    $("centro").textContent = s.centro_mm == null ? "—" : Math.round(s.centro_mm);
    $("s-fps").textContent = s.fps.toFixed(1);
    $("s-fila").textContent = s.fila;
    $("s-rec").textContent = s.quadros_recebidos;

    estadoCamera.config = s.config;
    const c = s.config;
    $("ori-txt").textContent = "orientação " + c.rot + "°" +
      (c.fh ? " · espelhado ↔" : "") + (c.fv ? " · espelhado ↕" : "");
    if (document.activeElement !== $("filtro")) $("filtro").value = String(c.filtro);

    atualizaPresenca(s);

    const g = s.gravando;
    $("rec").hidden = !g;
    if (g) {
      mostraGravacao(g);
      $("rec-tempo").textContent = tempo(g.decorrido_s);
      $("rec-q").textContent = g.salvos;
      $("rec-perd").textContent = g.perdidos ? " · " + g.perdidos + " descartados (disco lento)" : "";
      if (g.erro) msg("Gravação interrompida: " + g.erro);
    } else {
      mostraSemGravacao();
    }
    atualizaCamera(!!(s.camera && s.camera.ligada), g);
    mostraOperacao(s);
  } catch (e) {
    pill("p-con", "err", "sem conexão com o Raspberry");
  }
}

function celulaNum(texto) {
  const td = document.createElement("td");
  td.className = "num";
  td.textContent = texto;
  return td;
}

/** Resumo das passagens: volumes e redução média da compactação. */
function resumoSessoes(lista) {
  const com = lista.filter((x) => x.bytes_brutos != null);
  if (!com.length) return "";
  const bruto = com.reduce((a, x) => a + x.bytes_brutos, 0);
  const disco = com.reduce((a, x) => a + (x.bytes_em_disco || 0), 0);
  const compactadas = com.filter((x) => x.compactada && x.reducao_pct != null);
  const media = compactadas.length
    ? Math.round(compactadas.reduce((a, x) => a + x.reducao_pct, 0) / compactadas.length)
    : null;
  let txt = lista.length + (lista.length === 1 ? " passagem" : " passagens") +
    " · " + tamanho(bruto) + " brutos · " + tamanho(disco) + " em disco";
  if (media != null) txt += " · redução média " + media + "%";
  return txt;
}

export async function atualizaSessoes() {
  let lista;
  try {
    lista = await getJSON("/api/sessoes");
  } catch (e) {
    return;
  }
  if (!Array.isArray(lista)) return; // resposta inesperada: mantém a tabela anterior
  $("ses-resumo").textContent = resumoSessoes(lista);
  const box = $("ses");
  box.textContent = "";
  if (!lista.length) {
    const p = document.createElement("p");
    p.className = "vazio";
    p.textContent = "Nenhuma passagem gravada ainda. Use Foto, Gravar ou o gatilho automático.";
    box.append(p);
    return;
  }
  const tabela = document.createElement("table");
  const cab = document.createElement("tr");
  for (const [txt, cls] of [
    ["Passagem", ""], ["Quadros", "num"], ["Bruto", "num"],
    ["Em disco", "num"], ["Redução", "num"], ["", ""],
  ]) {
    const th = document.createElement("th");
    th.textContent = txt;
    if (cls) th.className = cls;
    cab.append(th);
  }
  const thead = document.createElement("thead");
  thead.append(cab);
  tabela.append(thead);

  const corpo = document.createElement("tbody");
  for (const s of lista) {
    const tr = document.createElement("tr");
    const tdNome = document.createElement("td");
    tdNome.textContent = s.nome;
    if (s.gravando) {
      const b = document.createElement("span");
      b.className = "badge";
      b.textContent = "gravando";
      tdNome.append(b);
    }
    const tdLink = document.createElement("td");
    tdLink.className = "num";
    const a = document.createElement("a");
    a.href = "/arquivos/" + encodeURIComponent(s.nome) + "/";
    a.textContent = "abrir";
    tdLink.append(a);
    const reducao = s.reducao_pct == null ? "—"
      : s.compactada ? s.reducao_pct + "%" : "não compactada";
    tr.append(
      tdNome,
      celulaNum(s.quadros == null ? "—" : s.quadros),
      celulaNum(tamanho(s.bytes_brutos)),
      celulaNum(tamanho(s.bytes_em_disco)),
      celulaNum(reducao),
      tdLink,
    );
    corpo.append(tr);
  }
  tabela.append(corpo);
  // rolagem horizontal no celular: a tabela não empurra a página para o lado
  const rolagem = document.createElement("div");
  rolagem.className = "tabela-rolagem";
  rolagem.append(tabela);
  box.append(rolagem);
}

export async function acao(url, texto) {
  msg("");
  try {
    const j = await getJSON(url, { method: "POST" });
    if (j.sessao) msg(texto + ": " + j.sessao);
    else if (url.endsWith("parar")) msg("Não há gravação em andamento.");
    else msg(texto);
  } catch (e) {
    msg("Erro: " + e.message);
  }
  atualizaStatus();
  atualizaSessoes();
}

// ---------- botões de captura ----------
$("foto").onclick = () => acao("/api/foto", "Foto salva");
$("ini").onclick = () => acao("/api/gravar/iniciar", "Gravação iniciada");
$("par").onclick = () => acao("/api/gravar/parar", "Parando gravação");

// ---------- energia da câmera ----------
$("cam").onclick = () => {
  const ligar = $("cam").textContent.startsWith("Ligar");
  $("cam").disabled = true;
  if (ligar) msg("Ligando a câmera… pode levar até 45 s.");
  acao(ligar ? "/api/camera/ligar" : "/api/camera/desligar",
       ligar ? "Câmera ligada" : "Câmera desligada");
};
