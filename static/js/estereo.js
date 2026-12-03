// Visão da GXIVISION no painel do operador: uma imagem reduzida (640x180), atualizada no ritmo do modo.
// O servidor só lê a câmera enquanto esta página pede a imagem, e para depois de um tempo sem pedidos.
import { $ } from "./util.js";

let carregando = false;

/** Pede uma nova imagem. Não empilha pedidos: enquanto uma carrega, a seguinte espera. */
export function atualizaEstereo() {
  const img = $("est");
  if (!img || carregando) return;
  carregando = true;
  const nova = new Image();
  nova.onload = () => {
    img.src = nova.src;
    img.hidden = false;
    $("est-vazio").hidden = true;
    carregando = false;
  };
  nova.onerror = () => {
    // sem quadro: mostra o aviso, mas mantém a última imagem boa se houver
    if (!img.getAttribute("src")) $("est-vazio").hidden = false;
    carregando = false;
  };
  nova.src = "/api/estereo.jpg?" + Date.now();
}
