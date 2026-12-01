// Painel de operação: o que quem opera precisa ver para saber se está tudo bem.
import { $ } from "./util.js";

const ROTULO_ALERTA = "alertas";

/** Atualiza o painel "Operação" e a faixa do cabeçalho a partir do estado do servidor. */
export function mostraOperacao(s) {
  const op = s.operacao;
  if (!op) return;
  const d = op.disco;
  $("p-disco").className = "pill" + (d.livre_pct < 15 ? " err" : "");
  $("p-disco").textContent = "disco " + d.livre_gb + " GB livres";
  $("o-disco").textContent = d.livre_gb + " GB (" + d.livre_pct + "% livre)";
  $("o-horas").textContent = d.horas_restantes == null ? "—" : d.horas_restantes + " h a 30 fps";
  const sis = op.sistema;
  $("o-temp").textContent = sis.temperatura_c == null ? "—" : sis.temperatura_c + " °C";
  $("o-ram").textContent = sis.ram_livre_mb == null ? "—" : sis.ram_livre_mb + " MB";
  const u = op.ultima_passagem;
  $("o-ultima").textContent = u
    ? u.inicio.slice(11, 19) + " · " + u.quadros + " quadros" +
      (u.valida === true ? " · válida" : u.valida === false ? " · não válida" : "")
    : "nenhuma ainda";
  $("o-perdidos").textContent = op.perdidos_total;
  $("o-compac").textContent = op.compactacoes_pendentes;
  const lista = $(ROTULO_ALERTA);
  lista.textContent = "";
  for (const texto of op.alertas) {
    const li = document.createElement("li");
    li.textContent = texto;
    lista.append(li);
  }
  if (!op.alertas.length) {
    const li = document.createElement("li");
    li.textContent = "nenhum alerta";
    lista.append(li);
  }
}

/** Mostra a taxa com que a passagem em curso está sendo gravada. */
export function mostraGravacao(g) {
  const taxa = g.taxa_fps == null ? "medindo…" : g.taxa_fps + " fps";
  const modo = g.modo_gravacao === "PARADO" ? "parado: taxa reduzida" : "taxa cheia";
  $("rec-taxa").textContent = "· " + modo + " (" + taxa + ")";
  $("o-taxa").textContent = taxa + " · " + modo;
}
