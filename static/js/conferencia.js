// Conferência da pesagem: o operador confirma o nome em cada associação feita por horário.
import { $ } from "./util.js";

const TEMPO_ATUALIZA_MS = 30000;

/** Texto da linha de uma pendência (função pura, testável). */
export function textoPendencia(p) {
  const peso = p.peso_kg == null ? "sem peso" : p.peso_kg + " kg";
  return p.id_animal + " · " + peso + " · " + (p.responsavel || "sem responsável");
}

async function carrega() {
  const lista = $("conf-lista");
  const msgEl = $("conf-msg");
  try {
    const r = await fetch("/api/conferencia");
    const j = await r.json();
    lista.textContent = "";
    if (!j.arquivo) {
      msgEl.textContent = "Sem arquivo de pesagens (pesagens.csv) na pasta do sistema.";
      return;
    }
    msgEl.textContent = j.pendentes.length
      ? j.pendentes.length + " associação(ões) por horário aguardando conferência."
      : "Nenhuma conferência pendente.";
    for (const p of j.pendentes) {
      const li = document.createElement("li");
      li.textContent = p.passagem + " — " + textoPendencia(p) + " ";
      const campo = document.createElement("input");
      campo.placeholder = "seu nome";
      campo.setAttribute("aria-label", "nome de quem conferiu " + p.passagem);
      const botao = document.createElement("button");
      botao.type = "button";
      botao.textContent = "conferir";
      botao.className = "sec";
      botao.onclick = async () => {
        botao.disabled = true;
        try {
          const q = new URLSearchParams({ passagem: p.passagem, por: campo.value });
          const resp = await fetch("/api/conferencia?" + q.toString(), { method: "POST" });
          const dados = await resp.json();
          if (!resp.ok) throw new Error(dados.erro || "erro " + resp.status);
          await carrega();
        } catch (e) {
          msgEl.textContent = "Erro: " + e.message;
          botao.disabled = false;
        }
      };
      li.append(campo, " ", botao);
      lista.append(li);
    }
  } catch (e) {
    msgEl.textContent = "Não foi possível carregar a conferência.";
  }
}

carrega();
setInterval(carrega, TEMPO_ATUALIZA_MS);
