from copy import deepcopy
from types import SimpleNamespace

import discord as d

from .core import Module, allowed, authorize, feature, file, reply, require
from .settings import AREAS
from .setup import Wizard

SECTIONS = {
    "Server overview": None,
    "Moderation": "moderation",
    "Security": "security",
    "Role management": "roles",
    "Command permissions": "configuration",
    "Tickets": "tickets",
    "Voice management": "voice",
    "Leveling": "levels",
    "Automation": "automation",
    "Notifications": "notifications",
    "Database and backups": "configuration",
    "Server configuration": "configuration",
}
EXAMPLES = {
    "member": "@member",
    "user_id": "123456789012345678",
    "duration": "10m",
    "delay": "1h",
    "role": "@role",
    "staff": "@support",
    "channel": "#general",
    "hub": "Lobby",
    "expression": "2+3",
    "limit": "20",
    "amount": "30",
    "seconds": "5",
    "category": '"General support"',
    "track": "[attach audio]",
    "reason": '"Repeated spam"',
    "command": '"purge links"',
    "text": '"Hello there"',
    "operation": "allow",
    "commands": '"warn,timeout"',
    "choices": '"Yes|No"',
}


def example(s):
    return s.path + "".join(
        " "
        + EXAMPLES.get(k, {"bool": "true", "int": "2"}.get(a.annotation.__name__, k))
        for k, a in s.args.items()
        if a.default is not None
    )


class Browser(d.ui.View):
    def __init__(self, mod, ctx, search, dashboard):
        super().__init__(timeout=600)
        self.mod, self.ctx, self.dashboard = mod, ctx, dashboard
        self.page = 0
        self.search = search.lower() if search else ""
        self.section = "Server overview" if dashboard else "All"
        cats = (
            list(SECTIONS)
            if dashboard
            else ["All", *sorted({s.area for s in mod.bot.registry.values()})]
        )
        menu = d.ui.Select(
            options=[d.SelectOption(label=k) for k in cats],
            placeholder="Choose section" if dashboard else "Filter by category",
        )

        async def select(i):
            self.section = menu.values[0]
            self.search = ""
            self.page = 0
            await i.response.edit_message(embed=self.render())

        menu.callback = select
        self.add_item(menu)
        if not dashboard:
            self.remove_item(self.edit)

    async def interaction_check(self, i):
        if i.user.id != self.ctx.author.id:
            return False
        try:
            authorize(self.ctx, self.mod.bot.registry[self.ctx.command.qualified_name])
        except ValueError:
            return False
        return True

    def render(self):
        g = self.ctx.guild
        c = self.mod.cfg(g)
        group = SECTIONS[self.section] if self.dashboard else self.section
        entries = [
            s
            for p, s in sorted(self.mod.bot.registry.items())
            if (group in ("All", None, s.area))
            and self.search in (p + " " + s.desc).lower()
            and allowed(self.ctx.author, s, c, self.ctx.channel)
        ]
        pages = max(1, (len(entries) + 4) // 5)
        self.page %= pages
        text = (
            f"**{g.name}** • {g.member_count} members • settings v{c['version']}\n"
            if self.dashboard
            else ""
        )
        if self.dashboard:
            text += f"Disabled • {', '.join(c.get('disabled', [])) or 'none'}\n"
            if self.section == "Database and backups":
                text += "Use /setup backups, /setup export or /setup rollback. Database restore is offline.\n"
            if self.section == "Command permissions":
                text += f"{len(c.get('rules', {}))} role policies • /commandrole or /access role\n"
            if group in AREAS:
                text += f"{group.title()} • {'enabled' if feature(c, group) else 'disabled'}\n"
        embed = d.Embed(
            title=("Dashboard" if self.dashboard else "Command guide")
            + "  /  "
            + self.section,
            description=text or "Use the selector to filter commands.",
            color=0x9476FF,
        )
        for s in entries[self.page * 5 : self.page * 5 + 5]:
            embed.add_field(
                name="/" + s.usage,
                value=f"{s.desc} • {s.perm or 'Member'}\n`{c.get('prefix', '!')}{example(s)}`",
                inline=False,
            )
        embed.set_footer(text=f"{len(entries)} available • {self.page + 1}/{pages}")
        return embed

    @d.ui.button(label="Previous")
    async def previous(self, i, b):
        self.page -= 1
        await i.response.edit_message(embed=self.render())

    @d.ui.button(label="Next")
    async def next(self, i, b):
        self.page += 1
        await i.response.edit_message(embed=self.render())

    @d.ui.button(label="Open setup", style=d.ButtonStyle.primary)
    async def edit(self, i, b):
        g = self.ctx.guild
        data = await self.mod.db.get(g.id, "draft", i.user.id)
        if not data:
            data = dict(step=0, settings=deepcopy(self.mod.cfg(g)))
            await self.mod.db.put(g.id, "draft", i.user.id, data)
        view = Wizard(self.mod, g, i.user.id, data, dm=not i.guild)
        await i.response.send_message(
            embed=view.render(),
            view=view,
            ephemeral=True,
            **({"file": view.summary()} if view.step == 5 else {}),
        )


class Navigation(Module):
    def install(self):
        self.add(
            "utilities",
            "help",
            "",
            "Browse available commands by category or search",
            "search?",
        )
        self.add(
            "configuration",
            "dashboard",
            "setup",
            "Inspect server features, permissions and open setup",
        )
        for name, fields, desc in [
            (
                "check",
                "member:member command channel?:text",
                "Check a member's access to a path",
            ),
            (
                "member",
                "member:member channel?:text",
                "Export allowed paths for a member",
            ),
            ("role", "role:role", "Preview guild-level access with one role"),
            ("rules", "role:role", "Inspect explicit grants and restrictions"),
            ("disabled", "", "Show disabled features and blocked paths"),
            ("staff", "", "Show assigned staff positions"),
            ("admins", "", "Show authorized administrators"),
            ("category", "area", "Show command policies within a category"),
        ]:
            self.add("configuration", "access " + name, "setup", desc, fields)

    async def handle(self, ctx, path, **kw):
        if path in ("help", "dashboard"):
            view = Browser(self, ctx, kw.get("search"), path == "dashboard")
            return await reply(ctx, embed=view.render(), view=view)
        g = ctx.guild
        c = self.cfg(g)
        reg = self.bot.registry
        ch = kw.get("channel") or ctx.channel
        if path == "access check":
            s = reg.get(kw["command"])
            require(s, "Enter an exact command path.")
            return await reply(
                ctx,
                f"{s.path} • {'allowed' if allowed(kw['member'], s, c, ch) else 'denied'} • native requirement {s.perm or 'member'}",
            )
        if path == "access rules":
            data = c.get("rules", {}).get(str(kw["role"].id), {})
        if path == "access disabled":
            data = {k: c.get(k, []) for k in ("blocked", "disabled")}
        if path == "access staff":
            data = c.get("staff", {})
        if path == "access admins":
            data = {"owner": g.owner_id, "authorized": c.get("admins", [])}
        if path == "access category":
            data = {
                p: {
                    op: [r for r, v in c.get("rules", {}).items() if p in v.get(op, [])]
                    for op in ("allow", "deny")
                }
                for p, s in reg.items()
                if s.area == kw["area"]
            }
        if path in ("access member", "access role"):
            if path == "access role":
                r = kw["role"]
                m = SimpleNamespace(
                    id=-1,
                    guild=g,
                    roles=[g.default_role, r],
                    guild_permissions=d.Permissions.all()
                    if r.permissions.administrator
                    else r.permissions | g.default_role.permissions,
                )
                ch = None
            else:
                m = kw["member"]
            data = [p for p, s in reg.items() if allowed(m, s, c, ch)]
        await reply(ctx, file=file(data, "access.json"))
