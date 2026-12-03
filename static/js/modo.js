// Modo de exibição da página: "tempo real" ou "resumo".
//
// Tempo real: vídeo ao vivo e atualizações rápidas. Mais CPU no Raspberry Pi.
// Resumo: sem vídeo; uma imagem a cada poucos segundos e estado mais lento.
// Para saber se tudo está funcionando, o resumo basta e poupa a CPU do Pi.
const CHAVE = "pmz3d.modoExibicao";

export const MODOS = {
  real: { status: 1000, sessoes: 4000, nuvem: 500, imagem: 0, estereo: 400, video: true },
  resumo: { status: 5000, sessoes: 15000, nuvem: 5000, imagem: 5000, estereo: 3000, video: false },
};

let modo = "real";
let temporizadores = [];

export function modoAtual() {
  return modo;
}

/** Lê a escolha salva no navegador (preferência de quem usa a página). */
export function lerModoSalvo() {
  try {
    const salvo = localStorage.getItem(CHAVE);
    if (salvo in MODOS) return salvo;
  } catch (e) {
    /* navegador sem armazenamento: usa o padrão */
  }
  return "real";
}

export function definirModo(novo) {
  modo = novo in MODOS ? novo : "real";
  try {
    localStorage.setItem(CHAVE, modo);
  } catch (e) {
    /* sem armazenamento: a escolha vale só nesta página */
  }
}

/** Câmera ligada? Enquanto não estiver, a imagem não é pedida (evita quadro quebrado). */
export const estadoImagem = { ligada: false };

/** Define a imagem da pré-visualização: vídeo no tempo real, uma foto no resumo. */
export function imagemAtual(ativa3d) {
  if (ativa3d) return;
  if (!estadoImagem.ligada) return;
  const img = document.getElementById("prev");
  const t = Date.now();
  if (MODOS[modo].video) {
    img.src = "/stream.mjpg?" + t;
  } else {
    trocaComFade(img, "/api/instantaneo.jpg?" + t);
  }
}

/**
 * Troca a imagem sem piscar: a nova é carregada fora da tela e só então aparece,
 * com uma transição suave. Evita o quadro vazio ou parcial entre uma foto e outra.
 */
function trocaComFade(img, url) {
  if (!img.getAttribute("src")) {
    img.src = url; // primeira imagem: não há o que esmaecer
    return;
  }
  const nova = new Image();
  nova.onload = () => {
    img.style.transition = "opacity 0.3s ease";
    img.style.opacity = "0.4";
    setTimeout(() => {
      img.src = nova.src;
      img.style.opacity = "1";
    }, 150);
  };
  nova.onerror = () => {
    img.style.opacity = "1"; // falhou: mantém a última imagem boa
  };
  nova.src = url;
}

/** Agenda as atualizações do modo atual. `acoes` traz uma função por tipo de atualização. */
export function iniciarAtualizacoes(acoes) {
  for (const t of temporizadores) clearInterval(t);
  const cfg = MODOS[modo];
  temporizadores = [
    setInterval(acoes.status, cfg.status),
    setInterval(acoes.sessoes, cfg.sessoes),
    setInterval(acoes.nuvem, cfg.nuvem),
  ];
  if (cfg.imagem > 0) temporizadores.push(setInterval(acoes.imagem, cfg.imagem));
  if (cfg.estereo > 0 && acoes.estereo) temporizadores.push(setInterval(acoes.estereo, cfg.estereo));
}
