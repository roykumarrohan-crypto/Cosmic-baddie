import asyncio
import importlib
import json
import logging
import os
import sys
import time
from collections import defaultdict

import aiohttp
import discord as d
from discord.ext import commands, tasks
from dotenv import load_dotenv

from cosmic.core import report_error
from cosmic.store import Store

MODULES = "setup.Setup moderation.Moderation security.Security panels.Panels roles.Roles tickets.Tickets voice.Voice community.Community levels.Levels music.Music utility.Utility navigation.Navigation".split()


async def prefix(bot, message):
    return (
        bot.store.config(message.guild.id).get("prefix", "!") if message.guild else "!"
    )


class Cosmic(commands.Bot):
    def __init__(self):
        intents = d.Intents.default()
        intents.members = intents.message_content = intents.presences = True
        super().__init__(
            command_prefix=prefix,
            intents=intents,
            help_command=None,
            allowed_mentions=d.AllowedMentions.none(),
        )
        self.registry = {}
        self.cool = {}
        self.locks = defaultdict(asyncio.Lock)
        self.store = Store(os.getenv("DB_PATH", "data/cosmic.db"))
        self.started = time.time()
        self.last_sync = 0
        self.sync_lock = asyncio.Lock()

    async def load_modules(self):
        for item in MODULES:
            mod, name = item.split(".")
            cog = getattr(importlib.import_module("cosmic." + mod), name)(self)
            await self.add_cog(cog)
            cog.install()

    async def sync_commands(self):
        async with self.sync_lock:
            if self.last_sync and time.time() - self.last_sync < 300:
                return "Recently synchronized."
            guild = os.getenv("DEV_GUILD_ID")
            dest = d.Object(id=int(guild)) if guild else None
            if dest:
                self.tree.copy_global_to(guild=dest)
            result = await self.tree.sync(guild=dest)
            self.last_sync = time.time()
            return f"Synced {len(result)} root commands."

    async def setup_hook(self):
        await self.store.open()
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
        await self.load_modules()
        if os.getenv("SYNC_COMMANDS", "1") == "1":
            await self.sync_commands()
        if os.getenv("OAUTH_REDIRECT"):
            from cosmic.web import start

            self.runner = await start(self)
        self.worker.start()

    async def on_message(self, message):
        if not message.guild or message.author.bot:
            return
        if await self.get_cog("Security").inspect_message(message):
            return
        ctx = await self.get_context(message)
        if ctx.valid:
            return await self.invoke(ctx)
        for cog in self.cogs.values():
            if hasattr(cog, "chat") and await cog.chat(message):
                return

    async def on_ready(self):
        logging.info(
            "ready guilds=%s commands=%s", len(self.guilds), len(self.registry)
        )

    async def on_command_error(self, ctx, error):
        await report_error(ctx, error)

    @tasks.loop(seconds=20)
    async def worker(self):
        self.cool = {k: v for k, v in self.cool.items() if v > time.monotonic()}
        for g in self.guilds:
            if g.unavailable:
                continue
            for cog in self.cogs.values():
                if hasattr(cog, "tick"):
                    try:
                        await cog.tick(g)
                    except Exception:
                        logging.exception(
                            "worker_failed guild=%s module=%s", g.id, cog.qualified_name
                        )

    @worker.before_loop
    async def wait(self):
        await self.wait_until_ready()

    async def close(self):
        self.worker.cancel()
        if hasattr(self, "runner"):
            await self.runner.cleanup()
        if hasattr(self, "session"):
            await self.session.close()
        if hasattr(self.store, "db"):
            await self.store.db.close()
        await super().close()


async def docs():
    bot = Cosmic()
    await bot.load_modules()
    print(len(bot.registry), len(bot.tree.get_commands()))
    lines = [
        "# Cosmic Ki Baddie command reference",
        "",
        "Use / or your server prefix. In prefix mode quote multi-word arguments and supply optional arguments in order. ID arguments are text. Setup requires the owner or an explicitly authorized Discord administrator. Grants are additional restrictions.\n",
    ]
    for area in sorted({s.area for s in bot.registry.values()}):
        lines.extend(
            [
                "## " + area.title(),
                "",
                "Usage | Required Discord permission | Description",
                "---|---|---",
            ]
        )
        for p, s in sorted(bot.registry.items()):
            if s.area == area:
                usage = p + "".join(
                    f" {'[' if a.default is None else '<'}{k} ({a.annotation.__name__}){']' if a.default is None else '>'}"
                    for k, a in s.args.items()
                )
                lines.append(f"`/{usage}` | {s.perm or 'Member'} | {s.desc}")
        lines.append("")
    for cmd in bot.tree.get_commands():
        cmd.to_dict(bot.tree)
    with open("COMMANDS.md", "w", encoding="utf-8") as out:
        out.write("\n".join(lines))


if __name__ == "__main__":
    load_dotenv()
    if "--docs" in sys.argv:
        asyncio.run(docs())
    else:

        class Structured(logging.Formatter):
            def format(self, record):
                event = {
                    "time": self.formatTime(record),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                }
                if record.exc_info:
                    event["exception"] = record.exc_info[0].__name__
                return json.dumps(event)

        handler = logging.StreamHandler()
        handler.setFormatter(Structured())
        logging.basicConfig(level=logging.INFO, handlers=[handler])
        if not os.getenv("DISCORD_TOKEN"):
            raise SystemExit(
                "Set DISCORD_TOKEN in your hosting environment or .env first."
            )
        Cosmic().run(os.environ["DISCORD_TOKEN"], log_handler=None)
