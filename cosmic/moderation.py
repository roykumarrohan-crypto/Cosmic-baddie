import re
from datetime import timedelta

import discord as d
from discord.ext import commands

from .core import Module, authorize, confirm, feature, hierarchy, period, reply, require
from .store import now

LINK = re.compile(r"https?://|www\.", re.I)
INVITE = re.compile(r"(?:discord(?:app)?\.com/invite|discord\.gg)/", re.I)
EMOJI = re.compile(r"<a?:\w+:\d+>|[\U0001F300-\U0001FAFF\u2600-\u27bf]")
FILTERS = {
    "all": "",
    "user": "member:member",
    "bots": "",
    "humans": "",
    "links": "",
    "invites": "",
    "images": "",
    "embeds": "",
    "files": "",
    "emojis": "",
    "contains": "keyword",
    "mentions": "",
    "reactions": "",
    "before": "before",
    "after": "after",
    "between": "after before",
}


def match(m, mode, opt):
    if m.pinned or m.type not in (d.MessageType.default, d.MessageType.reply):
        return False
    if mode == "user":
        return m.author == opt["member"]
    if mode == "bots":
        return m.author.bot
    if mode == "humans":
        return not m.author.bot
    if mode == "images":
        return any((a.content_type or "").startswith("image/") for a in m.attachments)
    if mode == "files":
        return bool(m.attachments)
    if mode == "contains":
        return opt["keyword"].casefold() in m.content.casefold()
    if mode == "mentions":
        return m.mentions or m.role_mentions or m.mention_everyone
    if mode in ("embeds", "reactions"):
        return bool(getattr(m, mode))
    if mode in ("links", "invites", "emojis"):
        return {"links": LINK, "invites": INVITE, "emojis": EMOJI}[mode].search(
            m.content
        )
    return mode in ("all", "before", "after", "between")


class Moderation(Module):
    def install(self):
        self.snipes = {}
        for mode, extra in FILTERS.items():
            self.add(
                "purge",
                "purge " + mode,
                "manage_messages+read_message_history",
                "Preview and delete matching unpinned messages • " + mode,
                ("limit:int " + extra + " channel?:text reason?").strip(),
                self.purge,
            )
        for perm, paths in {
            "ban_members": "ban unban softban",
            "kick_members": "kick",
            "moderate_members": "timeout untimeout mute unmute warn warnings clearwarnings reason modhistory",
            "manage_roles": "chatban unchatban vcban vcunban lock unlock",
            "manage_nicknames": "nickname",
            "manage_channels": "slowmode unslowmode",
            "manage_messages+read_message_history": "snipe editsnipe",
        }.items():
            for p in paths.split():
                fields = {
                    "unban": "user_id",
                    "reason": "case_id:int reason",
                    "nickname": "member:member name",
                    "timeout": "member:member duration",
                    "mute": "member:member duration",
                    "slowmode": "seconds:int",
                    "unslowmode": "",
                    "lock": "",
                    "unlock": "",
                    "snipe": "",
                    "editsnipe": "",
                }.get(p, "member:member")
                if p not in ("snipe", "editsnipe", "warnings", "modhistory", "reason"):
                    fields += " reason?"
                self.add(
                    "moderation",
                    p,
                    perm,
                    {
                        "chatban": "Deny sending messages in this channel",
                        "vcban": "Deny connection to the member's current voice channel",
                        "vcunban": "Restore access to the last restricted voice channel",
                        "mute": "Apply a Discord timeout",
                        "reason": "Update a case reason with an audit trail",
                        "snipe": "Inspect the last cached deletion in this channel",
                        "editsnipe": "Inspect the last cached edit in this channel",
                        "nickname": "Set a nickname, or - to clear",
                    }.get(p, p.title() + " • server moderation"),
                    fields,
                )

    async def purge(self, ctx, path, limit, channel, reason, **kw):
        require(1 <= limit <= 500, "Scan 1–500 messages.")
        ch = channel or ctx.channel
        spec = self.bot.registry[path]
        authorize(ctx, spec, ch)
        for m in (ctx.author, ctx.guild.me):
            p = ch.permissions_for(m)
            require(
                p.view_channel and p.read_message_history and p.manage_messages,
                "Missing read or manage message access.",
            )
        bounds = {k: d.Object(id=int(kw[k])) for k in ("before", "after") if k in kw}
        if len(bounds) == 2:
            require(
                bounds["before"].id > bounds["after"].id, "Use ascending message IDs."
            )
        if "keyword" in kw:
            require(kw["keyword"].strip(), "Choose a keyword.")
        items = [
            m
            async for m in ch.history(limit=limit, oldest_first=False, **bounds)
            if m.id != ctx.message.id and match(m, path.split()[1], kw)
        ]
        if not items:
            return await reply(ctx, "No matching messages.")
        await confirm(
            ctx,
            f"Delete {len(items)} matching messages in {ch.mention}? Pinned messages are skipped.",
        )
        authorize(ctx, spec, ch)
        count = 0
        why = reason or "Requested cleanup"
        for m in items:
            try:
                await m.delete()
            except d.NotFound:
                continue
            except d.HTTPException:
                break
            count += 1
        await reply(
            ctx,
            await self.case(
                ctx.guild,
                ctx.author,
                ch.id,
                path,
                f"Deleted {count}/{len(items)} • {why}",
            ),
        )

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        a = ctx.author
        ch = ctx.channel
        m = kw.get("member")
        reason = (kw.get("reason") or "No reason supplied")[:400]
        why = f"{a.id} • {reason}"
        duration = 0
        target = m.id if m else ch.id
        if path in ("warnings", "modhistory"):
            rows = await self.db.rows(
                "SELECT * FROM cases WHERE g=? AND target=? "
                + ("AND action='warn' AND active=1 " if path == "warnings" else "")
                + "ORDER BY id DESC LIMIT 100",
                g.id,
                target,
            )
            return await reply(
                ctx,
                "\n".join(
                    f"#{r['id']} {r['action']} by {r['actor']} <t:{r['at']}> • {r['reason']}"
                    for r in rows
                )
                or "No cases.",
            )
        if path in ("snipe", "editsnipe"):
            record = self.snipes.get((ch.id, path))
            require(
                self.cfg(g).get("snipecache") and record and now() - record[0] < 300,
                "Nothing cached in the last five minutes.",
            )
            return await reply(ctx, record[1])
        if path in ("ban", "kick", "softban", "clearwarnings", "unban"):
            await confirm(
                ctx, f"Confirm {path} for {m or kw.get('user_id')} • {reason}?"
            )
            a = ctx.author
        if m:
            m = g.get_member(target)
            require(m, "Member left the server.")
            hierarchy(a, m)
        if path == "reason":
            num = kw["case_id"]
            rows = await self.db.rows(
                "select actor,target,reason from cases where g=? and id=?", g.id, num
            )
            require(
                rows and (rows[0][0] == a.id or a.id == g.owner_id),
                "Only the case author or owner can edit this case.",
            )
            target = rows[0][1]
            await self.db.run(
                "update cases set reason=? where g=? and id=?", reason, g.id, num
            )
            reason = f"#{num} • {rows[0][2]} → {reason}"
        elif path == "clearwarnings":
            await self.db.run(
                "update cases set active=0 where g=? and target=? and action='warn'",
                g.id,
                target,
            )
        elif path == "unban":
            target = int(kw["user_id"])
            await g.unban(d.Object(id=target), reason=why)
        elif path in ("ban", "softban"):
            await g.ban(
                m, delete_message_seconds=86400 if path == "softban" else 0, reason=why
            )
            if path == "softban":
                try:
                    await g.unban(m, reason=why)
                except d.HTTPException:
                    path = "Softban failed to unban • member remains banned"
        elif path == "kick":
            await m.kick(reason=why)
        elif path in ("mute", "timeout", "unmute", "untimeout"):
            duration = period(kw["duration"], 2419200) if "duration" in kw else 0
            await m.timeout(
                timedelta(seconds=duration) if duration else None, reason=why
            )
        elif path == "nickname":
            await m.edit(nick=None if kw["name"] == "-" else kw["name"], reason=why)
        elif path in ("slowmode", "unslowmode"):
            delay = kw.get("seconds", 0)
            require(0 <= delay <= 21600, "Use 0–21600 seconds.")
            await ch.edit(slowmode_delay=delay, reason=why)
            reason = f"{delay}s • {reason}"
        elif path != "warn":
            voice = path.startswith("vc")
            undo = path in ("vcunban", "unchatban", "unlock")
            key = f"voice:{target}" if voice else f"{ch.id}:{target}"
            async with self.bot.locks[g.id]:
                saved = await self.db.get(g.id, "overwrite", key)
                require(
                    bool(saved) == undo, "Already restricted or no saved restriction."
                )
                if voice:
                    ch = (
                        g.get_channel(saved["channel"])
                        if undo
                        else m.voice and m.voice.channel
                    )
                    require(ch, "Member must be in a voice channel.")
                    authorize(ctx, self.bot.registry[path], ch)
                    require(
                        ch.permissions_for(a).move_members,
                        "Move Members is required here.",
                    )
                require(not isinstance(ch, d.Thread), "Use the parent channel.")
                who = m or g.default_role
                attr = "connect" if voice else "send_messages"
                overwrite = ch.overwrites_for(who)
                prev = getattr(overwrite, attr)
                if not undo:
                    await self.db.put(
                        g.id, "overwrite", key, dict(channel=ch.id, previous=prev)
                    )
                setattr(overwrite, attr, saved["previous"] if undo else False)
                try:
                    await ch.set_permissions(
                        who,
                        overwrite=None if overwrite.is_empty() else overwrite,
                        reason=why,
                    )
                except d.HTTPException:
                    if not undo:
                        await self.db.delete(g.id, "overwrite", key)
                    raise
                if undo:
                    await self.db.delete(g.id, "overwrite", key)
                if voice and not undo:
                    try:
                        await m.move_to(None, reason=why)
                    except d.HTTPException:
                        reason += " • disconnect failed"
                reason = f"Channel {ch.id} • {reason}"
        result = await self.case(g, a, target, path, reason, duration)
        if m and self.cfg(g).get("dmcase"):
            try:
                await m.send(f"{g.name} • {result}")
            except d.HTTPException:
                result += " • DM unavailable"
        await reply(ctx, result)

    def cache(self, m, kind):
        if (
            m.guild
            and not m.author.bot
            and self.cfg(m.guild).get("snipecache")
            and feature(self.cfg(m.guild), "moderation")
        ):
            self.snipes[m.channel.id, kind] = (now(), f"{m.author.id} • {m.content}")

    @commands.Cog.listener()
    async def on_message_delete(self, m):
        self.cache(m, "snipe")

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        if before.content != after.content:
            self.cache(before, "editsnipe")

    async def tick(self, g):
        self.snipes = {k: v for k, v in self.snipes.items() if now() - v[0] < 300}
