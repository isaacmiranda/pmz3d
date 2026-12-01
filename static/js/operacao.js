// Painel de operação: o que quem opera precisa ver para saber se está tudo bem.
import { $ } from "./util.js";

/** Tempo de gravação restante em formato legível: "45 min", "2,3 h" ou "sem espaço". */
export function formataRestante(horas) {
  if (horas == null) return "—";
  if (horas <= 0) return "sem espaço";
  if (horas < 1) return Math.round(horas * 60) + " min";
  return horas.toFixed(1).replace(".", ",") + " h";
}

/** Atualiza o painel "Operação" a partir do estado do servidor. */
export function mostraOperacao(s) {
  const op = s.operacao;
  if (!op) return;
  const d = op.disco;
  $("o-disco").textContent = d.livre_gb.toFixed(1).replace(".", ",") + " GB livres (" +
    Math.round(d.livre_pct) + "%)";
  $("o-horas").textContent = formataRestante(d.horas_restantes) + " a 30 fps";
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
  const lista = $("alertas");
  lista.textContent = "";
  const itens = op.alertas.length ? op.alertas : ["tudo certo"];
  for (const texto of itens) {
    const li = document.createElement("li");
    li.textContent = texto;
    if (!op.alertas.length) li.className = "ok";
    lista.append(li);
  }
}

/** Taxa e modo da gravação em curso: aparecem no painel de captura e no cabeçalho. */
export function mostraGravacao(g) {
  const taxa = g.taxa_fps == null ? "medindo…" : g.taxa_fps + " fps";
  const modo = g.modo_gravacao === "PARADO" ? "parado: taxa reduzida" : "taxa cheia";
  $("rec-taxa").textContent = "· " + modo + " (" + taxa + ")";
  $("o-taxa").textContent = taxa + " · " + modo;
}

/** Sem gravação em curso, o painel diz isso em vez de deixar um traço. */
export function mostraSemGravacao() {
  $("o-taxa").textContent = "sem gravação";
}

/**
 * Quais botões de captura estão desabilitados. A câmera desligada bloqueia tudo que depende
 * dela; com a câmera ligada, "Gravar" e "Parar" seguem o estado da gravação.
 * Função pura: é testada sem o navegador.
 */
export function estadoBotoesCamera(ligada, gravando) {
  const semCamera = !ligada;
  return {
    foto: semCamera || !!gravando,
    ini: semCamera || !!gravando,
    par: semCamera || !gravando || !!gravando.parando,
    ref: semCamera,
    "cal-area": semCamera,
    "cal-go": semCamera,
  };
}
