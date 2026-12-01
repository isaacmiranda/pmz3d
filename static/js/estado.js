// Estado da câmera, sessões e ações de gravação. Base dos outros módulos.

import { $ } from "./util.js";
import { mostraGravacao, mostraOperacao } from "./operacao.js";

export function msg(t) { $("msg").textContent = t || ""; }

export function pill(id, nivel, texto) {
  const el = $(id);
  el.className = "pill" + (nivel ? " " + nivel : "");
  el.textContent = texto;
}

export function tempo(s) {
  s = Math.floor(s);
  return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
}

export function tamanho(b) {
  return b >= 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1e3)) + " kB";
}

export async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.erro || ("erro " + r.status));
  return j;
}

// ---------- estado e canal ----------

// configuração atual da visualização, vinda do servidor
export const estadoCamera = { config: null };

export async function atualizaStatus() {
  try {
    const s = await getJSON("/api/status");
    if (s.fps < 0.5) pill("p-con", "warn", "sem quadros");
    else pill("p-con", "ok", "ao vivo");
    pill("p-fps", "", s.fps.toFixed(1) + " fps");
    pill("p-alc", "", "alcance " + s.alcance_mm + " mm");
    $("alc-lbl").textContent = s.alcance_mm + " mm";
    $("centro").textContent = s.centro_mm == null ? "—" : Math.round(s.centro_mm);
    $("s-rec").textContent = s.quadros_recebidos;
    $("s-fps").textContent = s.fps.toFixed(1);
    $("s-fila").textContent = s.fila;

    // orientação e filtro vêm do servidor (valem para todos os navegadores)
    estadoCamera.config = s.config;
    const c = s.config;
    $("ori-txt").textContent = c.rot + "°" + (c.fh ? " · espelhado ↔" : "") + (c.fv ? " · espelhado ↕" : "");
    if (document.activeElement !== $("filtro")) $("filtro").value = String(c.filtro);

    // presença
    $("ref-txt").textContent = s.referencia ? "referência: piso definido" : "referência: não definida";
    const p = s.presenca;
    const pres = $("pres");
    if (p == null) {
      pres.textContent = s.referencia ? "presença: aguardando quadro" : "presença: —";
      pres.className = "";
    } else {
      const pct = Math.round(p.fracao * 100);
      pres.textContent = p.ativo ? "objeto detectado (" + pct + "% da cena)" : "cena vazia (" + pct + "% da cena)";
      pres.className = p.ativo ? "ativo" : "";
    }

    const gt = s.gatilho;
    $("gat").checked = gt.automatico;
    $("gat-txt").textContent = gt.automatico
      ? "estado: " + gt.estado + (gt.sessao_auto ? " · sessão " + gt.sessao_auto : "")
      : "gatilho desligado";

    const g = s.gravando;
    if (g) mostraGravacao(g);
    $("rec").hidden = !g;
    if (g) {
      $("rec-tempo").textContent = tempo(g.decorrido_s);
      $("rec-q").textContent = g.salvos;
      $("rec-perd").textContent = g.perdidos ? " · " + g.perdidos + " descartados (disco lento)" : "";
      if (g.erro) msg("Gravação interrompida: " + g.erro);
    }
    $("ini").disabled = !!g;
    $("foto").disabled = !!g;
    $("par").disabled = !g || g.parando;
    mostraOperacao(s);
  } catch (e) {
    pill("p-con", "err", "sem conexão");
  }
}

function celulaNum(texto) {
  const td = document.createElement("td");
  td.className = "num";
  td.textContent = texto;
  return td;
}

export async function atualizaSessoes() {
  let lista;
  try { lista = await getJSON("/api/sessoes"); } catch (e) { return; }
  const box = $("ses");
  box.textContent = "";
  if (!lista.length) {
    const p = document.createElement("p");
    p.className = "vazio";
    p.textContent = "Nenhuma sessão ainda.";
    box.append(p);
    return;
  }
  const tabela = document.createElement("table");
  const cab = document.createElement("tr");
  for (const [txt, cls] of [["Sessão", ""], ["Quadros", "num"], ["Bruto", "num"], ["Em disco", "num"], ["Redução", "num"], ["", ""]]) {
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

    const tdQ = document.createElement("td");
    tdQ.className = "num";
    tdQ.textContent = s.quadros == null ? "—" : s.quadros;

    const tdB = celulaNum(s.bytes_brutos == null ? "—" : tamanho(s.bytes_brutos));
    const tdD = celulaNum(s.bytes_em_disco == null ? "—" : tamanho(s.bytes_em_disco));
    const tdR = celulaNum(
      s.reducao_pct == null ? "—" : s.compactada ? s.reducao_pct + "% (compactada)" : "não compactada",
    );

    const tdL = document.createElement("td");
    tdL.className = "num";
    const a = document.createElement("a");
    a.href = "/arquivos/" + encodeURIComponent(s.nome) + "/";
    a.textContent = "abrir";
    tdL.append(a);

    tr.append(tdNome, tdQ, tdB, tdD, tdR, tdL);
    corpo.append(tr);
  }
  tabela.append(corpo);
  box.append(tabela);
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

$("foto").onclick = () => acao("/api/foto", "Foto salva");
$("ini").onclick  = () => acao("/api/gravar/iniciar", "Gravação iniciada");
$("par").onclick  = () => acao("/api/gravar/parar", "Parando gravação");
