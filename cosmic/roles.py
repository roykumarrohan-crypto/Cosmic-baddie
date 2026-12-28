import discord as d
from discord.ext import commands

from .core import (
    Module,
    Refused,
    confirm,
    feature,
    file,
    hierarchy,
    period,
    reply,
    require,
    safe_role,
)
from .panels import publish
from .store import now


def check(g, role, c):
    require(role, "Missing role.")
    safe_role(g.me, role)
    protected = {int(k) for k in c.get("rules", {})}
    for ids in c.get("staff", {}).values():
        protected.update(ids)
    for k in ("dj", "staffvoice", "bypassroles"):
        protected.update(c.get(k, []))
    require(
        role.id not in protected, "This role is reserved for staff or bypass access."
    )


class Roles(Module):
    def install(self):
        for cmd, args, desc in [
            ("give", "member:member role:role", "Assign a basic member role"),
            ("remove", "member:member role:role", "Remove a role from a member"),
            (
                "temporary",
                "member:member role:role duration",
                "Grant a time-limited role",
            ),
            ("bulkadd", "role:role", "Add a role to eligible human members"),
            ("bulkremove", "role:role", "Remove a role from eligible human members"),
            ("create", "name preset?", "Create a member, chat, voice or empty role"),
            ("edit", "role:role name color", "Edit role name and hex color"),
            ("delete", "role:role", "Delete an unmanaged role"),
            ("list", "", "List role IDs and positions"),
            ("info", "role:role", "Inspect membership and permissions"),
        ]:
            self.add(
                "roles",
                "role " + cmd,
                "manage_roles" if cmd not in ("info", "list") else "",
                desc,
                args,
            )
        for cmd in "member bot spotify game status vanity activity level".split():
            self.add(
                "roles",
                "autorole " + cmd,
                "setup",
                "Set "
                + cmd
                + " role"
                + (
                    " using match text or level"
                    if cmd not in ("member", "bot", "spotify")
                    else ""
                ),
                "role:role"
                + (" match" if cmd not in ("member", "bot", "spotify") else ""),
            )
        self.add("roles", "autorole list", "setup", "List role automations")
        self.add(
            "roles", "autorole remove", "setup", "Remove a role automation", "role:role"
        )
        for cmd in ("button", "dropdown", "reaction"):
            self.add(
                "roles",
                "selfrole " + cmd,
                "setup",
                "Post opt-in cosmetic roles using " + cmd,
                "channel:text "
                + ("role:role emoji" if cmd == "reaction" else "role_ids"),
            )
        self.add(
            "roles",
            "selfrole toggle",
            "",
            "Toggle a published cosmetic role",
            "role_id",
        )
        self.add(
            "roles",
            "selfrole revoke",
            "setup",
            "Unpublish a cosmetic role",
            "role:role",
        )

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        a = ctx.author
        role = kw.get("role")
        group, cmd = path.split()
        if group == "autorole":
            if cmd == "list":
                return await reply(
                    ctx, file=file(await self.db.items(g.id, "auto"), "roles.json")
                )
            if cmd == "remove":
                await self.db.delete(g.id, "auto", role.id)
            else:
                check(g, role, self.cfg(g))
                if cmd == "level":
                    require(int(kw["match"]) >= 1, "Use a positive level.")
                await self.db.put(
                    g.id, "auto", role.id, [cmd, kw.get("match", "").lower()]
                )
        elif group == "selfrole":
            if cmd == "revoke":
                await self.db.delete(g.id, "opt", role.id)
            elif cmd == "toggle":
                rid = int(kw["role_id"])
                require(await self.db.get(g.id, "opt", rid), "Role unavailable.")
                await self.assign(a, g.get_role(rid))
            else:
                ch = kw["channel"]
                if cmd == "reaction":
                    check(g, role, self.cfg(g))
                    msg = await ch.send(f"React {kw['emoji']} to join {role.name}.")
                    await msg.add_reaction(kw["emoji"])
                    await self.db.put(g.id, "react", msg.id, [kw["emoji"], role.id])
                    roles = [role]
                else:
                    roles = [g.get_role(int(k)) for k in kw["role_ids"].split(",")]
                    for r in roles:
                        check(g, r, self.cfg(g))
                    await publish(
                        self.db,
                        ch,
                        "Pick your roles",
                        {
                            f"{n + 1} • {r.name[:70]}": [
                                "selfrole toggle",
                                dict(role_id=str(r.id)),
                            ]
                            for n, r in enumerate(roles)
                        },
                        cmd == "dropdown",
                    )
                for r in roles:
                    await self.db.put(g.id, "opt", r.id, True)
        elif cmd == "list":
            return await reply(
                ctx,
                "\n".join(
                    f"{r.position} • {r.name} • {r.id}" for r in reversed(g.roles)
                ),
            )
        elif cmd == "info":
            return await reply(
                ctx,
                f"{role.name} • {role.id} • {len(role.members)} members\n"
                + ", ".join(k for k, v in role.permissions if v),
            )
        elif cmd == "create":
            presets = {
                "empty": {},
                "chat": dict(send_messages=True, read_message_history=True),
                "voice": dict(connect=True, speak=True),
                "member": dict(send_messages=True, connect=True, speak=True),
            }
            preset = kw["preset"] or "empty"
            require(preset in presets, "Use member, voice, chat or empty.")
            role = await g.create_role(
                name=kw["name"],
                permissions=d.Permissions(**presets[preset]),
                reason=str(a.id),
            )
        else:
            if cmd.startswith("bulk") or cmd == "delete":
                await confirm(ctx, f"{cmd} • {role.name} across this server?")
                a = ctx.author
                role = g.get_role(role.id)
                require(role)
            safe_role(a, role, cmd not in ("edit", "delete", "remove", "bulkremove"))
            if cmd in ("give", "temporary", "bulkadd"):
                check(g, role, self.cfg(g))
                require(
                    role.permissions <= a.guild_permissions,
                    "Role exceeds your own permissions.",
                )
            if cmd == "delete":
                await role.delete(reason=str(a.id))
            elif cmd == "edit":
                await role.edit(
                    name=kw["name"],
                    colour=d.Colour(int(kw["color"].lstrip("#"), 16)),
                    reason=str(a.id),
                )
            else:
                count = 0
                for m in g.members if cmd.startswith("bulk") else [kw["member"]]:
                    if cmd.startswith("bulk") and (
                        m.bot
                        or m.id in (a.id, g.owner_id)
                        or m.top_role >= g.me.top_role
                        or (a.id != g.owner_id and m.top_role >= a.top_role)
                    ):
                        continue
                    hierarchy(a, m)
                    if cmd.endswith("remove"):
                        if role not in m.roles:
                            continue
                        await m.remove_roles(role, reason=str(a.id))
                    else:
                        if role in m.roles:
                            continue
                        if cmd == "temporary":
                            await self.db.put(
                                g.id,
                                "temp",
                                f"{m.id}:{role.id}",
                                now() + period(kw["duration"]),
                            )
                        await m.add_roles(role, reason=str(a.id))
                    count += 1
                return await reply(
                    ctx,
                    await self.case(g, a, role.id, path, f"{count} members affected"),
                )
        await reply(ctx, "Role settings updated.")

    async def assign(self, m, r, enable=None):
        check(m.guild, r, self.cfg(m.guild))
        if enable is None:
            enable = r not in m.roles
        if enable != (r in m.roles):
            await (m.add_roles if enable else m.remove_roles)(
                r, reason="Role automation"
            )

    async def apply_auto(self, m, mode, level=None):
        if not feature(self.cfg(m.guild), "roles"):
            return
        for key, (kind, match) in (await self.db.items(m.guild.id, "auto")).items():
            if mode == "join":
                if kind != ("bot" if m.bot else "member"):
                    continue
                on = True
            elif mode == "level":
                if kind != "level" or int(match) > level:
                    continue
                on = True
            else:
                if kind in ("member", "bot", "level"):
                    continue
                on = any(
                    (kind == "spotify" and isinstance(act, d.Spotify))
                    or (
                        kind != "spotify"
                        and (
                            kind == "activity"
                            or kind == "game"
                            and act.type == d.ActivityType.playing
                            or kind in ("vanity", "status")
                            and act.type == d.ActivityType.custom
                        )
                        and match in str(act.name or getattr(act, "state", "")).lower()
                    )
                    for act in m.activities
                )
            try:
                await self.assign(m, m.guild.get_role(int(key)), on)
            except (Refused, d.HTTPException):
                continue

    @commands.Cog.listener()
    async def on_member_join(self, m):
        await self.apply_auto(m, "join")

    @commands.Cog.listener()
    async def on_presence_update(self, before, after):
        if before.activities != after.activities and not after.bot:
            await self.apply_auto(after, "presence")

    async def reaction(self, p, on):
        from .core import allowed

        g = self.bot.get_guild(p.guild_id or 0)
        m = g and g.get_member(p.user_id)
        if (
            not m
            or m.bot
            or not allowed(
                m,
                self.bot.registry["selfrole toggle"],
                self.cfg(g),
                g.get_channel(p.channel_id),
            )
        ):
            return
        rec = await self.db.get(g.id, "react", p.message_id)
        if rec and str(p.emoji) == rec[0] and await self.db.get(g.id, "opt", rec[1]):
            try:
                await self.assign(m, g.get_role(rec[1]), on)
            except Refused:
                pass

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, p):
        await self.reaction(p, True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, p):
        await self.reaction(p, False)

    async def tick(self, g):
        for key, expiry in (await self.db.items(g.id, "temp")).items():
            if expiry > now():
                continue
            uid, rid = map(int, key.split(":"))
            m, r = g.get_member(uid), g.get_role(rid)
            if m and r and r in m.roles:
                await m.remove_roles(r, reason="Temporary role expired")
            await self.db.delete(g.id, "temp", key)
