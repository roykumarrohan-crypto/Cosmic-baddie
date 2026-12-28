"""Single-process dashboard. OAuth tokens never enter cookies, logs, or storage."""

import html
import json
import os
import secrets
from copy import deepcopy
from urllib.parse import urlencode, urlsplit

from aiohttp import web

from .core import allowed
from .settings import AREAS, OPTIONS, change, setting, toggle
from .store import now

API = "https://discord.com/api/v10"
COOKIE = "__Host-cosmic"


def esc(value):
    return html.escape(str(value), quote=True)


def page(title, body):
    return web.Response(
        content_type="text/html",
        text=f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
 <title>{esc(title)} · Cosmic</title><style>
 body{{background:#11101a;color:#f2efff;font:16px/1.6 system-ui;margin:4vh auto;padding:1rem;max-width:860px}}
 a{{color:#c2b8ff}}h1{{font-size:2.3rem;line-height:1.15}}header{{letter-spacing:.15em;color:#b9aaff;font-size:.8rem}}
 section,pre{{background:#211f30;border-radius:14px;padding:1rem;overflow:auto}}
 form{{display:flex;align-items:center;flex-wrap:wrap;gap:.5rem;margin:.6rem 0}}button,input{{font:inherit;border-radius:7px;border:none;padding:.4rem .7rem}}
 button{{cursor:pointer;background:#c3baff;color:#171329}}input{{background:#302d45;color:white;flex:1;min-width:0}}
 label{{width:11rem}}small{{color:#b7b3cb}}details{{margin:1rem 0}}
 </style><header>COSMIC KI BADDIE / V2</header><h1>{esc(title)}</h1>{body}</html>""",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        },
    )


def application(bot, redirect, secret):
    app = web.Application(client_max_size=16 * 1024)
    sessions = {}

    def session(request):
        sid = request.cookies.get(COOKIE, "")
        data = sessions.get(sid, {})
        if data.get("until", 0) <= now():
            return {}
        return data

    def issue(url, **payload):
        for sid in list(sessions):
            if sessions[sid]["until"] <= now():
                del sessions[sid]
        if len(sessions) >= 2048:
            raise web.HTTPServiceUnavailable()
        key = secrets.token_urlsafe(32)
        sessions[key] = payload
        response = web.HTTPFound(
            url, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        )
        response.set_cookie(
            COOKIE,
            key,
            secure=True,
            httponly=True,
            samesite="Lax",
            path="/",
            max_age=payload["until"] - now(),
        )
        return response

    def permitted(g, s, command="dashboard"):
        m = g and g.get_member(s.get("user", 0))
        return m and allowed(m, bot.registry[command], bot.store.config(g.id))

    async def home(request):
        s = session(request)
        if "user" not in s:
            return page(
                "Manage your server", '<a href="/login">Sign in with Discord</a>'
            )
        links = "".join(
            f'<p><a href="/guild/{g.id}">{esc(g.name)}</a> · {g.member_count} members</p>'
            for g in bot.guilds
            if permitted(g, s)
        )
        return page(
            "Your servers",
            (links or "No authorized servers.")
            + f'<form method="post" action="/logout"><input type="hidden" name="csrf" value="{s["csrf"]}"><button>Sign out</button></form>',
        )

    async def login(request):
        state = secrets.token_urlsafe(32)
        query = urlencode(
            dict(
                client_id=bot.application_id,
                response_type="code",
                redirect_uri=redirect,
                scope="identify",
                state=state,
            )
        )
        raise issue(
            "https://discord.com/oauth2/authorize?" + query,
            state=state,
            until=now() + 300,
        )

    async def callback(request):
        s = session(request)
        if (
            "state" not in s
            or request.query.get("state") != s["state"]
            or not request.query.get("code")
        ):
            raise web.HTTPForbidden()
        sessions.pop(request.cookies[COOKIE])
        async with bot.session.post(
            API + "/oauth2/token",
            data=dict(
                client_id=str(bot.application_id),
                client_secret=secret,
                grant_type="authorization_code",
                code=request.query["code"],
                redirect_uri=redirect,
            ),
        ) as res:
            if res.status != 200:
                raise web.HTTPForbidden()
            token = (await res.json())["access_token"]
        async with bot.session.get(
            API + "/users/@me", headers={"Authorization": "Bearer " + token}
        ) as res:
            if res.status != 200:
                raise web.HTTPForbidden()
            uid = int((await res.json())["id"])
        raise issue("/", user=uid, until=now() + 1200, csrf=secrets.token_urlsafe(32))

    async def form(request, s):
        data = await request.post()
        if not s.get("user") or s.get("csrf") != data.get("csrf"):
            raise web.HTTPForbidden()
        return data

    async def logout(request):
        await form(request, session(request))
        sessions.pop(request.cookies[COOKIE])
        raise web.HTTPSeeOther("/")

    async def guild(request):
        g = bot.get_guild(int(request.match_info["gid"]))
        s = session(request)
        if not permitted(g, s):
            raise web.HTTPForbidden()
        c = deepcopy(bot.store.config(g.id))
        hidden = f'<input type="hidden" name="csrf" value="{s["csrf"]}"><input type="hidden" name="version" value="{c["version"]}">'
        if request.method == "POST":
            data = await form(request, s)
            k = data.get("key", "")
            if str(c["version"]) != data.get("version"):
                raise web.HTTPConflict(text="Settings changed. Reload.")
            if k in AREAS:
                command = "feature " + k
                toggle(c, k)
            elif k in OPTIONS:
                command = OPTIONS[k][0] + " " + k
                try:
                    change(c, k, data.get("value", ""))
                except ValueError:
                    raise web.HTTPBadRequest(text="Invalid setting.") from None
            else:
                raise web.HTTPBadRequest()
            if not permitted(g, s, command):
                raise web.HTTPForbidden()
            try:
                await bot.store.apply(g.id, c)
            except ValueError:
                raise web.HTTPConflict() from None
            raise web.HTTPSeeOther(request.path)
        body = f'<a href="/">Servers</a> · {g.member_count} members · version {c["version"]}<h2>Features</h2><section>'
        for k in AREAS:
            body += f'<form method="post">{hidden}<label>{k.title()}</label><button name="key" value="{k}">{"Enable" if k in c.get("disabled", []) else "Disable"}</button></form>'
        body += "</section><h2>Settings</h2><p>Each change creates a rollback version. Use /setup rollback in Discord to review and restore.</p>"
        for group in sorted({x[0] for x in OPTIONS.values()}):
            body += f"<details><summary>{group.title()}</summary><section>"
            for k, (section, _default, _domain, desc) in OPTIONS.items():
                if section != group:
                    continue
                value = setting(c, k)
                if isinstance(value, list):
                    value = ", ".join(map(str, value))
                body += f'<small>{esc(desc)}</small><form method="post">{hidden}<label for="{k}">{k}</label><input id="{k}" name="value" value="{esc(value)}"><button name="key" value="{k}">Save</button></form>'
            body += "</section></details>"
        body += (
            "<details><summary>Role policies and channels</summary><pre>"
            + esc(
                json.dumps(
                    {k: c.get(k, {}) for k in ("staff", "rules", "channels")}, indent=2
                )
            )
            + "</pre></details>"
        )
        return page(g.name, body)

    app.add_routes(
        [
            web.get("/", home),
            web.get("/login", login),
            web.get("/callback", callback),
            web.post("/logout", logout),
            web.get(r"/guild/{gid:\d+}", guild),
            web.post(r"/guild/{gid:\d+}", guild),
        ]
    )
    return app


async def start(bot):
    redirect = os.environ["OAUTH_REDIRECT"]
    url = urlsplit(redirect)
    if url.scheme != "https" or not url.hostname or url.path != "/callback":
        raise ValueError("Use HTTPS with /callback")
    runner = web.AppRunner(
        application(bot, redirect, os.environ["DISCORD_CLIENT_SECRET"]), access_log=None
    )
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "8080"))).start()
    return runner
