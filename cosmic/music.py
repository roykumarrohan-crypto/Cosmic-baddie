import asyncio
import io
import random
from dataclasses import dataclass, field

import discord as d

from .core import Module, feature, reply, require
from .settings import setting
from .store import now


class UploadAudio(d.FFmpegPCMAudio):
    """Reap the child and release pipe handles when interrupted mid-track."""

    def cleanup(self):
        process = getattr(self, "_process", None)
        if not process:
            return
        super().cleanup()
        process.wait(timeout=5)
        if process.stdout:
            process.stdout.close()
        if process.stdin:
            process.stdin.close()


@dataclass
class Player:
    queue: list = field(default_factory=list)
    current: object = None
    volume: int = 60
    loop: bool = False
    autoplay: bool = False
    idle: int = field(default_factory=now)
    generation: int = 0
    channel: object = None


class Music(Module):
    def install(self):
        self.players = {}
        for cmd, desc, args in [
            (
                "play",
                "Play an authorized audio attachment • MP3, WAV, FLAC or OGG",
                "track:attachment",
            ),
            ("pause", "Pause playback", ""),
            ("resume", "Resume playback", ""),
            ("skip", "Skip current audio", ""),
            ("stop", "Clear the queue and disconnect", ""),
            ("queue", "View upcoming audio", ""),
            ("shuffle", "Shuffle pending tracks", ""),
            ("loop", "Repeat the current track", "enabled:bool"),
            ("volume", "Change volume from 1 to 100", "percent:int"),
            ("nowplaying", "Show the current track", ""),
            ("autoplay", "Rotate completed uploads through the queue", "enabled:bool"),
            ("remove", "Remove a pending track by position", "position:int"),
            ("clear", "Clear queued audio", ""),
            ("join", "Connect to your voice channel", ""),
            ("leave", "Disconnect and clear playback", ""),
        ]:
            self.add("music", cmd, "", desc, args)

    async def handle(self, ctx, path, **args):
        g = ctx.guild
        c = self.cfg(g)
        a = ctx.author
        async with self.bot.locks[("player", g.id)]:
            state = self.players.setdefault(
                g.id,
                Player(volume=setting(c, "volume"), autoplay=setting(c, "autoplay")),
            )
            if path == "queue":
                return await reply(
                    ctx,
                    "\n".join(
                        f"{n} • {t.filename}" for n, t in enumerate(state.queue, 1)
                    )
                    or "Queue empty.",
                )
            if path == "nowplaying":
                return await reply(
                    ctx, state.current.filename if state.current else "Nothing playing."
                )
            if c.get("dj"):
                require(
                    a.id == g.owner_id or any(r.id in c["dj"] for r in a.roles),
                    "DJ role required.",
                )
            vc = g.voice_client
            require(
                a.voice
                and a.voice.channel
                and (not vc or vc.channel == a.voice.channel),
                "Join the same voice channel first.",
            )
            if path == "play":
                t = args["track"]
                require(
                    t.size <= 16 * 1024**2
                    and t.filename.lower().endswith((".mp3", ".wav", ".flac", ".ogg")),
                    "Upload an authorized MP3/WAV/FLAC/OGG up to 16 MiB.",
                )
                require(len(state.queue) < setting(c, "queuesize"), "Queue full.")
            if not vc and path in ("play", "join"):
                try:
                    vc = await a.voice.channel.connect(timeout=12, reconnect=True)
                except (
                    d.ClientException,
                    TimeoutError,
                    RuntimeError,
                    d.ConnectionClosed,
                ):
                    return await reply(
                        ctx,
                        "Unable to connect. Check voice permissions and host UDP support.",
                    )
                state.idle = now()
            require(vc and vc.is_connected(), "No active connection.")
            state.channel = ctx.channel
            if path == "play":
                state.queue.append(t)
                if not state.current:
                    await self.advance(g, state)
                require(
                    state.current,
                    "Playback unavailable. Check the file and FFmpeg installation.",
                )
            elif path in ("stop", "leave"):
                self.players.pop(g.id, None)
                await vc.disconnect(force=True)
            elif path == "skip":
                require(state.current, "Nothing playing.")
                state.generation += 1
                vc.stop()
                await self.advance(g, state)
            elif path == "pause":
                require(vc.is_playing(), "Nothing playing.")
                vc.pause()
            elif path == "resume":
                require(vc.is_paused(), "Nothing paused.")
                vc.resume()
            elif path == "shuffle":
                random.shuffle(state.queue)
            elif path == "clear":
                state.queue.clear()
            elif path == "remove":
                require(
                    1 <= args["position"] <= len(state.queue), "Invalid queue position."
                )
                state.queue.pop(args["position"] - 1)
            elif path == "volume":
                require(1 <= args["percent"] <= 100, "Use 1–100.")
                state.volume = args["percent"]
                if vc.source:
                    vc.source.volume = state.volume / 100
            elif path in ("loop", "autoplay"):
                setattr(state, path, args["enabled"])
        await reply(ctx, "Audio • " + path + " complete.")

    async def advance(self, g, state):
        state.current = None
        state.idle = now()
        while state.queue and g.voice_client and feature(self.cfg(g), "music"):
            t = state.queue.pop(0)
            state.generation += 1
            seq = state.generation
            loop = asyncio.get_running_loop()

            def done(error, seq=seq, loop=loop):
                asyncio.run_coroutine_threadsafe(
                    self.finished(g, state, seq, error), loop
                )

            source = None
            try:
                source = d.PCMVolumeTransformer(
                    UploadAudio(
                        io.BytesIO(await t.read()),
                        pipe=True,
                        before_options="-protocol_whitelist pipe,fd -format_whitelist mp3,wav,flac,ogg -t 1800",
                        options="-vn",
                    ),
                    volume=state.volume / 100,
                )
                g.voice_client.play(source, after=done)
                state.current = t
                return
            except (d.DiscordException, RuntimeError, OSError):
                if source:
                    source.cleanup()
                await state.channel.send("Could not open audio. Skipping this track.")

    async def finished(self, g, state, seq, error):
        async with self.bot.locks[("player", g.id)]:
            if self.players.get(g.id) is not state or seq != state.generation:
                return
            if not error and now() - state.idle >= 2:
                if state.loop:
                    state.queue.insert(0, state.current)
                elif state.autoplay:
                    state.queue.append(state.current)
            await self.advance(g, state)

    async def tick(self, g):
        state = self.players.get(g.id)
        if not state:
            return
        c = self.cfg(g)
        if (
            not feature(c, "music")
            or not state.current
            and not setting(c, "stay")
            and now() - state.idle >= setting(c, "idle")
        ):
            self.players.pop(g.id, None)
            if g.voice_client:
                await g.voice_client.disconnect(force=True)
