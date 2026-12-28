import discord as d

from .core import Module, confirm, file, reply, require, trusted
from .panels import publish
from .store import now

DEFAULT = ["General support", "Staff applications", "Member complaints", "Partnerships"]


async def transcript(ch):
    lines = []
    async for m in ch.history(limit=None, oldest_first=True):
        lines.append(
            f"[{m.created_at.isoformat()}] {m.author} ({m.author.id}) • {m.clean_content} "
            + " ".join(a.url for a in m.attachments)
        )
    return file("\n".join(lines) or "(empty)", f"ticket-{ch.id}.txt")


class Tickets(Module):
    def install(self):
        for name, fields, desc in [
            (
                "category",
                "name staff:role parent?:category",
                "Set a support role and optional parent for a category",
            ),
            ("uncategorize", "name", "Remove a custom category"),
            ("categories", "", "List the available support categories"),
            (
                "panel",
                "channel:text dropdown?:bool categories?",
                "Publish ticket buttons or a menu with optional comma-separated categories",
            ),
            ("open", "category", "Open a private support ticket"),
            ("claim", "", "Claim this ticket as category staff"),
            ("unclaim", "", "Release the current claim"),
            ("rename", "name", "Rename this ticket"),
            ("add", "member:member", "Add a participant"),
            ("remove", "member:member", "Remove a participant"),
            ("lock", "", "Pause participant messages"),
            ("reopen", "", "Reopen a ticket"),
            ("transfer", "member:member", "Pass a claim to another staff member"),
            ("close", "", "Close and archive the conversation"),
            ("delete", "", "Delete a closed ticket after saving its transcript"),
            ("transcript", "", "Download this conversation"),
            ("stats", "", "Summarize ticket activity"),
            ("feedback", "stars:int comment?", "Rate your closed ticket from 1 to 5"),
            ("list", "", "List active tickets"),
        ]:
            self.add(
                "tickets",
                "ticket " + name,
                "setup"
                if name in ("category", "uncategorize", "panel", "list", "stats")
                else "",
                desc,
                fields,
            )

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        ch = ctx.channel
        a = ctx.author
        cmd = path.split()[1]
        c = self.cfg(g)
        cats = {
            name: dict(staff=c.get("staff", {}).get("support", []), parent=None)
            for name in DEFAULT
        }
        cats.update(await self.db.items(g.id, "category"))
        if cmd == "category":
            require(
                len(kw["name"]) <= 70 and not kw["staff"].is_default(),
                "Use a short name and a private staff role.",
            )
            await self.db.put(
                g.id,
                "category",
                kw["name"],
                dict(staff=[kw["staff"].id], parent=getattr(kw["parent"], "id", None)),
            )
        elif cmd == "uncategorize":
            await self.db.delete(g.id, "category", kw["name"])
        elif cmd == "categories":
            return await reply(ctx, "\n".join(cats))
        elif cmd == "panel":
            names = (
                [x.strip() for x in kw["categories"].split(",")]
                if kw["categories"]
                else cats
            )
            require(all(n in cats for n in names), "Unknown category.")
            await publish(
                self.db,
                kw["channel"],
                "Side Quest • Support",
                {n: ["ticket open", {"category": n}] for n in names},
                kw["dropdown"],
                "Choose a category to open a private channel with staff.",
            )
        elif cmd in ("list", "stats"):
            records = await self.db.items(g.id, "ticket")
            if cmd == "list":
                return await reply(
                    ctx,
                    file=file(
                        {
                            k: r
                            for k, r in records.items()
                            if r["state"] not in ("closed", "deleted")
                        },
                        "tickets.json",
                    ),
                )
            scores = [r["score"] for r in records.values() if "score" in r]
            return await reply(
                ctx,
                f"Total {len(records)} • resolved {sum(r['state'] in ('closed', 'deleted') for r in records.values())} • average rating {sum(scores) / len(scores) if scores else 'unrated'}",
            )
        elif cmd == "open":
            category = kw["category"]
            require(category in cats, "Unknown category. See /ticket categories.")
            async with self.bot.locks[g.id]:
                for cid, r in (await self.db.items(g.id, "ticket")).items():
                    require(
                        not (
                            r["owner"] == a.id
                            and r["state"] in ("open", "locked")
                            and g.get_channel(int(cid))
                        ),
                        "You already have an active ticket.",
                    )
                config = cats[category]
                ov = {
                    g.default_role: d.PermissionOverwrite(view_channel=False),
                    g.me: d.PermissionOverwrite(
                        view_channel=True, send_messages=True, read_message_history=True
                    ),
                    a: d.PermissionOverwrite(
                        view_channel=True, send_messages=True, read_message_history=True
                    ),
                }
                for rid in config["staff"]:
                    role = g.get_role(rid)
                    if role and role != g.default_role:
                        ov[role] = d.PermissionOverwrite(
                            view_channel=True,
                            send_messages=True,
                            read_message_history=True,
                        )
                room = await g.create_text_channel(
                    "ticket-" + str(a.id)[-6:],
                    category=g.get_channel(config["parent"] or 0),
                    overwrites=ov,
                    reason=category,
                )
                await self.db.put(
                    g.id,
                    "ticket",
                    room.id,
                    dict(
                        owner=a.id,
                        category=category,
                        staff=config["staff"],
                        state="open",
                        claim=None,
                        participants=[],
                        opened=now(),
                    ),
                )
                await publish(
                    self.db,
                    room,
                    category,
                    {
                        k.title(): ["ticket " + k, {}]
                        for k in ("claim", "close", "reopen", "transcript")
                    },
                    False,
                    f"Opened by {a.mention}. Describe your request here.",
                )
                await self.log(
                    g, "tickets", f"Opened {room.mention} • {category} • {a.id}"
                )
                return await reply(ctx, f"Ticket ready • {room.mention}")
        else:
            r = await self.db.get(g.id, "ticket", ch.id)
            require(r, "Use this inside a ticket.")

            def staff(member):
                return trusted(member, c) or any(
                    role.id in r["staff"] for role in member.roles
                )

            owner = a.id == r["owner"]
            require(
                staff(a) or owner and cmd in ("close", "feedback", "transcript"),
                "Category staff only.",
            )
            if cmd == "delete":
                await confirm(
                    ctx, "Delete this closed ticket after downloading the transcript?"
                )
            async with self.bot.locks[g.id]:
                require(
                    r == await self.db.get(g.id, "ticket", ch.id),
                    "Ticket changed, retry.",
                )
                m = kw.get("member")
                if cmd == "transcript":
                    return await reply(ctx, file=await transcript(ch))
                if cmd == "delete":
                    require(
                        r["state"] == "closed" and staff(ctx.author),
                        "Close this ticket first.",
                    )
                    await reply(ctx, file=await transcript(ch))
                    await ch.delete(reason=f"Ticket removed by {a.id}")
                    r["state"] = "deleted"
                elif cmd == "feedback":
                    require(
                        owner and r["state"] == "closed" and 1 <= kw["stars"] <= 5,
                        "Only the requester can rate a closed ticket.",
                    )
                    r.update(score=kw["stars"], comment=kw["comment"])
                elif cmd == "claim":
                    require(not r["claim"], "Already claimed.")
                    r["claim"] = a.id
                elif cmd == "transfer":
                    require(staff(m), "Select category staff.")
                    r["claim"] = m.id
                elif cmd == "unclaim":
                    require(a.id == r["claim"] or trusted(a, c))
                    r["claim"] = None
                elif cmd == "rename":
                    await ch.edit(name=kw["name"])
                elif cmd in ("add", "remove"):
                    require(
                        not staff(m) and r["owner"] != m.id, "Choose a participant."
                    )
                    if cmd == "add":
                        require(r["state"] == "open" and m.id not in r["participants"])
                        await ch.set_permissions(
                            m,
                            view_channel=True,
                            send_messages=True,
                            read_message_history=True,
                        )
                        r["participants"].append(m.id)
                    else:
                        require(m.id in r["participants"])
                        await ch.set_permissions(m, overwrite=None)
                        r["participants"].remove(m.id)
                elif cmd in ("lock", "close", "reopen"):
                    require(
                        cmd == "reopen" or r["state"] != "closed",
                        "Ticket already closed.",
                    )
                    for uid in [r["owner"], *r["participants"]]:
                        member = g.get_member(uid)
                        if member:
                            await ch.set_permissions(
                                member,
                                view_channel=True,
                                read_message_history=True,
                                send_messages=cmd == "reopen",
                            )
                    r["state"] = {
                        "lock": "locked",
                        "close": "closed",
                        "reopen": "open",
                    }[cmd]
                    if cmd == "close":
                        log = g.get_channel(c.get("channels", {}).get("tickets") or 0)
                        if log and not log.permissions_for(g.default_role).view_channel:
                            try:
                                await log.send(file=await transcript(ch))
                            except d.HTTPException:
                                await reply(
                                    ctx,
                                    "Archive unavailable. Download /ticket transcript.",
                                )
                        if c.get("dmtranscript") and (
                            member := g.get_member(r["owner"])
                        ):
                            try:
                                await member.send(file=await transcript(ch))
                            except d.HTTPException:
                                await reply(ctx, "Transcript DM failed.")
                await self.db.put(g.id, "ticket", ch.id, r)
                await self.log(g, "tickets", f"Ticket {ch.id} • {cmd} by {a.id}")
                if cmd == "delete":
                    return
        await reply(ctx, "Ticket updated.")
