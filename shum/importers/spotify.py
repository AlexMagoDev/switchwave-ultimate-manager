"""Spotify playlists through the official Web API — metadata only (title, artists, album,
duration, ISRC). No audio is ever requested or downloaded.

Rules confirmed on developer.spotify.com (February/March/July 2026 changes, see SOURCES.md):
- songs of a playlist: GET /v1/playlists/{id}/items (old /tracks was removed); each entry has
  `item` (older answers: `track`);
- only for playlists the logged-in user owns or collaborates on (403 otherwise), so the user
  logs in (Authorization Code with PKCE: no client secret is needed or stored);
- the app is the user's own (developer.spotify.com, Development Mode needs Premium on the
  owner account); loopback redirect must be an IP: http://127.0.0.1:8765/callback.
The refresh token is stored encrypted (core/secrets.py, Windows DPAPI).
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import re
import secrets as pysecrets
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass

from ..core.secrets import delete_secret, load_secret, save_secret
from ..matching.identify import TrackQuery, parse_track
from ..providers.http import HttpError, RateLimiter, get_json, post_form

AUTH_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1/"
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://127.0.0.1:{REDIRECT_PORT}/callback"
SCOPES = "playlist-read-private playlist-read-collaborative"
SECRET_NAME = "spotify_refresh_token"
_LIMITER = RateLimiter(0.2)

_ID = re.compile(r"^[A-Za-z0-9]{22}$")


class SpotifyError(Exception):
    """Message in Portuguese, shown to the user."""


KIND_PT = {"playlist": "Playlist", "album": "Álbum", "track": "Música"}


def spotify_link(text: str) -> tuple[str, str]:
    """('playlist'|'album'|'track', id) from a link (open.spotify.com[/intl-pt]/album/<id>?si=…), a URI
    (spotify:track:<id>) or a bare id (taken as a playlist, as before)."""
    t = (text or "").strip()
    m = re.search(r"(playlist|album|track)[/:]([A-Za-z0-9]{22})(?![A-Za-z0-9])", t)
    if m:
        return m.group(1), m.group(2)
    if _ID.match(t):
        return "playlist", t
    raise SpotifyError("Link do Spotify não reconhecido: cole o link de uma playlist, álbum ou música "
                       "(open.spotify.com/…)")


def playlist_id(text: str) -> str:
    kind, sid = spotify_link(text)
    if kind != "playlist":
        raise SpotifyError("Link de playlist do Spotify não reconhecido")
    return sid


# Shown before the user turns the Spotify login on (Settings, or a playlist with more than 100 songs).
LOGIN_TERMS = (
    "Antes de usar o login do Spotify, leia:\n\n"
    "• Use uma conta do Spotify criada só para isso, nunca a sua conta principal.\n"
    "• O Spotify pode restringir, suspender ou banir contas ligadas a programas de terceiros.\n"
    "• O login precisa de um app de desenvolvedor do Spotify (Client ID), e o Spotify exige Premium na conta dona "
    "desse app.\n"
    "• O SwitchWave é um programa independente, sem nenhuma ligação com o Spotify. O login é opcional e usado por "
    "sua conta e risco: o SwitchWave e seus autores não se responsabilizam por restrições, suspensões, banimentos "
    "ou qualquer outra ação do Spotify sobre a conta usada.\n\n"
    "Sem conta nenhuma: exporte a playlist para CSV e use \"Abrir lista\".")


@dataclass
class Playlist:
    id: str
    name: str
    owner: str
    tracks: list[TrackQuery]
    skipped: int = 0  # podcasts episodes, local files…
    kind: str = "playlist"
    truncated: bool = False  # public page: only the first 100 tracks of a playlist
    cover_url: str = ""  # image on Spotify's CDN, shown on the import page
    cover: bytes = b""


def _pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(pysecrets.token_bytes(64)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


class _Callback(http.server.BaseHTTPRequestHandler):
    result: dict = {}

    def do_GET(self):  # noqa: N802
        url = urllib.parse.urlparse(self.path)
        if url.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return
        q = dict(urllib.parse.parse_qsl(url.query))
        type(self).result.update(q)
        ok = "code" in q
        body = ("<h2>Pronto! Pode voltar ao SwitchWave.</h2>" if ok else
                "<h2>O Spotify não autorizou o acesso.</h2><p>Volte ao programa e tente de novo.</p>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<html><body style='font-family:sans-serif'>{body}</body></html>".encode())

    def log_message(self, *a):  # silence
        pass


class SpotifyClient:
    def __init__(self, client_id: str):
        self.client_id = (client_id or "").strip()
        self._token = ""
        self._expires = 0.0

    @property
    def connected(self) -> bool:
        return bool(load_secret(SECRET_NAME))

    def disconnect(self) -> None:
        delete_secret(SECRET_NAME)
        self._token = ""

    # ---------------------------------------------------------------- login

    def login(self, timeout: float = 300, cancel=None, open_browser=webbrowser.open) -> None:
        """Opens the Spotify login page in the browser and waits for the redirect."""
        if not re.fullmatch(r"[0-9a-fA-F]{32}", self.client_id):
            raise SpotifyError("Client ID do Spotify inválido (32 letras/números). Veja Configurações.")
        verifier, challenge = _pkce()
        state = pysecrets.token_urlsafe(16)
        handler = type("Cb", (_Callback,), {"result": {}})
        try:
            server = http.server.HTTPServer(("127.0.0.1", REDIRECT_PORT), handler)
        except OSError:
            raise SpotifyError(f"A porta {REDIRECT_PORT} está em uso; feche outro programa e tente de novo") from None
        server.timeout = 0.5
        params = {"client_id": self.client_id, "response_type": "code", "redirect_uri": REDIRECT_URI,
                  "code_challenge_method": "S256", "code_challenge": challenge, "scope": SCOPES, "state": state}
        open_browser(AUTH_URL + "?" + urllib.parse.urlencode(params))
        deadline = time.time() + timeout
        try:
            while not handler.result and time.time() < deadline and not (cancel and cancel()):
                server.handle_request()
        finally:
            server.server_close()
        res = handler.result
        if not res:
            raise SpotifyError("Tempo esgotado esperando o login no Spotify")
        if res.get("state") != state:
            raise SpotifyError("Resposta de login inválida (state não confere)")
        if "code" not in res:
            raise SpotifyError(f"O Spotify recusou o acesso: {res.get('error', 'desconhecido')}")
        tok = self._token_request({"grant_type": "authorization_code", "code": res["code"],
                                   "redirect_uri": REDIRECT_URI, "client_id": self.client_id,
                                   "code_verifier": verifier})
        if not tok.get("refresh_token"):
            raise SpotifyError("O Spotify não devolveu o token de acesso")

    def _token_request(self, form: dict) -> dict:
        try:
            tok = post_form(TOKEN_URL, form)
        except HttpError as e:
            if e.code in (400, 401):
                delete_secret(SECRET_NAME)
                raise SpotifyError("Login do Spotify expirou ou foi recusado; conecte de novo") from None
            raise SpotifyError(f"Spotify indisponível: {e}") from None
        self._token = tok.get("access_token", "")
        self._expires = time.time() + int(tok.get("expires_in") or 3600) - 60
        if tok.get("refresh_token"):
            save_secret(SECRET_NAME, tok["refresh_token"])
        return tok

    def _access(self) -> str:
        if self._token and time.time() < self._expires:
            return self._token
        refresh = load_secret(SECRET_NAME)
        if not refresh:
            raise SpotifyError("Conecte sua conta do Spotify primeiro")
        self._token_request({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": self.client_id})
        return self._token

    def _get(self, path_or_url: str) -> dict:
        url = path_or_url if path_or_url.startswith("https://") else API + path_or_url
        if not url.startswith(API):
            raise SpotifyError("Endereço inesperado na resposta do Spotify")
        try:
            return get_json(url, _LIMITER, headers={"Authorization": f"Bearer {self._access()}"}, retries=3)
        except HttpError as e:
            if e.code == 403:
                raise SpotifyError("O Spotify só libera as músicas de playlists suas ou em que você colabora. "
                                   "Para a playlist de outra pessoa, adicione as músicas a uma playlist sua "
                                   "(ou exporte para CSV) e importe essa.") from None
            if e.code == 404:
                raise SpotifyError("Não encontrado no Spotify (link errado, ou item apagado ou indisponível)") from None
            if e.code == 401:
                self._token = ""
                raise SpotifyError("Login do Spotify expirou; tente de novo") from None
            raise SpotifyError(f"Spotify indisponível: {e}") from None

    # ---------------------------------------------------------------- reading

    def read(self, link: str, progress=None, cancel=None) -> Playlist:
        """Playlist, album or single track, from whatever link the user pasted."""
        kind, sid = spotify_link(link)
        if kind == "album":
            return self.album(sid, progress, cancel)
        if kind == "track":
            return self.track(sid)
        return self.playlist(sid, progress, cancel)

    def album(self, aid: str, progress=None, cancel=None) -> Playlist:
        # GET /albums/{id} and /albums/{id}/tracks stay available in Development Mode (Feb/2026 changelog);
        # album tracks come without album/ISRC, so those are filled from the album.
        al = self._get(f"albums/{aid}")
        artists = ", ".join(a.get("name", "") for a in al.get("artists") or [] if isinstance(a, dict))
        year = str(al.get("release_date") or "")[:4]
        tracks: list[TrackQuery] = []
        skipped = 0
        page = al.get("tracks") or {}
        while True:
            for tr in page.get("items") or []:
                if isinstance(tr, dict):
                    tr = dict(tr, album={"name": al.get("name", ""), "release_date": al.get("release_date", "")})
                t = parse_spotify_item({"item": tr})
                if t:
                    tracks.append(t)
                else:
                    skipped += 1
            if progress:
                progress(len(tracks) + skipped, int(page.get("total") or 0))
            nxt = page.get("next") or ""
            if not nxt or (cancel and cancel()):
                break
            page = self._get(nxt)
        pl = Playlist(aid, al.get("name", ""), artists, tracks, skipped, "album")
        pl.cover_url = ((al.get("images") or [{}])[0] or {}).get("url", "")
        return pl

    def track(self, tid: str) -> Playlist:
        tr = self._get(f"tracks/{tid}")
        t = parse_spotify_item({"item": tr})
        return Playlist(tid, tr.get("name", ""), ", ".join(a.get("name", "") for a in tr.get("artists") or []
                                                           if isinstance(a, dict)), [t] if t else [],
                        0 if t else 1, "track")

    def playlist(self, link: str, progress=None, cancel=None) -> Playlist:
        pid = playlist_id(link)
        meta = self._get(f"playlists/{pid}?fields=name,owner(display_name,id),images")
        tracks: list[TrackQuery] = []
        skipped = 0
        url = f"playlists/{pid}/items?limit=50&offset=0"
        while url:
            if cancel and cancel():
                break
            page = self._get(url)
            for entry in page.get("items") or []:
                t = parse_spotify_item(entry)
                if t:
                    tracks.append(t)
                else:
                    skipped += 1
            if progress:
                progress(len(tracks) + skipped, int(page.get("total") or 0))
            url = page.get("next") or ""
        owner = meta.get("owner") or {}
        pl = Playlist(pid, meta.get("name", ""), owner.get("display_name") or owner.get("id", ""), tracks, skipped)
        pl.cover_url = ((meta.get("images") or [{}])[0] or {}).get("url", "")
        return pl


def parse_spotify_item(entry: dict) -> TrackQuery | None:
    if not isinstance(entry, dict):
        return None
    tr = entry.get("item") or entry.get("track")
    if not isinstance(tr, dict) or tr.get("type", "track") != "track" or not tr.get("name"):
        return None
    artists = [a.get("name", "") for a in tr.get("artists") or [] if isinstance(a, dict)]
    album = (tr.get("album") or {}).get("name", "") if isinstance(tr.get("album"), dict) else ""
    isrc = (tr.get("external_ids") or {}).get("isrc", "") if isinstance(tr.get("external_ids"), dict) else ""
    q = parse_track(tr["name"], artists, album, int(tr.get("duration_ms") or 0), isrc)
    al = tr.get("album") if isinstance(tr.get("album"), dict) else {}
    q.year = str(al.get("release_date") or "")[:4]
    imgs = [i for i in al.get("images") or [] if isinstance(i, dict) and i.get("url")]
    if imgs:
        q.art_url = min(imgs, key=lambda i: abs((i.get("width") or 300) - 300))["url"]
    if isinstance(tr.get("id"), str) and _ID.match(tr["id"]):
        q.source_id = f"spotify:track:{tr['id']}"
        q.link = f"https://open.spotify.com/track/{tr['id']}"
    return q
