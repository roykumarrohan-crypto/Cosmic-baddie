"""Persistent component routing. Resolve actions from the stored message, never from user text."""

import secrets

import discord as d
from discord.ext import commands
from discord.ext.commands.view import StringView

from .core import Module, report_error, require


async def publish(
    db,
    ch,
    title,
    actions,
    dropdown=False,
    description="Choose an action below.",
    *,
    emojis=None,
    columns=5,
    styles=None,
    footer=None,
    mention=None,
    image=None,
    kind=None,
    custom_description=None,
):
    require(1 <= len(actions) <= 25, "Select 1–25 actions.")
    require(1 <= columns <= 5 and (dropdown or len(actions) <= columns * 5))
    # Old ck:N messages stay usable until an administrator republishes them.
    replace_id = None
    revision = secrets.token_hex(5) if kind else ""
    prefix = f"ck:{revision}:" if revision else "ck:"
    if kind:
        records = await db.items(ch.guild.id, "panel")
        candidates = []
        for mid, record in records.items():
            if record["channel"] != ch.id:
                continue
            paths = [item[0] for item in record["actions"]]
            legacy = (
                kind == "voice"
                and paths
                and all(k.startswith("voice ") for k in paths)
                or kind == "ticket"
                and paths
                and set(paths) == {"ticket open"}
                or kind == "room"
                and "ticket close" in paths
            )
            if record.get("kind") == kind or ("kind" not in record and legacy):
                candidates.append(int(mid))
        if candidates:
            replace_id = max(candidates)
            if kind == "ticket" and custom_description is None:
                custom_description = records[str(replace_id)].get("description")
    view = d.ui.View(timeout=60)
    labels = list(actions)
    if dropdown:
        view.add_item(
            d.ui.Select(
                custom_id=prefix + "menu",
                options=[
                    d.SelectOption(label=k, value=str(n)) for n, k in enumerate(labels)
                ],
            )
        )
    else:
        for n, label in enumerate(labels):
            view.add_item(
                d.ui.Button(
                    label=None if emojis and emojis.get(label) else label,
                    emoji=emojis.get(label) if emojis else None,
                    row=n // columns,
                    custom_id=f"{prefix}{n}",
                    style=(styles or {}).get(
                        label,
                        d.ButtonStyle.secondary
                        if emojis is not None or styles
                        else d.ButtonStyle.primary,
                    ),
                )
            )
    embed = d.Embed(
        title=title, description=custom_description or description, color=0x9476FF
    )
    if footer:
        embed.set_footer(text=footer)
    if image:
        embed.set_image(url="attachment://sqs-interface.png")
    payload = dict(embed=embed, view=view)
    if mention:
        payload.update(
            content=mention.mention, allowed_mentions=d.AllowedMentions(users=[mention])
        )
    msg = None
    if replace_id:
        try:
            msg = await ch.get_partial_message(int(replace_id)).edit(
                **payload,
                attachments=[d.File(image, filename="sqs-interface.png")]
                if image
                else [],
            )
        except d.NotFound:
            await db.delete(ch.guild.id, "panel", replace_id)
    if msg is None:
        if image:
            payload["file"] = d.File(image, filename="sqs-interface.png")
        msg = await ch.send(**payload)
    await db.put(
        ch.guild.id,
        "panel",
        msg.id,
        dict(
            channel=ch.id,
            actions=list(actions.values()),
            kind=kind,
            revision=revision,
            **(
                {"description": custom_description}
                if custom_description is not None
                else {}
            ),
        ),
    )
    return msg


class MemberPicker(d.ui.View):
    def __init__(self, ctx, command, options):
        super().__init__(timeout=90)
        self.ctx, self.command, self.options = ctx, command, options

    @d.ui.select(cls=d.ui.UserSelect, placeholder="Choose a server member")
    async def choose(self, i, select):
        if i.user.id != self.ctx.author.id or i.guild != self.ctx.guild:
            return await i.response.send_message(
                "This selection belongs to another member.", ephemeral=True
            )
        self.stop()
        self.ctx.interaction = i
        try:
            member = i.guild.get_member(select.values[0].id)
            require(member, "Member unavailable.")
            await self.command.callback(self.ctx, member=member, **self.options)
        except Exception as e:
            await report_error(self.ctx, e)


class Input(d.ui.Modal):
    def __init__(self, panels, ctx, command, options, field):
        super().__init__(title=command.qualified_name)
        self.panels, self.ctx, self.command, self.options, self.field = (
            panels,
            ctx,
            command,
            options,
            field,
        )
        self.entry = d.ui.TextInput(
            label={
                "member": "Member ID or mention",
                "bitrate": "Bitrate in kbps",
                "region": "Region or automatic",
                "preset": "save, apply or clear",
            }.get(field, field.title()),
            max_length=100,
        )
        self.add_item(self.entry)

    async def on_submit(self, i):
        self.ctx.interaction = i
        try:
            val = self.entry.value
            if self.field in ("limit", "bitrate"):
                val = int(val)
            self.options[self.field] = val
            await self.command.callback(self.ctx, **self.options)
        except Exception as e:
            await report_error(self.ctx, e)


class Panels(Module):
    def install(self):
        self.add("configuration", "panel list", "setup", "List persistent panels")
        self.add(
            "configuration",
            "panel remove",
            "setup",
            "Remove a published interactive panel",
            "message_id",
        )

    async def handle(self, ctx, path, **kw):
        from .core import file, reply

        records = await self.db.items(ctx.guild.id, "panel")
        if path.endswith("list"):
            return await reply(ctx, file=file(records, "panels.json"))
        k = kw["message_id"]
        require(k in records, "Unknown panel.")
        ch = ctx.guild.get_channel(records[k]["channel"])
        if ch:
            try:
                await ch.get_partial_message(int(k)).delete()
            except d.NotFound:
                pass
        await self.db.delete(ctx.guild.id, "panel", k)
        await reply(ctx, "Panel removed.")

    @commands.Cog.listener()
    async def on_interaction(self, i):
        if (
            not i.guild
            or i.type != d.InteractionType.component
            or not i.data.get("custom_id", "").startswith("ck:")
        ):
            return
        ctx = commands.Context(
            message=i.message,
            bot=self.bot,
            view=StringView(""),
            interaction=i,
            prefix="/",
        )
        ctx.author = i.user
        try:
            data = await self.db.get(i.guild.id, "panel", i.message.id)
            require(
                data
                and data["channel"] == i.channel_id
                and i.message.author.id == self.bot.user.id,
                "Inactive panel.",
            )
            idx = i.data["custom_id"][3:]
            version, _, idx = idx.rpartition(":")
            require(
                data.get("revision", "") == version,
                "Panel updated. Use the latest buttons.",
            )
            n = int(i.data["values"][0] if idx == "menu" else idx)
            require(0 <= n < len(data["actions"]))
            path, options = data["actions"][n]
            options = dict(options)
            command = ctx.command = self.bot.get_command(path)
            require(command and path in self.bot.registry)
            field = options.pop("_ask", None)
            if field == "member":
                return await i.response.send_message(
                    command.qualified_name.title(),
                    view=MemberPicker(ctx, command, options),
                    ephemeral=True,
                )
            if field:
                return await i.response.send_modal(
                    Input(self, ctx, command, options, field)
                )
            await command.callback(ctx, **options)
        except Exception as e:
            await report_error(ctx, e)
