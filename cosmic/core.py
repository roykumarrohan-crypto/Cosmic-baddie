import inspect
import io
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import timedelta

import discord as d
from discord.ext import commands

from .store import now


class Refused(ValueError):
    pass


def require(test, msg="You don't have access to this action."):
    if not test:
        raise Refused(msg)


def period(value, limit=365 * 86400):
    m = re.fullmatch(r"([1-9]\d{0,7})([smhdw])", value.lower())
    require(m, "Use a duration such as 10m, 2h or 3d.")
    n = int(m[1]) * dict(s=1, m=60, h=3600, d=86400, w=604800)[m[2]]
    require(n <= limit, f"Maximum duration is {timedelta(seconds=limit)}.")
    return n


def file(value, name="settings.json"):
    return d.File(
        io.BytesIO(
            (
                value
                if isinstance(value, str)
                else json.dumps(value, indent=2, ensure_ascii=False)
            ).encode()
        ),
        filename=name,
    )


def trusted(user, c):
    return user.id == user.guild.owner_id or (
        user.guild_permissions.administrator and user.id in c.get("admins", [])
    )


def hierarchy(actor, target, automated=False):
    g = actor.guild
    require(
        target.guild.id == g.id and target.id not in (actor.id, g.owner_id, g.me.id),
        "Protected or invalid member.",
    )
    require(
        g.me.top_role > target.top_role
        and (actor.id == g.owner_id or actor.top_role > target.top_role),
        "Check both staff and bot role hierarchy.",
    )
    if automated:
        require(not target.guild_permissions.administrator, "Administrator protected.")


def safe_role(actor, r, assignment=True):
    g = actor.guild
    require(
        r.guild == g
        and not r.is_default()
        and not r.managed
        and g.me.top_role > r
        and (actor.id == g.owner_id or actor.top_role > r),
        "Protected role or invalid hierarchy.",
    )
    if assignment:
        allowed = d.Permissions.none()
        allowed.update(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            connect=True,
            speak=True,
            add_reactions=True,
            attach_files=True,
            embed_links=True,
            use_external_emojis=True,
            use_application_commands=True,
            change_nickname=True,
            stream=True,
            use_voice_activation=True,
        )
        require(r.permissions <= allowed, "Only basic member roles can be assigned.")
        for ch in g.channels:
            require(
                ch.overwrites_for(r).pair()[0] <= allowed,
                "Role has elevated channel access.",
            )


def feature(c, key):
    return key not in c.get("disabled", [])


@dataclass
class Spec:
    path: str
    area: str
    perm: str
    desc: str
    args: dict
    handler: object

    @property
    def usage(self):
        return self.path + "".join(
            f" [{k}]" if v.default != inspect.Parameter.empty else f" <{k}>"
            for k, v in self.args.items()
        )


def allowed(user, spec, c, ch=None):
    if not user or not getattr(user, "guild", None):
        return False
    if ch and ch.guild != user.guild:
        return False
    if spec.perm == "owner":
        return user.id == user.guild.owner_id
    if spec.perm == "setup":
        return trusted(user, c)
    if not feature(c, spec.area) or spec.path in c.get("blocked", []):
        return False
    if user.id == user.guild.owner_id:
        return True
    p = ch.permissions_for(user) if ch else user.guild_permissions
    if spec.perm and not all(getattr(p, k, False) for k in spec.perm.split("+")):
        return False
    if (
        spec.path.startswith("role ")
        and spec.perm == "manage_roles"
        and not user.guild_permissions.manage_roles
    ):
        return False
    if spec.perm and ch and not p.view_channel:
        return False
    ids = {str(r.id) for r in user.roles}
    rules = c.get("rules", {})
    if any(spec.path in rules.get(i, {}).get("deny", []) for i in ids):
        return False
    grants = {i for i, v in rules.items() if spec.path in v.get("allow", [])}
    return not grants or bool(ids & grants)


TYPES = dict(
    member=d.Member,
    role=d.Role,
    text=d.TextChannel,
    voice=d.VoiceChannel,
    category=d.CategoryChannel,
    attachment=d.Attachment,
    int=int,
    bool=bool,
    str=str,
)


def parameters(fields):
    args = {}
    for field in fields.split():
        key, _, typ = field.partition(":")
        optional = key.endswith("?")
        key = key.rstrip("?")
        args[key] = commands.Parameter(
            key,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            annotation=TYPES[typ or "str"],
            default=None if optional else inspect.Parameter.empty,
        )
    return args


async def reply(ctx, text=None, private=True, **kwargs):
    if text and ctx.guild:
        c = ctx.bot.store.config(ctx.guild.id)
        if c.get("tone") == "casual":
            variants = {
                "Done.": ("Done!", "हो गया!", "Ho gaya!"),
                "No entries.": (
                    "Nothing here yet.",
                    "अभी कोई जानकारी नहीं है।",
                    "Abhi kuch nahi hai.",
                ),
                "AFK enabled.": (
                    "You're away. See you soon!",
                    "आप अभी दूर हैं।",
                    "AFK laga diya!",
                ),
                "Queue empty.": (
                    "No tracks lined up.",
                    "कतार खाली है।",
                    "Queue khaali hai.",
                ),
                "Nothing playing.": (
                    "Nothing playing yet.",
                    "अभी कुछ नहीं चल रहा।",
                    "Abhi kuch nahi chal raha.",
                ),
                "Midnight Interface • updated.": (
                    "Room updated!",
                    "कमरा अपडेट हो गया।",
                    "Room update ho gaya!",
                ),
                "Role settings updated.": (
                    "Roles updated!",
                    "भूमिकाएँ अपडेट हो गईं।",
                    "Roles update ho gaye!",
                ),
                "Ticket updated.": (
                    "Ticket updated!",
                    "टिकट अपडेट हो गया।",
                    "Ticket update ho gaya!",
                ),
            }
            if text in variants:
                text = variants[text][
                    {"english": 0, "hindi": 1, "hinglish": 2}[
                        c.get("language", "english")
                    ]
                ]
    if text and len(text) > 1900:
        kwargs["file"] = file(text, "result.txt")
        text = "See attached report."
    if private and not ctx.interaction:
        return await ctx.author.send(text, **kwargs)
    return await ctx.send(text, ephemeral=private, **kwargs)


async def report_error(ctx, error):
    err = getattr(error, "original", error)
    if isinstance(err, Refused):
        msg = str(err)
    elif isinstance(err, commands.UserInputError):
        msg = "Check the arguments with /help. Quote multi-word prefix arguments."
    elif isinstance(err, d.Forbidden):
        msg = (
            "Discord denied this action. Check permissions, role order and DM settings."
        )
    elif isinstance(err, d.NotFound):
        msg = "That Discord resource is no longer available."
    elif isinstance(err, ValueError):
        msg = "Invalid value. Check the command format or refresh outdated settings."
    elif isinstance(err, commands.CommandNotFound):
        return
    else:
        logging.error(
            "command_failure kind=%s path=%s",
            type(err).__name__,
            ctx.command,
            exc_info=err,
        )
        msg = "Action failed. Check permissions or try again later."
    try:
        await ctx.send(msg, ephemeral=True)
    except d.HTTPException:
        pass


class Confirm(d.ui.View):
    def __init__(self, uid):
        super().__init__(timeout=45)
        self.uid = uid
        self.ok = False

    @d.ui.button(label="Confirm", style=d.ButtonStyle.danger)
    async def confirm(self, i, b):
        if i.user.id != self.uid:
            return await i.response.send_message(
                "This confirmation belongs to someone else.", ephemeral=True
            )
        self.ok = True
        await i.response.edit_message(content="Confirmed.", view=None)
        self.stop()

    @d.ui.button(label="Cancel")
    async def cancel(self, i, b):
        if i.user.id == self.uid:
            await i.response.edit_message(content="Cancelled.", view=None)
            self.stop()


async def confirm(ctx, msg):
    view = Confirm(ctx.author.id)
    await reply(ctx, msg, view=view)
    await view.wait()
    require(view.ok, "Cancelled or expired.")
    authorize(ctx, ctx.bot.registry[ctx.command.qualified_name])


def authorize(ctx, spec, ch=None):
    require(ctx.guild, "Run this in a server.")
    m = ctx.guild.get_member(ctx.author.id)
    require(
        m and allowed(m, spec, ctx.bot.store.config(ctx.guild.id), ch or ctx.channel)
    )
    ctx.author = m


def register(bot, area, path, perm, desc, fields, handler):
    args = parameters(fields)
    spec = Spec(path, area, perm, desc, args, handler)
    assert path not in bot.registry
    bot.registry[path] = spec

    async def invoke(ctx, *values, **kwargs):
        authorize(ctx, spec)
        options = dict.fromkeys(args)
        options.update(zip(args, values, strict=False))
        options.update(kwargs)
        for val in options.values():
            if isinstance(val, (d.Member, d.Role, d.abc.GuildChannel)):
                require(val.guild == ctx.guild)
        key = (ctx.guild.id, ctx.author.id)
        require(time.monotonic() >= bot.cool.get(key, 0), "Slow down a second.")
        bot.cool[key] = time.monotonic() + 1
        if ctx.interaction:
            await ctx.interaction.response.defer(ephemeral=True, thinking=True)
        await spec.handler(ctx, path, **options)

    invoke.__signature__ = inspect.Signature(
        [
            commands.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD),
            *args.values(),
        ]
    )
    parts = path.split()
    if len(parts) > 1:
        group = bot.get_command(parts[0])
        if not group:

            async def hint(ctx):
                if ctx.command.name == "setup" and not ctx.subcommand_passed:
                    ctx.command = bot.get_command("setup start")
                    return await ctx.command.callback(ctx)
                await ctx.send(f"Use {ctx.prefix}help {ctx.command.name}")

            group = commands.hybrid_group(
                name=parts[0],
                description=f"Manage {parts[0]}",
                invoke_without_command=True,
            )(hint)
            d.app_commands.guild_only()(group)
            bot.add_command(group)
        dest = group
    else:
        dest = bot
    cmd = commands.hybrid_command(name=parts[-1], description=desc, help=desc)(invoke)
    if dest == bot:
        d.app_commands.guild_only()(cmd)
    dest.add_command(cmd)


class Module(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store

    def add(self, area, path, perm, desc, fields="", handler=None):
        register(self.bot, area, path, perm, desc, fields, handler or self.handle)

    def cfg(self, g):
        return self.db.config(g.id)

    async def log(self, g, kind, text):
        ch = g.get_channel(self.cfg(g).get("channels", {}).get(kind, 0))
        if ch and (
            kind not in {"security", "moderation", "tickets", "activity", "reports"}
            or not ch.permissions_for(g.default_role).view_channel
        ):
            try:
                await ch.send(text[:1950])
            except d.HTTPException:
                logging.warning("log_delivery_failed guild=%s kind=%s", g.id, kind)

    async def case(self, g, actor, target, action, reason, seconds=0):
        num = await self.db.run(
            "INSERT INTO cases(g,actor,target,action,reason,at,duration) VALUES(?,?,?,?,?,?,?)",
            g.id,
            actor.id,
            target,
            action,
            reason,
            now(),
            seconds,
        )
        summary = f"Case #{num} • {action} • actor {actor.id} • target {target} • <t:{now()}:f> • {seconds}s • {reason}"
        await self.log(g, "moderation", summary)
        return summary
