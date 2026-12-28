from collections import defaultdict, deque
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import discord as d
from discord.ext import commands

from .core import Module, Refused, confirm, feature, file, hierarchy, reply, require
from .moderation import EMOJI, INVITE, LINK
from .settings import setting
from .store import now

ACTIONS = {
    "ban": "bans",
    "kick": "kicks",
    "channel_delete": "channelsdeleted",
    "role_delete": "rolesdeleted",
    "webhook_create": "webhooks",
    "bot_add": "botadds",
    "role_update": "escalations",
}
DANGER = (
    "administrator",
    "manage_guild",
    "manage_roles",
    "manage_channels",
    "manage_webhooks",
    "ban_members",
    "kick_members",
    "moderate_members",
)


def elevated(p):
    return any(getattr(p, key) for key in DANGER)


def exempt(m, c):
    return (
        m.id in (m.guild.me.id, m.guild.owner_id)
        or m.id in c.get("whitelist", [])
        or m.id in c.get("admins", [])
        and m.guild_permissions.administrator
    )


def violation(m, c, history):
    def opt(k):
        return setting(c, k)

    text = m.content.casefold()
    if any(w in text for w in opt("words")):
        return "prohibited phrase"
    if opt("links") and LINK.search(text):
        return "link"
    if opt("invites") and INVITE.search(text):
        return "invitation"
    if m.attachments and (
        opt("attachments")
        or any(
            a.filename.lower().split(".")[-1] in opt("extensions")
            for a in m.attachments
        )
    ):
        return "attachment"
    if opt("mentions") and (
        m.mention_everyone or len(m.mentions) + len(m.role_mentions) >= opt("mentions")
    ):
        return "mass mention"
    if opt("emojis") and len(EMOJI.findall(text)) > opt("emojis"):
        return "emoji flooding"
    if opt("spam") and len(history) >= opt("spam"):
        return "spam"
    if (
        opt("duplicates")
        and text
        and sum(t == text for _, t in history) >= opt("duplicates")
    ):
        return "repeated messages"


class Security(Module):
    def install(self):
        self.windows = defaultdict(lambda: deque(maxlen=101))
        self.seen = deque(maxlen=2000)
        for key, desc in {
            "lockdown": "Restrict everyone sending in text channels",
            "recover": "Restore saved lockdown overwrites",
            "incidents": "Export security reports",
            "status": "Show current watch settings",
        }.items():
            self.add(
                "security",
                "security " + key,
                "manage_roles+manage_channels"
                if key in ("lockdown", "recover")
                else "view_audit_log",
                desc,
            )

    def window(self, key, seconds, value=None):
        q = self.windows[key]
        while q and q[0][0] <= now() - seconds:
            q.popleft()
        q.append((now(), value))
        return q

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        if path == "security incidents":
            return await reply(
                ctx, file=file(await self.db.items(g.id, "incident"), "incidents.json")
            )
        if path == "security status":
            return await reply(
                ctx,
                f"Audit response • {setting(self.cfg(g), 'response')} | AutoMod • {setting(self.cfg(g), 'penalty')} | Lockdown records • {len(await self.db.items(g.id, 'lockdown'))}",
            )
        await confirm(ctx, f"{path} affects @everyone across this server. Continue?")
        require(
            ctx.author.guild_permissions.administrator,
            "Requires a native administrator.",
        )
        count = 0
        async with self.bot.locks[g.id]:
            saved = await self.db.items(g.id, "lockdown")
            for ch in g.text_channels:
                ov = ch.overwrites_for(g.default_role)
                if path.endswith("lockdown"):
                    if str(ch.id) in saved or ov.send_messages is False:
                        continue
                    await self.db.put(g.id, "lockdown", ch.id, ov.send_messages)
                    ov.send_messages = False
                else:
                    if str(ch.id) not in saved:
                        continue
                    if ov.send_messages is False:
                        ov.send_messages = saved[str(ch.id)]
                try:
                    await ch.set_permissions(
                        g.default_role,
                        overwrite=ov if not ov.is_empty() else None,
                        reason=f"{path} • {ctx.author.id}",
                    )
                except d.HTTPException:
                    continue
                if path.endswith("recover"):
                    await self.db.delete(g.id, "lockdown", ch.id)
                count += 1
        await reply(
            ctx,
            await self.case(
                g, ctx.author, g.id, path, f"Updated {count} text channels"
            ),
        )

    async def incident(self, g, key, msg):
        await self.db.put(g.id, "incident", key, dict(time=now(), event=msg))
        await self.log(g, "security", msg)

    async def act(self, m, action, reason, minutes):
        if action in ("alert", "delete"):
            return action
        g = m.guild
        try:
            hierarchy(g.me, m, True)
            if action == "timeout":
                await m.timeout(timedelta(minutes=minutes), reason=reason)
            elif action == "ban":
                await g.ban(m, delete_message_seconds=0, reason=reason)
            elif action == "strip":
                roles = [
                    r
                    for r in m.roles
                    if not r.is_default() and not r.managed and elevated(r.permissions)
                ]
                if not roles:
                    return "no removable roles"
                await m.remove_roles(*roles, reason=reason)
            await self.case(
                g,
                g.me,
                m.id,
                action,
                reason,
                minutes * 60 if action == "timeout" else 0,
            )
            return action
        except (Refused, d.HTTPException):
            return "action blocked by hierarchy or API"

    async def inspect_message(self, m, edited=False):
        g = m.guild
        c = self.cfg(g)
        a = m.author
        if (
            not feature(c, "automod")
            or not isinstance(a, d.Member)
            or exempt(a, c)
            or a.guild_permissions.administrator
            or a.id in c.get("bypassusers", [])
            or any(r.id in c.get("bypassroles", []) for r in a.roles)
        ):
            return False
        if (
            m.channel.id in c.get("bypasschannels", [])
            or c.get("onlychannels")
            and m.channel.id not in c["onlychannels"]
        ):
            return False
        q = (
            []
            if edited
            else self.window(
                (g.id, a.id, "messages"),
                setting(c, "floodwindow"),
                m.content.casefold(),
            )
        )
        why = violation(m, c, q)
        if not why:
            return False
        action = setting(c, "penalty")
        if action != "alert":
            try:
                await m.delete()
            except d.HTTPException:
                action = "alert"
        outcome = await self.act(
            a, action, "AutoMod • " + why, setting(c, "filtertimeout")
        )
        await self.incident(
            g, m.id, f"AutoMod • {a.id} • {why} • message {m.id} • {outcome}"
        )
        return action != "alert"

    @commands.Cog.listener()
    async def on_message_edit(self, before, m):
        if m.guild and not m.author.bot and before.content != m.content:
            await self.inspect_message(m, True)

    @commands.Cog.listener()
    async def on_member_join(self, m):
        g = m.guild
        c = self.cfg(g)
        if not feature(c, "security"):
            return
        q = self.window((g.id, 0, "joins"), setting(c, "window"))
        if len(q) >= setting(c, "raid"):
            q.clear()
            await self.incident(
                g,
                f"raid-{now()}",
                f"Rapid joins in {g.name}. Review /security lockdown.",
            )

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, e):
        g = e.guild
        c = self.cfg(g)
        if (
            not feature(c, "security")
            or e.id in self.seen
            or abs(now() - e.created_at.timestamp()) > 60
        ):
            return
        self.seen.append(e.id)
        key = ACTIONS.get(e.action.name)
        if not key:
            return
        if key == "escalations":
            before = getattr(e.before, "permissions", None)
            after = getattr(e.after, "permissions", None)
            if (
                before is None
                or after is None
                or not any(getattr(after, k) and not getattr(before, k) for k in DANGER)
            ):
                return
        m = g.get_member(e.user_id) if e.user_id else None
        if not m or not e.target:
            return await self.incident(
                g, e.id, f"Audit {e.id} • {key} • incomplete evidence, review manually."
            )
        if exempt(m, c):
            return
        q = self.window((g.id, m.id, key), setting(c, "window"))
        night = setting(c, "night") and datetime.now(
            ZoneInfo(setting(c, "timezone"))
        ).hour not in range(6, 22)
        if len(q) < max(1, setting(c, key) // (2 if night else 1)):
            return
        q.clear()
        outcome = await self.act(
            m,
            setting(c, "response"),
            f"Audit {e.id} • {key}",
            setting(c, "guardtimeout"),
        )
        await self.incident(
            g,
            e.id,
            f"Audit {e.id} • {key} • actor {m.id} • target {e.target.id} • {outcome}",
        )

    async def tick(self, g):
        for key in list(self.windows):
            if key[0] == g.id and (
                not self.windows[key] or self.windows[key][-1][0] < now() - 300
            ):
                self.windows.pop(key, None)
