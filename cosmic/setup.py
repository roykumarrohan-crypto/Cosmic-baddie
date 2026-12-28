from copy import deepcopy

import discord as d

from .core import Module, Refused, allowed, confirm, file, reply, require, trusted
from .settings import (
    AREAS,
    CHANNELS,
    OPTIONS,
    POSITIONS,
    PRIVATE,
    change,
    permission,
    setting,
    suggest,
    toggle,
)

TITLES = [
    "Server preferences",
    "Staff positions",
    "Command access",
    "Destination channels",
    "Features and settings",
    "Review and apply",
]


class Form(d.ui.Modal):
    def __init__(self, panel, title, fields, action):
        super().__init__(title=title)
        self.panel = panel
        self.action = action
        for label, value in fields:
            self.add_item(
                d.ui.TextInput(
                    label=label, default=str(value), required=False, max_length=1500
                )
            )

    async def on_submit(self, i):
        await self.panel.update(
            i, self.action, *[f.value.strip() for f in self.children]
        )


class Wizard(d.ui.View):
    def __init__(self, mod, g, uid, draft, dm=False):
        self.dm = dm
        super().__init__(timeout=900)
        self.mod, self.g, self.uid = mod, g, uid
        self.data = draft
        self.c = draft["settings"]
        self.step = draft["step"]
        self.key = str(uid)
        self.build()

    def build(self):
        self.clear_items()
        n = self.step

        def button(label, action, row=3, style=d.ButtonStyle.secondary):
            b = d.ui.Button(label=label, row=row, style=style)
            b.callback = action
            self.add_item(b)

        def menu(items, placeholder, action, row=0):
            s = d.ui.Select(
                placeholder=placeholder,
                options=[d.SelectOption(label=x) for x in items],
                row=row,
            )

            async def choose(i):
                await self.update(i, action, s.values[0])

            s.callback = choose
            self.add_item(s)

        def form(title, fields, action):
            async def show(i):
                await i.response.send_modal(Form(self, title, fields, action))

            button(title, show, 2)

        if n == 0:
            form(
                "Edit preferences",
                [
                    (k, setting(self.c, k))
                    for k in ("prefix", "language", "timezone", "preset", "tone")
                ],
                "general",
            )
        if n in (1, 2):
            if n == 1:
                menu(POSITIONS, "Choose a position first", "position")
                form("Custom position", [("Position name", "")], "position")
            s = d.ui.RoleSelect(
                placeholder="Select roles for this position"
                if n == 1
                else "Select one role to configure",
                max_values=20 if n == 1 else 1,
                row=1,
            )

            async def roles(i):
                await self.update(i, "roles", *[x.id for x in s.values])

            s.callback = roles
            if n == 2:
                menu(AREAS, "Allow a category for the selected role", "category")
                form(
                    "Edit access",
                    [
                        ("allow / deny / copy / remove / reset", "allow"),
                        ("Commands, @category or source role ID", ""),
                    ],
                    "access",
                )
                button("Preview role", lambda i: self.update(i, "preview"), 2)
            if self.dm:
                form("Select roles", [("Comma-separated role IDs", "")], "roleids")
            else:
                self.add_item(s)
        if n == 3:
            menu(CHANNELS, "Select destination purpose", "purpose")
            s = d.ui.ChannelSelect(
                channel_types=[d.ChannelType.text],
                placeholder="Choose an existing channel",
                row=1,
            )

            async def selected(i):
                await self.update(i, "channel", s.values[0].id)

            s.callback = selected
            if self.dm:
                form("Select channel", [("Channel ID", "")], "channelid")
            else:
                self.add_item(s)
            button("Create on apply", lambda i: self.update(i, "channel", "create"), 2)
            button("Clear", lambda i: self.update(i, "channel", None), 2)
        if n == 4:
            menu(AREAS, "Toggle a feature", "toggle")
            form("Customize", [("Option name", ""), ("Value", "")], "option")
        if n == 5:
            button(
                "Confirm and apply",
                lambda i: self.update(i, "apply"),
                2,
                d.ButtonStyle.success,
            )
        if n > 0:
            button("Back", lambda i: self.update(i, "move", -1))
        if n < 5:
            button(
                "Next", lambda i: self.update(i, "move", 1), style=d.ButtonStyle.primary
            )
        button("Full summary", lambda i: self.update(i, "summary"))
        button("Reference", lambda i: self.update(i, "reference"))

    def render(self):
        c = self.c
        info = [
            f"Prefix {setting(c, 'prefix')} • {setting(c, 'language')} • {setting(c, 'timezone')} • {setting(c, 'tone')}\nChoose custom or sqs. SQS suggests editable grants when adding staff.",
            f"Position • {self.data.get('position', 'Select one')}\n{c.get('staff', {})}\nStaff labels never grant native permissions or authorize setup.",
            f"Role • {self.data.get('role', 'Select one')}\n{c.get('rules', {}).get(str(self.data.get('role')), {})}\nAn allow list restricts that command to listed roles. Deny wins. Native permissions still apply.",
            f"Purpose • {self.data.get('purpose', 'Select one')}\n{c.get('channels', {})}\nCheck existing channel privacy before applying.",
            f"Disabled • {c.get('disabled', [])}\nReference lists all option names.",
            f"Review the attached configuration before confirming. This replaces version {c['version']} and creates requested channels. Backups cover settings only.\n{c.get('channels', {})}",
        ]
        return d.Embed(
            title=f"Cosmic • {self.step + 1}/6  {TITLES[self.step]}",
            description=info[self.step][:3800],
            color=0x9476FF,
        )

    def summary(self):
        return file({**{k: setting(self.c, k) for k in OPTIONS}, **self.c})

    async def interaction_check(self, i):
        return (
            i.user.id == self.uid
            and trusted(self.g.get_member(self.uid), self.mod.cfg(self.g))
            if self.g.get_member(self.uid)
            else False
        )

    async def update(self, i, a, *args):
        await i.response.defer()
        async with self.mod.bot.locks[self.g.id]:
            try:
                require(await self.interaction_check(i))
                db = self.mod.db
                require(
                    await db.get(self.g.id, "draft", self.key) == self.data,
                    "Draft changed. Reopen /setup edit.",
                )
                old = deepcopy(self.data)
                c = self.c
                reg = self.mod.bot.registry
                if a == "summary":
                    return await i.followup.send(file=self.summary(), ephemeral=True)
                if a == "reference":
                    return await i.followup.send(
                        file=file(
                            "\n".join(
                                [f"{k} ({v[1]}) • {v[3]}" for k, v in OPTIONS.items()]
                                + [
                                    f"@{s.area} • {p} • {s.perm or 'public'}"
                                    for p, s in reg.items()
                                ]
                            ),
                            "reference.txt",
                        ),
                        ephemeral=True,
                    )
                if a == "general":
                    for k, v in zip(
                        ("prefix", "language", "timezone", "preset", "tone"),
                        args,
                        strict=False,
                    ):
                        change(c, k, v)
                if a in ("position", "purpose"):
                    require(args[0] and len(args[0]) <= 50, "Choose a short name.")
                    self.data[a] = args[0]
                if a == "roleids":
                    args = [int(k) for k in args[0].split(",")]
                    require(
                        len(args) <= (20 if self.step == 1 else 1)
                        and all(self.g.get_role(k) for k in args),
                        "Choose valid server roles.",
                    )
                    a = "roles"
                if a == "channelid":
                    args = [int(args[0])]
                    require(
                        isinstance(self.g.get_channel(args[0]), d.TextChannel),
                        "Choose a server text channel.",
                    )
                    a = "channel"
                if a == "roles":
                    require(self.g.id not in args, "Choose a staff role.")
                    if self.step == 1:
                        pos = self.data.get("position")
                        require(pos, "Select a position first.")
                        c.setdefault("staff", {})[pos] = list(args)
                        if setting(c, "preset") == "sqs":
                            suggest(c, reg, pos, args)
                    else:
                        self.data["role"] = args[0]
                if a in ("category", "access", "preview"):
                    rid = self.data.get("role")
                    role = self.g.get_role(rid or 0)
                    require(role, "Choose a role first.")
                    if a == "preview":
                        from types import SimpleNamespace

                        m = SimpleNamespace(
                            id=-1,
                            guild=self.g,
                            roles=[self.g.default_role, role],
                            guild_permissions=d.Permissions.all()
                            if role.permissions.administrator
                            else role.permissions | self.g.default_role.permissions,
                        )
                        return await i.followup.send(
                            file=file(
                                "\n".join(
                                    p for p, s in reg.items() if allowed(m, s, c)
                                ),
                                "guild-access.txt",
                            ),
                            ephemeral=True,
                        )
                    permission(
                        c,
                        reg,
                        rid,
                        *(("allow", "@" + args[0]) if a == "category" else args),
                    )
                if a == "channel":
                    purpose = self.data.get("purpose")
                    require(purpose, "Select a purpose first.")
                    c.setdefault("channels", {})[purpose] = args[0]
                if a == "toggle":
                    toggle(c, *args)
                if a == "option":
                    change(c, *args)
                if a == "move":
                    self.data["step"] += args[0]
                if a == "apply":
                    require(self.step == 5)
                    require(
                        c["version"] == self.mod.cfg(self.g)["version"],
                        "Live settings changed. Use /setup discard and start again.",
                    )
                    for purpose, value in c.get("channels", {}).items():
                        if value == "create":
                            overwrites = {
                                self.g.me: d.PermissionOverwrite(
                                    view_channel=True, send_messages=True
                                )
                            }
                            if purpose in PRIVATE:
                                overwrites[self.g.default_role] = d.PermissionOverwrite(
                                    view_channel=False
                                )
                            ch = await self.g.create_text_channel(
                                "cosmic-" + purpose,
                                overwrites=overwrites,
                                reason=f"Setup by {self.uid}",
                            )
                            c["channels"][purpose] = ch.id
                            await db.put(self.g.id, "draft", self.key, self.data)
                            old = deepcopy(self.data)
                        elif value:
                            dest = self.g.get_channel(value)
                            require(dest, "A selected channel is missing.")
                            require(
                                purpose not in PRIVATE
                                or not dest.permissions_for(
                                    self.g.default_role
                                ).view_channel,
                                "Select a private channel for " + purpose,
                            )
                    self.c = await db.apply(self.g.id, c)
                    await db.delete(self.g.id, "draft", self.key)
                    self.stop()
                    try:
                        status = await self.mod.bot.sync_commands()
                    except d.HTTPException:
                        status = "Sync failed. Retry /setup sync."
                    return await i.edit_original_response(
                        content=f"Applied version {self.c['version']}. {status} Review private channel access.",
                        embed=None,
                        view=None,
                        attachments=[self.summary()],
                    )
                await db.put(self.g.id, "draft", self.key, self.data)
                self.step = self.data["step"]
                self.build()
                await i.edit_original_response(
                    embed=self.render(),
                    view=self,
                    attachments=[self.summary()] if self.step == 5 else [],
                )
            except (ValueError, d.HTTPException) as e:
                if "old" in locals():
                    self.data = old
                    self.c = old["settings"]
                await i.followup.send(
                    str(e)[:500]
                    if isinstance(e, Refused)
                    else "Check input and permissions. Reopen /setup edit to resume.",
                    ephemeral=True,
                )


class Setup(Module):
    def install(self):
        for cmd, fields, desc in [
            ("start", "", "Open or resume the setup wizard"),
            ("edit", "", "Edit a saved draft"),
            ("status", "", "Show current version and draft progress"),
            ("export", "", "Download active settings"),
            ("discard", "", "Discard your pending draft"),
            ("reset", "", "Stage default settings for review"),
            ("rollback", "version:int", "Review a previous configuration"),
            ("backups", "", "List available versions"),
            ("sync", "", "Synchronize application commands"),
            (
                "authorize",
                "member:member",
                "Authorize a native administrator for setup",
            ),
            ("revoke", "member:member", "Revoke setup authorization"),
            ("disable", "command", "Disable one command path"),
            ("enable", "command", "Enable one command path"),
        ]:
            self.add(
                "configuration",
                "setup " + cmd,
                "owner" if cmd in ("authorize", "revoke") else "setup",
                desc,
                fields,
            )
        self.add(
            "configuration",
            "commandrole",
            "setup",
            "Edit a role allow or deny list, copy or reset access",
            "role:role operation commands?",
        )
        for key, (group, _default, domain, desc) in OPTIONS.items():
            self.add(
                "configuration",
                group + " " + key,
                "setup",
                desc,
                "value:"
                + (
                    "bool"
                    if domain is bool
                    else "int"
                    if isinstance(domain, tuple)
                    else "str"
                ),
            )
        for k in AREAS:
            self.add(
                "configuration",
                "feature " + k,
                "setup",
                "Enable or disable " + k,
                "enabled:bool",
            )
        for k in CHANNELS:
            self.add(
                "configuration",
                "destination " + k,
                "setup",
                "Set or clear the " + k + " destination",
                "channel?:text",
            )

    async def handle(self, ctx, path, **args):
        g = ctx.guild
        uid = ctx.author.id
        c = deepcopy(self.cfg(g))
        cmd = path.split()[-1]
        draft = await self.db.get(g.id, "draft", uid)
        if cmd == "status":
            return await reply(
                ctx,
                f"Version {c['version']} • draft step {draft['step'] + 1 if draft else 'none'}",
            )
        if cmd == "sync":
            return await reply(ctx, await self.bot.sync_commands())
        if cmd == "export":
            return await reply(ctx, file=file(c))
        if cmd == "backups":
            return await reply(
                ctx, "Versions • " + ", ".join(await self.db.items(g.id, "backup"))
            )
        if cmd == "discard":
            await self.db.delete(g.id, "draft", uid)
            return await reply(ctx, "Draft discarded.")
        if cmd in ("start", "edit", "rollback", "reset"):
            if cmd in ("rollback", "reset"):
                if draft:
                    await confirm(ctx, "Replace your pending draft?")
                previous = (
                    {}
                    if cmd == "reset"
                    else await self.db.get(g.id, "backup", args["version"])
                )
                require(previous is not None, "Unknown version.")
                c = {**previous, "admins": c.get("admins", []), "version": c["version"]}
                draft = None
            draft = draft or {"step": 0, "settings": c}
            await self.db.put(g.id, "draft", uid, draft)
            view = Wizard(self, g, uid, draft, dm=not ctx.interaction)
            return await reply(
                ctx,
                embed=view.render(),
                view=view,
                **({"file": view.summary()} if view.step == 5 else {}),
            )
        if cmd in ("authorize", "revoke"):
            member = args["member"]
            admins = set(c.get("admins", []))
            if cmd == "authorize":
                require(
                    member.guild_permissions.administrator and not member.bot,
                    "Choose a native administrator.",
                )
                admins.add(member.id)
            else:
                admins.discard(member.id)
            c["admins"] = sorted(admins)
        elif cmd in ("disable", "enable"):
            p = args["command"]
            require(
                p in self.bot.registry
                and self.bot.registry[p].perm not in ("setup", "owner"),
                "Unknown or protected command.",
            )
            blocked = set(c.get("blocked", []))
            (blocked.add if cmd == "disable" else blocked.discard)(p)
            c["blocked"] = sorted(blocked)
        elif path == "commandrole":
            require(not args["role"].is_default(), "Select a staff role.")
            permission(
                c,
                self.bot.registry,
                args["role"].id,
                args["operation"],
                args["commands"] or "",
            )
        elif path.startswith("feature "):
            if (cmd in c.get("disabled", [])) == args["enabled"]:
                toggle(c, cmd)
        elif path.startswith("destination "):
            require(
                not args["channel"]
                or cmd not in PRIVATE
                or not args["channel"].permissions_for(g.default_role).view_channel,
                "Select a private staff channel.",
            )
            c.setdefault("channels", {})[cmd] = getattr(args["channel"], "id", None)
        else:
            change(c, cmd, args["value"])
        await confirm(
            ctx, f"Apply {path} • " + str(args)[:900] + "? A backup will be saved."
        )
        saved = await self.db.apply(g.id, c)
        await reply(ctx, f"Saved version {saved['version']}.")
