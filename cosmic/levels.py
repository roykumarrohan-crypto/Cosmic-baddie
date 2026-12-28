from datetime import datetime, timedelta
from math import isqrt
from zoneinfo import ZoneInfo

import discord as d
from discord.ext import commands

from .core import Module, confirm, feature, reply, require
from .settings import setting
from .store import now


def level(xp):
    return isqrt(max(0, xp) // 100)


def today(c):
    return datetime.now(ZoneInfo(setting(c, "timezone"))).date()


def greeting(m, c, kind):
    def text(k):
        return (
            setting(c, k)
            .replace("{server}", m.guild.name)
            .replace("{count}", str(m.guild.member_count))
            .replace("{mention}", m.mention)
            .replace("{name}", m.display_name)
        )

    embed = d.Embed(
        title=text(kind + "title")[:256],
        description=text(kind)[:4096],
        color=int(setting(c, "color"), 16),
    )
    embed.set_thumbnail(url=m.display_avatar.url)
    if c.get(kind + "image"):
        embed.set_image(url=c[kind + "image"])
    return embed


class Levels(Module):
    def install(self):
        self.recent = {}
        self.voice = {}
        for cmd in ("weekly", "monthly", "alltime"):
            self.add(
                "levels",
                "leaderboard " + cmd,
                "",
                "Show the " + cmd + " XP leaderboard",
                "page?:int",
            )
        for cmd in ("profile", "rank"):
            self.add("levels", cmd, "", "View XP and level progress", "member?:member")
        for cmd in ("chat", "voice", "combined"):
            self.add(
                "levels",
                "xp " + cmd,
                "",
                "Inspect " + cmd + " points",
                "member?:member",
            )
        self.add(
            "levels",
            "xp grant",
            "manage_guild",
            "Grant bonus chat XP",
            "member:member amount:int",
        )
        self.add(
            "levels",
            "xp reset",
            "setup",
            "Reset a member's XP history",
            "member:member",
        )
        for k in ("welcome", "goodbye"):
            self.add(
                "greetings",
                k + " preview",
                "setup",
                "Preview the configured " + k + " embed",
            )
            self.add(
                "greetings",
                k + " send",
                "setup",
                "Publish a " + k + " embed for a member",
                "member:member",
            )

    async def send_greeting(self, m, kind):
        g = m.guild
        c = self.cfg(g)
        if not feature(c, "greetings"):
            return
        embed = greeting(m, c, kind)
        for cid in set([c.get("channels", {}).get(kind), *c.get(kind + "s", [])]):
            ch = g.get_channel(cid or 0)
            if isinstance(ch, d.TextChannel):
                try:
                    await ch.send(
                        embed=embed,
                        content=m.mention if kind == "welcome" else None,
                        allowed_mentions=d.AllowedMentions(users=[m]),
                    )
                except d.HTTPException:
                    await self.log(g, "activity", f"Could not post {kind} in {cid}")
        if kind == "welcome" and c.get("dmwelcome") and not m.bot:
            try:
                await m.send(embed=embed)
            except d.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_member_join(self, m):
        await self.log(m.guild, "activity", f"Joined • {m.id}")
        await self.send_greeting(m, "welcome")

    @commands.Cog.listener()
    async def on_member_remove(self, m):
        await self.log(m.guild, "activity", f"Left • {m.id}")
        await self.send_greeting(m, "goodbye")

    async def totals(self, m):
        return tuple(
            (
                await self.db.rows(
                    "select coalesce(sum(chat),0),coalesce(sum(voice),0) from points where g=? and u=?",
                    m.guild.id,
                    m.id,
                )
            )[0]
        )

    async def handle(self, ctx, path, **kw):
        m = kw.get("member") or ctx.author
        g = ctx.guild
        c = self.cfg(g)
        if path.endswith("preview"):
            return await reply(ctx, embed=greeting(m, c, path.split()[0]))
        if path.endswith("send"):
            await self.send_greeting(m, path.split()[0])
            return await reply(ctx, "Processed configured destinations.")
        if path.startswith("leaderboard"):
            day = today(c)
            start = {
                "weekly": day - timedelta(days=day.weekday()),
                "monthly": day.replace(day=1),
                "alltime": "0001-01-01",
            }[path.split()[1]]
            page = kw["page"] or 1
            require(1 <= page <= 10000, "Invalid page.")
            rows = await self.db.rows(
                "select u,sum(chat+voice) as xp from points where g=? and day>=? group by u order by xp desc,u limit 10 offset ?",
                g.id,
                str(start),
                (page - 1) * 10,
            )
            return await reply(
                ctx,
                "**"
                + path.title()
                + "**\n"
                + (
                    "\n".join(
                        f"{n}. <@{u}> • {xp} XP"
                        for n, (u, xp) in enumerate(rows, 1 + (page - 1) * 10)
                    )
                    or "No entries."
                ),
            )
        if path == "xp grant":
            require(1 <= kw["amount"] <= 100000, "Grant 1–100000 XP.")
            await self.award(m, kw["amount"], 0)
        if path == "xp reset":
            await confirm(ctx, "Reset all XP history for this member?")
            await self.db.run("delete from points where g=? and u=?", g.id, m.id)
        chat, voice = await self.totals(m)
        total = chat + voice
        n = level(total)
        f = (total - 100 * n * n) / (100 * (2 * n + 1))
        embed = d.Embed(
            title=f"{m.display_name}  •  Level {n}",
            description=f"{'▰' * int(f * 12)}{'▱' * (12 - int(f * 12))}  {total} / {100 * (n + 1) ** 2} XP",
            color=0x9476FF,
        )
        embed.set_thumbnail(url=m.display_avatar.url)
        for name, score in (("Chat", chat), ("Voice", voice), ("Combined", total)):
            if not path.startswith("xp ") or path.split()[1] in (
                name.lower(),
                "reset",
                "grant",
            ):
                embed.add_field(name=name, value=str(score))
        if path == "profile":
            embed.add_field(
                name="Joined",
                value=str(m.joined_at.date()) if m.joined_at else "Unknown",
            )
        await reply(ctx, embed=embed)

    def eligible(self, m, ch, c):
        return (
            not m.bot
            and feature(c, "levels")
            and ch.id not in c.get("noxpchannels", [])
            and not any(r.id in c.get("noxproles", []) for r in m.roles)
        )

    async def award(self, m, chat, voice):
        g = m.guild
        c = self.cfg(g)
        async with self.bot.locks[(g.id, m.id)]:
            old = sum(await self.totals(m))
            await self.db.run(
                "insert into points values(?,?,?,?,?) on conflict(g,u,day) do update set chat=chat+excluded.chat,voice=voice+excluded.voice",
                g.id,
                m.id,
                str(today(c)),
                chat,
                voice,
            )
            n = level(old + chat + voice)
            if n > level(old):
                await self.bot.get_cog("Roles").apply_auto(m, "level", n)
                ch = g.get_channel(c.get("channels", {}).get("levels") or 0)
                if ch and setting(c, "announce"):
                    await ch.send(f"✦ {m.mention} reached level **{n}**!")

    async def chat(self, m):
        c = self.cfg(m.guild)
        if not self.eligible(m.author, m.channel, c):
            return
        k = (m.guild.id, m.author.id)
        last, text = self.recent.get(k, (0, None))
        body = " ".join(m.content.casefold().split())
        if (
            now() - last >= setting(c, "cooldown")
            and len(body) >= setting(c, "minlength")
            and body != text
        ):
            self.recent[k] = (now(), body)
            await self.award(
                m.author, setting(c, "chatxp") * setting(c, "multiplier") // 100, 0
            )

    async def tick(self, g):
        c = self.cfg(g)
        if not feature(c, "levels") or now() - self.voice.setdefault(g.id, now()) < 60:
            return
        self.voice[g.id] = now()
        self.recent = {k: v for k, v in self.recent.items() if now() - v[0] < 3600}
        for ch in g.voice_channels:
            if ch == g.afk_channel:
                continue
            eligible = [
                m
                for m in ch.members
                if self.eligible(m, ch, c)
                and m.voice
                and not (m.voice.self_deaf or m.voice.deaf or m.voice.mute)
            ]
            if len(eligible) >= 2:
                for m in eligible:
                    await self.award(
                        m, 0, setting(c, "voicexp") * setting(c, "multiplier") // 100
                    )
