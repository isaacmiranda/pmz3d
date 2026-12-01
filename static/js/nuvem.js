import { imagemAtual } from "./modo.js";
import { $ } from "./util.js";

// ---------- nuvem de pontos ----------
// A profundidade chega como uint16 (mm), já orientada pelo servidor, e subamostrada.
// O navegador converte em 3D com as intrínsecas aproximadas que o servidor envia,
// e desenha num canvas puro (sem biblioteca externa).

export const NV = {
  ativa: false, busy: false, frame: 0,
  info: null, n: 0, xyz: null, zz: null,
  yaw: -0.6, pitch: 0.35, zoom: 1, auto: false,
  arrasto: null, zmin: 0, zmax: 1, R: 1,
};

export function agendaPintura() {
  if (NV.frame) return;
  NV.frame = requestAnimationFrame(() => {
    NV.frame = 0;
    if (!NV.ativa) return;
    if (NV.auto) NV.yaw += 0.01;
    pintaNuvem();
    if (NV.auto) agendaPintura();
  });
}

function atualizaPontos(info, buf) {
  const w = info.largura, h = info.altura, p = info.passo;
  const xs = [], ys = [], zs = [];
  let zmin = Infinity, zmax = -Infinity;
  for (let r = 0; r < h; r++) {
    for (let c = 0; c < w; c++) {
      const z = buf[r * w + c];
      if (z === 0) continue;
      const u = c * p, v = r * p;
      xs.push((u - info.cx) * z / info.fx);
      ys.push((v - info.cy) * z / info.fy);
      zs.push(z);
      if (z < zmin) zmin = z;
      if (z > zmax) zmax = z;
    }
  }
  const n = zs.length;
  NV.n = n;
  NV.xyz = new Float32Array(n * 3);
  NV.zz = new Float32Array(n);
  NV.info = info;
  if (!n) return;
  // centraliza a nuvem na média
  let mx = 0, my = 0, mz = 0;
  for (let i = 0; i < n; i++) { mx += xs[i]; my += ys[i]; mz += zs[i]; }
  mx /= n; my /= n; mz /= n;
  let R = 1;
  for (let i = 0; i < n; i++) {
    const x = xs[i] - mx, y = ys[i] - my, z = zs[i] - mz;
    NV.xyz[3 * i] = x; NV.xyz[3 * i + 1] = y; NV.xyz[3 * i + 2] = z;
    NV.zz[i] = zs[i];
    const d = Math.sqrt(x * x + y * y + z * z);
    if (d > R) R = d;
  }
  NV.zmin = zmin; NV.zmax = zmax > zmin ? zmax : zmin + 1; NV.R = R;
  $("s-pts").textContent = n.toLocaleString("pt-BR");
}

function pintaNuvem() {
  const c = $("nuv");
  const W = c.clientWidth, H = Math.round(W * 3 / 4);
  if (!W) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (c.width !== Math.round(W * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  const ctx = c.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = "#000";
  ctx.fillRect(0, 0, W, H);
  if (!NV.n) return;

  const cy = Math.cos(NV.yaw), sy = Math.sin(NV.yaw);
  const cp = Math.cos(NV.pitch), sp = Math.sin(NV.pitch);
  const R = NV.R;
  const s = Math.min(W, H) * 0.42 / R * NV.zoom;   // px por mm
  const D = 3 * R;                                 // distância da câmera virtual
  const span = NV.zmax - NV.zmin;
  const xyz = NV.xyz, zz = NV.zz;
  for (let i = 0; i < NV.n; i++) {
    const x = xyz[3 * i], y = xyz[3 * i + 1], z = xyz[3 * i + 2];
    // rotação: yaw (eixo Y), depois pitch (eixo X)
    const x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
    const y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
    const k = D / (z2 + D);
    const px = W / 2 + x1 * s * k;
    const py = H / 2 + y2 * s * k;
    const t = (zz[i] - NV.zmin) / span;           // 0 = perto (vermelho), 1 = longe (azul)
    ctx.fillStyle = "hsl(" + Math.round(240 * t) + ", 90%, 55%)";
    ctx.fillRect(px, py, 2, 2);
  }
}

export async function baixaNuvem() {
  if (!NV.ativa || NV.busy) return;
  NV.busy = true;
  try {
    const r = await fetch("/api/nuvem?passo=2", { cache: "no-store" });
    if (!r.ok) throw new Error("erro " + r.status);
    const info = JSON.parse(r.headers.get("X-Nuvem"));
    const buf = new Uint16Array(await r.arrayBuffer());
    atualizaPontos(info, buf);
    $("nuv-info").textContent = NV.n.toLocaleString("pt-BR") + " pontos · " +
      Math.round(NV.zmin) + "–" + Math.round(NV.zmax) + " mm";
    agendaPintura();
  } catch (e) {
    $("nuv-info").textContent = "sem quadro (" + e.message + ")";
  } finally {
    NV.busy = false;
  }
}

export function vista(modo) {
  NV.ativa = modo === "3d";
  $("tab-img").classList.toggle("ativo", !NV.ativa);
  $("tab-3d").classList.toggle("ativo", NV.ativa);
  $("tab-img").setAttribute("aria-selected", String(!NV.ativa));
  $("tab-3d").setAttribute("aria-selected", String(NV.ativa));
  $("wrap").hidden = NV.ativa;
  $("nuvemwrap").hidden = !NV.ativa;
  $("legenda").hidden = NV.ativa;
  $("dica-img").hidden = NV.ativa;
  if (NV.ativa) {
    // fecha o stream de vídeo: poupa CPU e rede do Pi
    $("prev").removeAttribute("src");
    baixaNuvem();
  } else {
    imagemAtual(false);
    NV.auto = false;
    $("auto").checked = false;
  }
}

$("tab-img").onclick = () => vista("img");
$("tab-3d").onclick = () => vista("3d");
$("auto").onchange = (ev) => { NV.auto = ev.target.checked; if (NV.auto) agendaPintura(); };
$("reset").onclick = () => { NV.yaw = -0.6; NV.pitch = 0.35; NV.zoom = 1; agendaPintura(); };
