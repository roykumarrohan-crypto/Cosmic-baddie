import logging
import os
import re
import secrets
from datetime import timedelta
from xml.etree import ElementTree

import discord as d

from .core import Module, authorize, feature, file, period, reply, require
from .panels import publish
from .store import now


class Community(Module):
    def install(self):
        self.next_poll = {}
        self.auto = {}
        for key, fields, desc in [
            (
                "create",
                "duration prize winners?:int role?:role level?:int",
                "Start a free giveaway, optionally requiring a role or level",
            ),
            (
                "schedule",
                "delay duration prize winners?:int role?:role level?:int",
                "Schedule a free giveaway",
            ),
            ("enter", "code", "Enter a running giveaway"),
            ("leave", "code", "Withdraw an entry"),
            ("reroll", "code", "Pick new eligible winners"),
            ("end", "code", "Finish and draw now"),
            ("list", "", "List scheduled and active giveaways"),
            ("cancel", "code", "Cancel a giveaway"),
        ]:
            self.add(
                "community",
                "giveaway " + key,
                "" if key in ("enter", "leave", "list") else "manage_events",
                desc,
                fields,
            )
        for k in ("event", "reminder", "timer"):
            for cmd in ("create", "list", "cancel"):
                self.add(
                    "community",
                    k + " " + cmd,
                    "manage_events" if k == "event" else "",
                    cmd.title()
                    + " "
                    + k
                    + (
                        " with optional advance reminder"
                        if cmd == "create" and k == "event"
                        else ""
                    ),
                    {
                        "create": "delay text" + (" remind?" if k == "event" else ""),
                        "list": "",
                        "cancel": "code",
                    }[cmd],
                )
        self.add(
            "community",
            "poll",
            "",
            "Start a poll with 2–10 choices separated by a vertical bar",
            "question choices hours?:int",
        )
        self.add(
            "community",
            "announce",
            "manage_messages",
            "Publish a custom announcement",
            "channel:text text",
        )
        self.add(
            "community",
            "report",
            "",
            "Send a private report to configured staff",
            "member:member reason",
        )
        for group in ("autoresponse", "autoreact"):
            for cmd, fields in [
                ("set", "keyword value"),
                ("remove", "keyword"),
                ("list", ""),
            ]:
                self.add(
                    "automation",
                    group + " " + cmd,
                    "setup",
                    cmd.title() + " " + group + " by keyword",
                    fields,
                )
        for platform in ("youtube", "twitch"):
            for cmd, args in [
                ("follow", "source channel:text"),
                ("remove", "source"),
                ("list", ""),
            ]:
                self.add(
                    "notifications",
                    platform + " " + cmd,
                    "setup",
                    cmd.title() + " " + platform + " upload or live alerts",
                    args,
                )

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        group, _, cmd = path.partition(" ")
        if group == "poll":
            choices = [s.strip() for s in kw["choices"].split("|")]
            hours = kw["hours"] or 24
            require(
                ctx.channel.permissions_for(ctx.author).send_polls
                and 2 <= len(choices) <= 10
                and all(0 < len(s) <= 55 for s in choices)
                and 1 <= hours <= 168,
                "Check poll permissions, options and duration.",
            )
            poll = d.Poll(question=kw["question"], duration=timedelta(hours=hours))
            for choice in choices:
                poll.add_answer(text=choice)
            await ctx.channel.send(poll=poll)
        elif group == "announce":
            authorize(ctx, self.bot.registry[path], kw["channel"])
            require(kw["channel"].permissions_for(ctx.author).send_messages)
            await kw["channel"].send(kw["text"])
        elif group == "report":
            ch = g.get_channel(self.cfg(g).get("channels", {}).get("reports") or 0)
            require(
                ch and not ch.permissions_for(g.default_role).view_channel,
                "Configure a private reports channel first.",
            )
            await ch.send(
                f"From {ctx.author.id} about {kw['member'].id} • {kw['reason'][:1600]}"
            )
        elif group in ("autoresponse", "autoreact", "youtube", "twitch"):
            if cmd == "list":
                return await reply(
                    ctx, file=file(await self.db.items(g.id, group), group + ".json")
                )
            key = kw.get("keyword") or kw.get("source")
            require(key.strip() and len(key) <= 100, "Use a 1–100 character key.")
            if cmd == "set":
                await self.db.put(g.id, group, key.lower(), kw["value"][:1500])
            if cmd == "remove":
                await self.db.delete(
                    g.id, group, key.lower() if group.startswith("auto") else key
                )
            if cmd == "follow":
                require(
                    re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key),
                    "Enter a channel ID or Twitch login.",
                )
                if group == "twitch":
                    require(
                        os.getenv("TWITCH_ID") and os.getenv("TWITCH_SECRET"),
                        "Set Twitch credentials first.",
                    )
                await self.db.put(
                    g.id, group, key, dict(channel=kw["channel"].id, last=None)
                )
            self.auto.pop(g.id, None)
        else:
            async with self.bot.locks[("jobs", g.id)]:
                return await self.job(ctx, group, cmd, kw)
        await reply(ctx, "Done.")

    async def job(self, ctx, group, cmd, kw):
        g = ctx.guild
        a = ctx.author
        code = kw.get("code") or secrets.token_hex(4)
        if cmd == "list":
            items = await self.db.items(g.id, "job")
            return await reply(
                ctx,
                "\n".join(
                    f"{k} • {v['text'][:120]} • <t:{v['due']}:R>"
                    for k, v in items.items()
                    if v["type"] == group
                    and v["state"] != "done"
                    and (group in ("event", "giveaway") or v["user"] == a.id)
                )
                or "No pending items.",
            )
        if cmd in ("create", "schedule"):
            delay = period(kw["delay"]) if kw.get("delay") else 0
            ch = ctx.channel
            if group == "giveaway":
                ch = (
                    g.get_channel(self.cfg(g).get("channels", {}).get("giveaways") or 0)
                    or ch
                )
            if group in ("event", "giveaway"):
                authorize(ctx, self.bot.registry[ctx.command.qualified_name], ch)
                require(
                    ch.permissions_for(a).send_messages
                    and ch.permissions_for(a).view_channel
                )
            record = dict(
                type=group,
                channel=ch.id,
                user=a.id,
                text=(kw.get("text") or kw.get("prize"))[:1000],
                due=now() + delay,
                state="pending",
            )
            if group == "giveaway":
                record.update(
                    duration=period(kw["duration"]),
                    count=kw["winners"] or 1,
                    role=getattr(kw["role"], "id", None),
                    level=kw["level"] or 0,
                    entries=[],
                    won=[],
                )
                require(
                    1 <= record["count"] <= 25 and record["level"] >= 0,
                    "Use 1–25 winners and a non-negative minimum level.",
                )
                if not delay:
                    await self.launch(g, code, record)
            elif group == "event":
                advance = period(kw["remind"]) if kw["remind"] else 0
                require(advance < delay, "Reminder must precede the event.")
                if advance:
                    record["remind"] = record["due"] - advance
                await ch.send(f"📅 {record['text']} • <t:{record['due']}:F> • {code}")
        else:
            record = await self.db.get(g.id, "job", code)
            require(
                record
                and record["type"] == group
                and (group in ("event", "giveaway") or record["user"] == a.id),
                "Unknown task.",
            )
            if cmd == "cancel":
                await self.db.delete(g.id, "job", code)
                return await reply(ctx, "Cancelled.")
            if cmd in ("enter", "leave"):
                require(
                    record["state"] == "live"
                    and now() < record["due"]
                    and g.get_channel(record["channel"])
                    .permissions_for(a)
                    .view_channel,
                    "Entry closed.",
                )
                if cmd == "enter":
                    require(await self.eligible(a, record), "Entry requirements unmet.")
                    if a.id not in record["entries"]:
                        record["entries"].append(a.id)
                elif a.id in record["entries"]:
                    record["entries"].remove(a.id)
            if cmd in ("end", "reroll"):
                require(
                    record["state"] == ("done" if cmd == "reroll" else "live"),
                    "Invalid giveaway state.",
                )
                await self.draw(g, code, record)
        await self.db.put(g.id, "job", code, record)
        await reply(ctx, f"{group.title()} • {cmd} • {code}")

    async def launch(self, g, code, r):
        r.update(state="live", due=now() + r["duration"])
        await publish(
            self.db,
            g.get_channel(r["channel"]),
            "Giveaway • " + code,
            {
                name.title(): ["giveaway " + name, {"code": code}]
                for name in ("enter", "leave")
            },
            False,
            f"{r['text']}\n{r['count']} winner(s) • level {r['level']} • role {r['role'] or 'any'} • ends <t:{r['due']}:R>",
        )

    async def eligible(self, m, r):
        from .levels import level

        return (
            m
            and not m.bot
            and (not r["role"] or m.get_role(r["role"]))
            and (
                not r["level"]
                or level(sum(await self.bot.get_cog("Levels").totals(m))) >= r["level"]
            )
        )

    async def draw(self, g, code, r):
        ids = [
            uid
            for uid in r["entries"]
            if uid not in r["won"] and await self.eligible(g.get_member(uid), r)
        ]
        winners = secrets.SystemRandom().sample(ids, min(len(ids), r["count"]))
        await g.get_channel(r["channel"]).send(
            f"Giveaway {code} • {r['text']} • "
            + (", ".join(f"<@{uid}>" for uid in winners) or "No eligible entries.")
        )
        r["won"].extend(winners)
        r["state"] = "done"

    async def chat(self, m):
        g = m.guild
        if not feature(self.cfg(g), "automation"):
            return
        if (
            m.channel.id in self.cfg(g).get("media", [])
            and not m.attachments
            and not m.embeds
            and not m.author.guild_permissions.manage_messages
        ):
            await m.delete()
            return True
        if g.id not in self.auto:
            self.auto[g.id] = [
                await self.db.items(g.id, k) for k in ("autoresponse", "autoreact")
            ]
        for rules, func in zip(
            self.auto[g.id], (m.channel.send, m.add_reaction), strict=False
        ):
            for key, val in rules.items():
                if key in m.content.lower():
                    await func(val)
                    break

    async def tick(self, g):
        if feature(self.cfg(g), "community"):
            async with self.bot.locks[("jobs", g.id)]:
                for code, r in (await self.db.items(g.id, "job")).items():
                    if (
                        r["state"] == "done"
                        or min(r.get("remind", r["due"]), r["due"]) > now()
                    ):
                        continue
                    ch = g.get_channel_or_thread(r["channel"])
                    try:
                        if r["type"] in ("timer", "reminder"):
                            user = g.get_member(r["user"])
                            if user:
                                await user.send(f"{g.name} • {r['text']}")
                            r["state"] = "done"
                        elif not ch:
                            r["state"] = "done"
                        elif r["type"] == "event":
                            if r["due"] > now():
                                await ch.send(
                                    f"Coming up <t:{r['due']}:R> • {r['text']}"
                                )
                                r.pop("remind")
                            else:
                                await ch.send("Starting now • " + r["text"])
                                r["state"] = "done"
                        elif r["state"] == "pending":
                            await self.launch(g, code, r)
                        else:
                            await self.draw(g, code, r)
                    except d.Forbidden:
                        r["state"] = "done"
                        await self.log(g, "activity", f"Delivery blocked • {code}")
                    await self.db.put(g.id, "job", code, r)
        if (
            feature(self.cfg(g), "notifications")
            and self.next_poll.get(g.id, 0) <= now()
        ):
            self.next_poll[g.id] = now() + 300
            for group in ("youtube", "twitch"):
                for source, r in (await self.db.items(g.id, group)).items():
                    try:
                        await self.notify(g, group, source, r)
                    except Exception as e:
                        logging.warning(
                            "feed_unavailable source=%s kind=%s",
                            group,
                            type(e).__name__,
                        )

    async def notify(self, g, group, key, r):
        session = self.bot.session
        if group == "youtube":
            async with session.get(
                "https://www.youtube.com/feeds/videos.xml", params={"channel_id": key}
            ) as resp:
                resp.raise_for_status()
                value = ElementTree.fromstring(await resp.read()).findtext(
                    "{*}entry/{*}videoId"
                )
            url = "https://youtu.be/" + (value or "")
        else:
            client = os.environ["TWITCH_ID"]
            async with session.post(
                "https://id.twitch.tv/oauth2/token",
                data=dict(
                    client_id=client,
                    client_secret=os.environ["TWITCH_SECRET"],
                    grant_type="client_credentials",
                ),
            ) as resp:
                token = (await resp.json())["access_token"]
            async with session.get(
                "https://api.twitch.tv/helix/streams",
                params={"user_login": key},
                headers={"Client-ID": client, "Authorization": "Bearer " + token},
            ) as resp:
                rows = (await resp.json())["data"]
                value = rows[0]["id"] if rows else ""
            url = "https://twitch.tv/" + key
        if value != r["last"]:
            if value and (group == "twitch" or r["last"] is not None):
                await g.get_channel(r["channel"]).send(url)
            r["last"] = value
            await self.db.put(g.id, group, key, r)
