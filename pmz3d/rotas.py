"""Rotas HTTP do servidor: a página, a API JSON e os arquivos das passagens.

Erros de estado (por exemplo, gravação já em curso) voltam com código 409 e a
mensagem em "erro". Parâmetros inválidos voltam com código 400.
"""

import html
import json
import os
import shutil
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import conferencia, esquema
from .config import RAIZ
from .imagem import validar_vista

CTYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
    ".npy": "application/octet-stream",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
}
PASTA_ESTATICA = os.path.join(RAIZ, "static")


class Handler(BaseHTTPRequestHandler):
    """Um handler por requisição. `cam` e `pagina` são definidos antes de servir."""

    cam = None
    pagina = b""
    visao = None  # VisaoEstereo da GXIVISION, definida antes de servir

    def log_message(self, fmt, *args):  # sem log de cada requisição
        pass

    # ---------- respostas ----------

    def _cabecalhos(self, ctype, tamanho, codigo=200):
        self.send_response(codigo)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(tamanho))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def _envia(self, corpo, ctype, codigo=200):
        self._cabecalhos(ctype, len(corpo), codigo)
        self.wfile.write(corpo)

    def _json(self, obj, codigo=200):
        self._envia(
            json.dumps(obj, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            codigo,
        )

    def _erro(self, mensagem, codigo=400):
        self._json({"erro": mensagem}, codigo)

    # ---------- GET ----------

    def do_GET(self):
        url = urlparse(self.path)
        caminho = unquote(url.path)
        q = parse_qs(url.query)
        rotas = {
            "/": self._pagina,
            "/stream.mjpg": self._stream,
            "/api/status": lambda: self._json(self.cam.status()),
            "/api/sessoes": lambda: self._json(self.cam.sessions()),
            "/api/ponto": lambda: self._ponto(q),
            "/api/nuvem": lambda: self._nuvem(q),
            "/api/legenda.png": lambda: self._envia(self.cam.legend_png, "image/png"),
            "/api/instantaneo.jpg": self._instantaneo,
            "/api/estereo.jpg": self._estereo_jpg,
            "/api/calibracao": lambda: self._json(self.cam.ultima_calibracao()),
            "/api/calibracao/comparacao": lambda: self._comparacao(q),
            "/api/passagens": lambda: self._json(esquema.lista(self.cam.gravador.out_dir)),
            "/api/conferencia": lambda: self._json(
                conferencia.pendentes(self.cam.gravador.out_dir)
            ),
        }
        if caminho in rotas:
            return rotas[caminho]()
        if caminho.startswith("/arquivos/"):
            return self._arquivo(caminho[len("/arquivos/") :])
        if caminho.startswith("/static/"):
            return self._estatico(caminho[len("/static/") :])
        self.send_error(404)

    def _estatico(self, rel):
        """Arquivos da pasta static/ (CSS e JavaScript da página)."""
        raiz = os.path.realpath(PASTA_ESTATICA)
        p = os.path.realpath(os.path.join(raiz, rel))
        if not p.startswith(raiz + os.sep) or not os.path.isfile(p):
            return self.send_error(404)
        ctype = CTYPES.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
        with open(p, "rb") as f:
            self._envia(f.read(), ctype)

    def _pagina(self):
        self._envia(self.pagina, "text/html; charset=utf-8")

    def _instantaneo(self):
        if not self.cam.ligada:
            return self._erro("câmera desligada: ligue a câmera primeiro", 409)
        jpg = self.cam.instantaneo_jpg()
        if jpg is None:
            return self._erro("ainda sem quadro", 503)
        self._envia(jpg, "image/jpeg")

    def _estereo_jpg(self):
        """Visão reduzida da GXIVISION (640x180). Só lê a câmera enquanto a página pede."""
        jpg = self.visao.jpeg() if self.visao is not None else None
        if jpg is None:
            return self._erro("ainda sem quadro da GXIVISION", 503)
        self._envia(jpg, "image/jpeg")

    def _ponto(self, q):
        try:
            fx = min(max(float(q.get("fx", ["0.5"])[0]), 0.0), 1.0)
            fy = min(max(float(q.get("fy", ["0.5"])[0]), 0.0), 1.0)
        except ValueError:
            return self._erro("coordenadas inválidas")
        self._json(self.cam.point(fx, fy))

    def _nuvem(self, q):
        try:
            passo = min(max(int(q.get("passo", ["2"])[0]), 1), 4)
        except ValueError:
            return self._erro("passo inválido")
        info, corpo = self.cam.nuvem(passo)
        if info is None:
            return self._erro("ainda sem quadro", 503)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Nuvem", json.dumps(info))
        self.end_headers()
        self.wfile.write(corpo)

    def _comparacao(self, q):
        try:
            larg = float(q.get("largura", ["0"])[0])
            alt = float(q.get("altura", ["0"])[0])
        except ValueError:
            return self._erro("tamanho inválido")
        self._json(self.cam.comparar_calibracoes(larg, alt))

    def _stream(self):
        """Pré-visualização MJPEG. Só é gerada enquanto há um navegador pedindo."""
        cam = self.cam
        if not cam.ligada:
            return self._erro("câmera desligada: ligue a câmera primeiro", 409)
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.close_connection = True
        ultimo = -1
        try:
            while True:
                with cam.cond:
                    cam.viewer_seen = time.time()
                    cam.cond.wait_for(
                        lambda: cam.preview_jpg is not None and cam.preview_seq != ultimo,
                        timeout=1.0,
                    )
                    jpg, seq = cam.preview_jpg, cam.preview_seq
                if jpg is None or seq == ultimo:
                    continue
                ultimo = seq
                self.wfile.write(
                    b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpg)).encode()
                    + b"\r\n\r\n"
                    + jpg
                    + b"\r\n"
                )
        except (BrokenPipeError, ConnectionResetError):
            pass  # navegador fechou a aba

    def _arquivo(self, rel):
        rel = rel.strip("/")
        p = self.cam.safe_path(rel)
        if p is None or not os.path.exists(p):
            return self.send_error(404)
        if os.path.isdir(p):
            return self._listagem(rel, p)
        ctype = CTYPES.get(os.path.splitext(p)[1].lower(), "application/octet-stream")
        # envia em blocos: arquivos grandes não devem ser carregados inteiros na RAM do Pi
        with open(p, "rb") as f:
            self._cabecalhos(ctype, os.path.getsize(p))
            shutil.copyfileobj(f, self.wfile)

    def _listagem(self, rel, pasta):
        itens = []
        for nome in sorted(os.listdir(pasta)):
            href = "/arquivos/" + quote(f"{rel}/{nome}".strip("/"))
            if os.path.isdir(os.path.join(pasta, nome)):
                href += "/"
            itens.append(f'<li><a href="{href}">{html.escape(nome)}</a></li>')
        corpo = (
            "<!doctype html><meta charset='utf-8'>"
            f"<title>{html.escape(rel)}</title>"
            f"<h3>{html.escape(rel)}</h3><p><a href='/'>voltar</a></p>"
            f"<ul>{''.join(itens)}</ul>"
        ).encode("utf-8")
        self._envia(corpo, "text/html; charset=utf-8")

    # ---------- POST ----------

    def do_POST(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        try:
            acoes = {
                "/api/foto": lambda: self._json(
                    {"sessao": self.cam.start(max_frames=1, origem="FOTO")}
                ),
                "/api/gravar/iniciar": lambda: self._json({"sessao": self.cam.start()}),
                "/api/gravar/parar": lambda: self._json({"sessao": self.cam.stop()}),
                "/api/camera/ligar": self._camera_ligar,
                "/api/conferencia": lambda: self._conferencia(q),
                "/api/camera/desligar": self._camera_desligar,
                "/api/referencia": self._referencia,
                "/api/gatilho": lambda: self._gatilho(q),
                "/api/config": lambda: self._config(q),
                "/api/calibracao": lambda: self._calibrar(q),
            }
            if url.path in acoes:
                return acoes[url.path]()
        except RuntimeError as e:
            return self._erro(str(e), 409)
        self.send_error(404)

    def _conferencia(self, q):
        try:
            res = conferencia.confirma(
                self.cam.gravador.out_dir, q.get("passagem", [""])[0], q.get("por", [""])[0]
            )
        except ValueError as e:
            return self._erro(str(e), 400)
        self._json(res)

    def _camera_ligar(self):
        self.cam.ligar()
        self._json({"ligada": self.cam.ligada})

    def _camera_desligar(self):
        self.cam.desligar()
        self._json({"ligada": self.cam.ligada})

    def _referencia(self):
        self.cam.referencia()
        self._json({"ok": True})

    def _gatilho(self, q):
        ativo = q.get("ativo", ["0"])[0] in ("1", "true", "on")
        self.cam.set_gatilho(ativo)
        self._json({"automatico": ativo})

    def _config(self, q):
        nova = self.cam.get_view()
        try:
            if "rot" in q:
                nova["rot"] = int(q["rot"][0])
            if "filtro" in q:
                nova["filtro"] = int(q["filtro"][0])
        except ValueError:
            return self._erro("parâmetro inválido")
        for chave in ("fh", "fv"):
            if chave in q:
                nova[chave] = q[chave][0] in ("1", "true", "on")
        valida = validar_vista(nova)
        if valida is None:
            return self._erro("orientação ou filtro inválido")
        self.cam.set_view(valida)
        self._json(valida)

    def _calibrar(self, q):
        try:
            larg = float(q["largura"][0])
            alt = float(q["altura"][0])
            dist = float(q["distancia"][0])
        except (KeyError, ValueError):
            return self._erro("informe largura, altura e distância em mm")
        if not (0 < larg < 2000 and 0 < alt < 2000 and 50 <= dist <= 5000):
            return self._erro("valores fora do intervalo")
        area = None
        if any(k in q for k in ("x0", "y0", "x1", "y1")):
            try:
                area = tuple(float(q[k][0]) for k in ("x0", "y0", "x1", "y1"))
            except (KeyError, ValueError):
                return self._erro("área inválida")
            x0, y0, x1, y1 = area
            if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                return self._erro("área fora da imagem")
        self._json(self.cam.calibrar(larg, alt, dist, area))
