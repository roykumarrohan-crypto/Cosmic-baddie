import ast
import operator
import re
from datetime import timedelta

import discord as d

from .core import Module, Refused, authorize, confirm, feature, reply, require
from .settings import setting
from .store import now

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}


def calculate(text):
    require(len(text) <= 120, "Expression too long.")

    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            v = n.value
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = visit(n.operand) * (-1 if isinstance(n.op, ast.USub) else 1)
        elif isinstance(n, ast.BinOp) and type(n.op) in OPS:
            left, right = visit(n.left), visit(n.right)
            require(
                not isinstance(n.op, ast.Pow) or abs(right) <= 12, "Exponent too large."
            )
            v = OPS[type(n.op)](left, right)
        else:
            raise Refused("Arithmetic only.")
        require(type(v) in (int, float) and abs(v) <= 10**50, "Result out of bounds.")
        return v

    try:
        return visit(ast.parse(text, mode="eval").body)
    except (SyntaxError, ArithmeticError):
        raise Refused("Invalid calculation.") from None


def phrase(c, english, hindi, hinglish):
    if setting(c, "tone") == "professional":
        return english
    return {"english": english, "hindi": hindi, "hinglish": hinglish}[
        setting(c, "language")
    ]


class Utility(Module):
    def install(self):
        for p, args, desc in [
            ("ping", "", "Measure Discord gateway latency"),
            ("uptime", "", "Show elapsed runtime"),
            ("botinfo", "", "View bot runtime and command counts"),
            ("serverinfo", "", "Inspect server creation, ID and count"),
            ("userinfo", "member?:member", "Inspect a member's profile"),
            ("avatar", "member?:member", "View a member avatar"),
            ("banner", "member?:member", "View a user banner"),
            ("channelinfo", "channel?:text", "Show channel metadata"),
            ("boosts", "", "Show server boost statistics"),
            ("members", "", "Count humans and bots"),
            ("afk", "reason?", "Set AFK until you next chat"),
            ("calculator", "expression", "Calculate a bounded arithmetic expression"),
            ("tts", "text", "Send a Discord text-to-speech message"),
            ("timestamp", "duration", "Create a relative timestamp"),
            ("emoji list", "", "List server emoji"),
            (
                "emoji create",
                "name image:attachment",
                "Create an emoji from a small image",
            ),
            ("emoji rename", "emoji_id name", "Rename a custom emoji"),
            ("emoji delete", "emoji_id", "Delete a custom emoji"),
            ("emoji info", "emoji_id", "Show an emoji image and ID"),
            (
                "embed create",
                "channel:text title body color? image?",
                "Publish a custom embed",
            ),
            (
                "embed edit",
                "channel:text message_id title body color? image?",
                "Edit an embed you published",
            ),
            ("embed preview", "title body color? image?", "Preview an embed privately"),
            ("embed delete", "channel:text message_id", "Remove one of your embeds"),
            ("stats roles", "", "Show role member counts"),
            ("stats channels", "", "Count channels by type"),
            ("stats voice", "", "List public voice occupancy"),
            ("stats online", "", "Count non-offline members"),
            ("stats emojis", "", "Show static and animated emoji counts"),
            ("stats joins", "", "Count members who joined this week"),
            ("stats cases", "", "Count cases by action"),
            ("stats commands", "", "Count registered commands by category"),
        ]:
            perm = {
                "emoji create": "create_expressions",
                "emoji rename": "manage_expressions",
                "emoji delete": "manage_expressions",
                "tts": "send_tts_messages",
                "stats cases": "moderate_members",
            }.get(
                p,
                "manage_messages"
                if p.startswith("embed ") and p != "embed preview"
                else "",
            )
            self.add("utilities", p, perm, desc, args)

    async def chat(self, m):
        if not feature(self.cfg(m.guild), "utilities"):
            return
        if await self.db.get(m.guild.id, "afk", m.author.id):
            await self.db.delete(m.guild.id, "afk", m.author.id)
            await m.channel.send(
                phrase(
                    self.cfg(m.guild),
                    "Welcome back!",
                    "वापस स्वागत है!",
                    "Aa gaye? AFK hata diya!",
                ),
                delete_after=10,
            )
        for member in m.mentions[:3]:
            record = await self.db.get(m.guild.id, "afk", member.id)
            if record:
                await m.channel.send(
                    f"{member.display_name} • AFK since <t:{record[0]}:R> • {record[1]}"
                )

    async def handle(self, ctx, path, **kw):
        from collections import Counter

        from .core import period

        g = ctx.guild
        a = ctx.author
        m = kw.get("member") or a
        ch = kw.get("channel") or ctx.channel
        if path == "ping":
            msg = (
                phrase(self.cfg(g), "Pong!", "हाज़िर!", "Haan ji, online hoon!")
                + f" • {self.bot.latency * 1000:.0f} ms"
            )
        elif path == "uptime":
            msg = str(timedelta(seconds=now() - int(self.bot.started)))
        elif path == "botinfo":
            msg = f"Cosmic Ki Baddie V2 • discord.py {d.__version__} • {len(self.bot.registry)} commands"
        elif path == "serverinfo":
            msg = f"{g.name} • {g.id} • {g.member_count} members • created {g.created_at.date()}"
        elif path == "userinfo":
            msg = f"{m} • {m.id} • created {m.created_at.date()} • joined {m.joined_at} • highest role {m.top_role}"
        elif path == "avatar":
            msg = m.display_avatar.url
        elif path == "banner":
            msg = str((await self.bot.fetch_user(m.id)).banner or "No banner.")
        elif path == "channelinfo":
            require(ch.permissions_for(a).view_channel)
            msg = f"{ch.name} • {ch.id} • {ch.type} • created {ch.created_at.date()}"
        elif path == "boosts":
            msg = f"Tier {g.premium_tier} • {g.premium_subscription_count} boosts • {len(g.premium_subscribers)} boosters"
        elif path == "members":
            msg = f"Humans {sum(not x.bot for x in g.members)} • bots {sum(x.bot for x in g.members)}"
        elif path == "afk":
            await self.db.put(
                g.id, "afk", a.id, [now(), (kw["reason"] or "Away")[:250]]
            )
            msg = "AFK enabled."
        elif path == "calculator":
            msg = str(calculate(kw["expression"]))
        elif path == "timestamp":
            msg = f"<t:{now() + period(kw['duration'])}:R>"
        elif path == "tts":
            require(ch.permissions_for(a).send_messages)
            await ch.send(kw["text"][:200], tts=True)
            msg = "Sent."
        elif path.startswith("stats "):
            key = path.split()[1]
            if key == "roles":
                stats = {r.name: len(r.members) for r in g.roles}
            if key == "channels":
                stats = Counter(
                    str(x.type) for x in g.channels if x.permissions_for(a).view_channel
                )
            if key == "voice":
                stats = {
                    x.name: len(x.members)
                    for x in g.voice_channels
                    if x.permissions_for(a).view_channel
                }
            if key == "online":
                stats = {"Online": sum(x.status != d.Status.offline for x in g.members)}
            if key == "emojis":
                stats = Counter(
                    "animated" if x.animated else "static" for x in g.emojis
                )
            if key == "joins":
                stats = {
                    "Last seven days": sum(
                        bool(x.joined_at and x.joined_at.timestamp() > now() - 604800)
                        for x in g.members
                    )
                }
            if key == "cases":
                stats = dict(
                    await self.db.rows(
                        "select action,count(*) from cases where g=? group by action",
                        g.id,
                    )
                )
            if key == "commands":
                stats = Counter(s.area for s in self.bot.registry.values())
            msg = "\n".join(f"{k} • {v}" for k, v in stats.items()) or "No entries."
        elif path.startswith("emoji "):
            if path == "emoji list":
                msg = "\n".join(f"{e.name} • {e.id}" for e in g.emojis) or "No emoji."
            elif path == "emoji create":
                require(
                    kw["image"].size <= 262144
                    and re.fullmatch(r"\w{2,32}", kw["name"]),
                    "Use a short name and image up to 256 KiB.",
                )
                msg = str(
                    await g.create_custom_emoji(
                        name=kw["name"], image=await kw["image"].read()
                    )
                )
            else:
                e = g.get_emoji(int(kw["emoji_id"]))
                require(e, "Emoji unavailable.")
                if path == "emoji delete":
                    await confirm(ctx, f"Delete {e.name}?")
                    await e.delete()
                    msg = "Deleted."
                elif path == "emoji rename":
                    msg = str(await e.edit(name=kw["name"]))
                else:
                    msg = f"{e.id} • {e.url}"
        else:
            if path != "embed delete":
                embed = d.Embed(
                    title=kw["title"][:256],
                    description=kw["body"][:4096],
                    color=int((kw["color"] or "9476ff").strip("#"), 16),
                )
                if kw["image"]:
                    require(kw["image"].startswith("https://"), "HTTPS images only.")
                    embed.set_image(url=kw["image"])
                if path == "embed preview":
                    return await reply(ctx, embed=embed)
            authorize(ctx, self.bot.registry[path], ch)
            require(
                ch.permissions_for(a).send_messages
                and ch.permissions_for(a).embed_links
            )
            if path == "embed create":
                sent = await ch.send(embed=embed)
                await self.db.put(g.id, "embeds", sent.id, [a.id, ch.id])
                msg = f"Posted • {sent.id}"
            else:
                mid = int(kw["message_id"])
                require(
                    await self.db.get(g.id, "embeds", mid) == [a.id, ch.id],
                    "Choose one of your own embeds.",
                )
                message = ch.get_partial_message(mid)
                if path == "embed edit":
                    await message.edit(embed=embed)
                else:
                    await message.delete()
                    await self.db.delete(g.id, "embeds", mid)
                msg = "Updated."
        await reply(ctx, msg)
