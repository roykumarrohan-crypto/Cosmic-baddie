import re

import discord as d

from .core import Module, Refused, confirm, file, reply, require, trusted
from .panels import publish
from .store import now

SUPPORT = """🛠️ **NEED HELP? WE’RE HERE FOR YOU!**
Welcome to the Side Quest Studio Support Center!
Have a question, spotted a bug or need to speak with our team?
Click **support ticket** below to open a private channel with staff.

✨ **What can we help with?**
• Technical issues and bug reports
• General questions and assistance
• Reporting a member
• Partnerships and collaborations
• Suggestions and feedback
• Other inquiries

☑️ **Please note**
• Keep each issue in one ticket.
• Include the details we’ll need to help you.
• Be patient and respectful while our team responds.

Ready? Open a ticket and let’s get it sorted!
Side Quest Studio • Support Department ♡"""

MENU_DESCRIPTION = "Choose a category to open a private channel with staff."


def panel_copy(label=None):
    if label is None:
        return MENU_DESCRIPTION
    return SUPPORT.replace("**support ticket**", f"**{label}**")


def description_text(value):
    text = value.replace(r"\n", "\n").replace("\r\n", "\n")
    require(
        text.strip() and len(text) <= 4000,
        "Use 1–4,000 characters for the description.",
    )
    return text


def public_ticket(record, channel_id):
    return (
        record.get("channel") == channel_id
        and bool(record.get("actions"))
        and all(path == "ticket open" for path, _ in record["actions"])
    )


async def read_panel(bot, channel, mid):
    message = await channel.fetch_message(mid)
    require(
        message.author.id == bot.user.id and len(message.embeds) == 1,
        "Choose a support panel published by this bot.",
    )
    return message


async def update_copy(bot, channel, mid, actor_id, value, expected=None):
    g = channel.guild
    async with bot.locks[g.id]:
        member = g.get_member(actor_id)
        require(member and trusted(member, bot.store.config(g.id)))
        record = await bot.store.get(g.id, "panel", mid, {})
        require(
            public_ticket(record, channel.id),
            "This ticket panel is no longer available.",
        )
        message = await read_panel(bot, channel, mid)
        embed = message.embeds[0].copy()
        if expected is not None:
            require(
                expected == (record.get("revision"), embed.description),
                "This panel changed. Reopen the editor before saving.",
            )
        embed.description = description_text(value)
        # PATCH the embed only. Omitted components keep the original IDs and routing.
        await message.edit(embed=embed)
        record["description"] = embed.description
        await bot.store.put(g.id, "panel", mid, record)


class DescriptionModal(d.ui.Modal, title="Edit ticket panel"):
    def __init__(self, editor):
        super().__init__(timeout=600)
        self.editor = editor
        self.body = d.ui.TextInput(
            label="Panel description",
            style=d.TextStyle.paragraph,
            default=editor.expected[1],
            max_length=4000,
            required=True,
        )
        self.add_item(self.body)

    async def on_submit(self, i):
        e = self.editor
        await i.response.defer(ephemeral=True, thinking=i.message is None)
        try:
            require(i.user.id == e.actor_id)
            await update_copy(
                e.bot, e.channel, e.mid, e.actor_id, self.body.value, e.expected
            )
        except Refused as exc:
            return await i.followup.send(str(exc), ephemeral=True)
        except d.HTTPException:
            return await i.followup.send(
                "Could not edit the panel. Check the message and bot permissions.",
                ephemeral=True,
            )
        e.stop()
        if i.message:
            await i.edit_original_response(
                content="Ticket description updated.", embed=None, view=None
            )
        else:
            await i.followup.send("Ticket description updated.", ephemeral=True)


class DescriptionEditor(d.ui.View):
    def __init__(self, bot, channel, mid, actor_id, expected):
        super().__init__(timeout=600)
        self.bot, self.channel, self.mid, self.actor_id, self.expected = (
            bot,
            channel,
            mid,
            actor_id,
            expected,
        )

    @d.ui.button(label="Edit description", style=d.ButtonStyle.primary)
    async def edit(self, i, button):
        g = self.channel.guild
        member = g.get_member(i.user.id)
        if (
            i.user.id != self.actor_id
            or not member
            or not trusted(member, self.bot.store.config(g.id))
        ):
            return await i.response.send_message(
                "Only the authorized editor can change this panel.", ephemeral=True
            )
        await i.response.send_modal(DescriptionModal(self))


BUTTONS = {
    "Claim": ("claim", None),
    "Close": ("close", None),
    "Lock": ("lock", None),
    "Unlock": ("unlock", None),
    "Add member": ("add", "member"),
    "Remove member": ("remove", "member"),
    "Rename": ("rename", "name"),
    "Transcript": ("transcript", None),
    "Reopen": ("reopen", None),
    "Delete": ("delete", None),
}


def parent_for(g, config):
    if config.get("parent"):
        parent = g.get_channel(config["parent"])
        require(
            isinstance(parent, d.CategoryChannel),
            "Configured ticket category is missing. Ask staff to update /ticket category.",
        )
        return parent
    matches = [cat for cat in g.categories if cat.name.strip().casefold() == "tickets"]
    require(
        len(matches) == 1,
        "Select a parent with /ticket category or create one Discord category named Tickets.",
    )
    return matches[0]


async def room_panel(db, room, r, opener):
    label = "support ticket" if r["category"] == "General support" else r["category"]
    number = r.get("number")
    await publish(
        db,
        room,
        label + (f" · #{number}" if number else ""),
        {
            title: ["ticket " + path, {"_ask": field} if field else {}]
            for title, (path, field) in BUTTONS.items()
        },
        description="We’ll talk to you soon. Please share the details of your request.",
        styles={"Delete": d.ButtonStyle.danger},
        footer="Cosmic ki baddie",
        mention=opener,
        kind="room",
    )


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
                "channel:text dropdown?:bool categories? parent?:category description? edit?:bool message_id?",
                "Publish a ticket panel, set its description or use edit for a multiline editor",
            ),
            ("open", "category", "Open a private support ticket"),
            ("claim", "", "Claim this ticket as category staff"),
            ("unclaim", "", "Release the current claim"),
            ("rename", "name", "Rename this ticket"),
            ("add", "member:member", "Add a participant"),
            ("remove", "member:member", "Remove a participant"),
            ("lock", "", "Pause participant messages"),
            ("unlock", "", "Restore messaging in a locked ticket"),
            ("refresh", "", "Update the controls in this ticket"),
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
            channel = kw["channel"]
            custom = kw.get("description")
            if custom is not None:
                custom = description_text(custom)
            edit = kw.get("edit")
            target = kw.get("message_id")
            layout = (
                kw.get("dropdown") is not None
                or kw.get("categories")
                or kw.get("parent")
            )
            require(
                not (layout and (target or edit)),
                "Edit the description separately from layout or category changes.",
            )
            require(
                not (edit and custom is not None),
                "Choose edit or supply a description, not both.",
            )
            if not layout and (target or edit or custom is not None):
                records = await self.db.items(g.id, "panel")
                matches = {
                    mid: r for mid, r in records.items() if public_ticket(r, channel.id)
                }
                if target:
                    require(
                        target in matches,
                        "Choose a ticket panel message ID in the selected channel.",
                    )
                elif matches:
                    require(
                        len(matches) == 1,
                        "Multiple ticket panels here. Supply message_id to choose one.",
                    )
                    target = next(iter(matches))
                if target:
                    mid = int(target)
                    if custom is not None:
                        await update_copy(self.bot, channel, mid, a.id, custom)
                        return await reply(ctx, "Ticket description updated.")
                    message = await read_panel(self.bot, channel, mid)
                    embed = message.embeds[0]
                    expected = (matches[target].get("revision"), embed.description)
                    editor = DescriptionEditor(self.bot, channel, mid, a.id, expected)
                    return await reply(
                        ctx,
                        "Edit the description below. The buttons and ticket destination will stay the same.",
                        embed=embed,
                        view=editor,
                    )
                require(not edit, "Publish a ticket panel in this channel first.")
            names = (
                [x.strip() for x in kw["categories"].split(",")]
                if kw.get("categories")
                else list(cats)
                if kw.get("dropdown")
                else [
                    next(
                        (n for n in cats if n.casefold() == "support ticket"),
                        "General support",
                    )
                ]
            )
            require(
                1 <= len(names) <= 25 and all(n in cats for n in names),
                "Choose 1–25 known categories.",
            )
            if kw.get("parent"):
                require(
                    len(names) == 1,
                    "Choose one ticket type when setting a destination.",
                )
                config = {**cats[names[0]], "parent": kw["parent"].id}
                if names[0] in DEFAULT and names[0] not in await self.db.items(
                    g.id, "category"
                ):
                    config["use_support"] = True
                await self.db.put(g.id, "category", names[0], config)
            single = len(names) == 1 and not kw.get("dropdown")
            actions = {
                (
                    "support ticket"
                    if single and n.casefold() in ("general support", "support ticket")
                    else n
                ): ["ticket open", {"category": n}]
                for n in names
            }
            async with self.bot.locks[g.id]:
                await publish(
                    self.db,
                    kw["channel"],
                    "Support ticket" if single else "Side Quest Studio • Support",
                    actions,
                    kw.get("dropdown"),
                    panel_copy(next(iter(actions)) if single else None),
                    custom_description=custom,
                    footer="Cosmic ki baddie",
                    kind="ticket" if single and "support ticket" in actions else None,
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
                parent = parent_for(g, config)
                if config.get("use_support"):
                    config["staff"] = c.get("staff", {}).get("support", [])
                last = await self.db.get(g.id, "ticket_sequence", "last", 0)
                existing = [
                    int(match[1])
                    for channel in g.text_channels
                    if (match := re.fullmatch(r"ticket-(\d{1,5})", channel.name))
                ]
                number = max([last, *existing]) + 1
                await self.db.put(g.id, "ticket_sequence", "last", number)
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
                    f"ticket-{number}",
                    category=parent,
                    topic=f"Cosmic ticket {number} | opener {a.id}",
                    overwrites=ov,
                    reason=category,
                )
                await self.db.put(
                    g.id,
                    "ticket",
                    room.id,
                    dict(
                        owner=a.id,
                        number=number,
                        category=category,
                        staff=config["staff"],
                        state="open",
                        claim=None,
                        participants=[],
                        opened=now(),
                    ),
                )
                await room_panel(
                    self.db, room, {"category": category, "number": number}, a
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
                if cmd == "refresh":
                    await room_panel(self.db, ch, r, g.get_member(r["owner"]))
                    return await reply(ctx, "Ticket controls refreshed.")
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
                elif cmd in ("lock", "close", "reopen", "unlock"):
                    if cmd == "unlock":
                        require(
                            r["state"] == "locked",
                            "Unlock applies to locked tickets only.",
                        )
                    if cmd == "reopen":
                        require(
                            r["state"] == "closed",
                            "Reopen applies to closed tickets only.",
                        )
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
                                send_messages=cmd in ("reopen", "unlock"),
                            )
                    r["state"] = {
                        "lock": "locked",
                        "close": "closed",
                        "reopen": "open",
                        "unlock": "open",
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
