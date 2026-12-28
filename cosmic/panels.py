"""Persistent component routing. Resolve actions from the stored message, never from user text."""

import discord as d
from discord.ext import commands
from discord.ext.commands.view import StringView

from .core import Module, report_error, require


async def publish(
    db, ch, title, actions, dropdown=False, description="Choose an action below.", *, emojis=None, columns=5
):
    require(1 <= len(actions) <= 25, "Select 1–25 actions.")
    view = d.ui.View(timeout=60)
    labels = list(actions)
    if dropdown:
        view.add_item(
            d.ui.Select(
                custom_id="ck:menu",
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
                    row=n // columns, custom_id=f"ck:{n}",
                    style=d.ButtonStyle.secondary if emojis is not None else d.ButtonStyle.primary
                )
            )
    msg = await ch.send(
        embed=d.Embed(title=title, description=description, color=0x9476FF), view=view
    )
    await db.put(
        ch.guild.id,
        "panel",
        msg.id,
        dict(channel=ch.id, actions=list(actions.values())),
    )
    return msg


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
            label=field + " (numeric ID)" if field == "member" else field,
            max_length=100,
        )
        self.add_item(self.entry)

    async def on_submit(self, i):
        self.ctx.interaction = i
        try:
            val = self.entry.value
            if self.field == "member":
                val = i.guild.get_member(int(val))
                require(val, "Member unavailable.")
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
            n = int(i.data["values"][0] if idx == "menu" else idx)
            require(0 <= n < len(data["actions"]))
            path, options = data["actions"][n]
            options = dict(options)
            command = ctx.command = self.bot.get_command(path)
            require(command and path in self.bot.registry)
            field = options.pop("_ask", None)
            if field:
                return await i.response.send_modal(
                    Input(self, ctx, command, options, field)
                )
            await command.callback(ctx, **options)
        except Exception as e:
            await report_error(ctx, e)
