import { atualizaStatus, atualizaSessoes } from "./estado.js";
import { NV, agendaPintura, baixaNuvem } from "./nuvem.js";
import { carregaCalibracao } from "./calibracao.js";
import { definirModo, iniciarAtualizacoes, imagemAtual, lerModoSalvo } from "./modo.js";
import { $ } from "./util.js";
import { atualizaEstereo } from "./estereo.js";
import "./vista.js"; // efeitos de página: botões de ajuste e medição por toque
import "./conferencia.js"; // lista de associações por horário aguardando conferência

// arrastar (mouse e toque) gira; roda do mouse aproxima
const nuv = $("nuv");
nuv.addEventListener("pointerdown", (ev) => {
  NV.arrasto = { x: ev.clientX, y: ev.clientY };
  nuv.setPointerCapture(ev.pointerId);
});
nuv.addEventListener("pointermove", (ev) => {
  if (!NV.arrasto) return;
  NV.yaw += (ev.clientX - NV.arrasto.x) * 0.01;
  NV.pitch = Math.max(-1.5, Math.min(1.5, NV.pitch + (ev.clientY - NV.arrasto.y) * 0.01));
  NV.arrasto = { x: ev.clientX, y: ev.clientY };
  agendaPintura();
});
const soltou = () => { NV.arrasto = null; };
nuv.addEventListener("pointerup", soltou);
nuv.addEventListener("pointercancel", soltou);
nuv.addEventListener("wheel", (ev) => {
  ev.preventDefault();
  NV.zoom = Math.max(0.2, Math.min(10, NV.zoom * Math.exp(-ev.deltaY * 0.001)));
  agendaPintura();
}, { passive: false });
window.addEventListener("resize", agendaPintura);

atualizaStatus();
atualizaSessoes();
carregaCalibracao();
// modo de exibição: tempo real (vídeo e atualizações rápidas) ou resumo (economiza o Pi)
function aplicaModo() {
  imagemAtual(NV.ativa);
  iniciarAtualizacoes({
    status: atualizaStatus,
    sessoes: atualizaSessoes,
    nuvem: () => {
      if (NV.ativa) baixaNuvem();
    },
    imagem: () => imagemAtual(NV.ativa),
    estereo: atualizaEstereo,
  });
}
$("modo-exib").value = lerModoSalvo();
definirModo($("modo-exib").value);
$("modo-exib").onchange = (ev) => {
  definirModo(ev.target.value);
  aplicaModo();
};
aplicaModo();
