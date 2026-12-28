import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS records(g INTEGER, section TEXT, k TEXT, value TEXT NOT NULL, PRIMARY KEY(g,section,k));
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY AUTOINCREMENT,g INTEGER,actor INTEGER,target INTEGER,action TEXT,reason TEXT,at INTEGER,duration INTEGER,active INTEGER DEFAULT 1);
CREATE INDEX IF NOT EXISTS history ON cases(g,target,id);
CREATE TABLE IF NOT EXISTS points(g INTEGER,u INTEGER,day TEXT,chat INTEGER DEFAULT 0,voice INTEGER DEFAULT 0,PRIMARY KEY(g,u,day));
PRAGMA user_version=1;
"""


def now():
    return int(time.time())


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = asyncio.Lock()
        self.configs = {}

    async def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = await aiosqlite.connect(self.path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        version = (await self.rows("pragma user_version"))[0][0]
        if version > 1:
            await self.db.close()
            raise RuntimeError("Newer database schema. Upgrade first.")
        await self.db.executescript(
            "PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;" + SCHEMA
        )
        for r in await self.rows(
            "select g,value from records where section='config' and k='live'"
        ):
            self.configs[r[0]] = json.loads(r[1])
        return self

    async def rows(self, sql, *args):
        async with self.lock:
            return await self.db.execute_fetchall(sql, args)

    async def run(self, sql, *args):
        async with self.lock:
            return (await self.db.execute(sql, args)).lastrowid

    async def get(self, g, s, k, default=None):
        rows = await self.rows(
            "select value from records where g=? and section=? and k=?", g, s, str(k)
        )
        return json.loads(rows[0][0]) if rows else default

    async def items(self, g, s):
        return {
            k: json.loads(v)
            for k, v in await self.rows(
                "select k,value from records where g=? and section=?", g, s
            )
        }

    async def put(self, g, s, k, v):
        await self.run(
            "insert or replace into records values(?,?,?,?)",
            g,
            s,
            str(k),
            json.dumps(v),
        )

    async def delete(self, g, s, k):
        await self.run(
            "delete from records where g=? and section=? and k=?", g, s, str(k)
        )

    def config(self, g):
        return self.configs.get(g, {"version": 0})

    async def apply(self, g, c):
        async with self.lock:
            old = self.config(g)
            if c.get("version") != old["version"]:
                raise ValueError(
                    "Settings changed. Discard the outdated draft and reopen setup."
                )
            saved = {**c, "version": old["version"] + 1}
            await self.db.execute("BEGIN IMMEDIATE")
            try:
                await self.db.executemany(
                    "insert or replace into records values(?,?,?,?)",
                    [
                        (g, "backup", str(old["version"]), json.dumps(old)),
                        (g, "config", "live", json.dumps(saved)),
                    ],
                )
                await self.db.commit()
            except BaseException:
                await self.db.rollback()
                raise
            self.configs[g] = saved
            return saved

    async def backup(self, path):
        async with self.lock:
            with open(path, "xb"):
                pass
            dest = sqlite3.connect(path, check_same_thread=False)
            try:
                await self.db.backup(dest)
            finally:
                dest.close()


def restore(source, target):
    if not Path(source).is_file():
        raise ValueError("Missing backup")
    with sqlite3.connect(source) as db:
        if (
            db.execute("pragma integrity_check").fetchone()[0] != "ok"
            or db.execute("pragma user_version").fetchone()[0] != 1
        ):
            raise ValueError("Invalid backup")
        for table in ("records", "cases", "points"):
            db.execute(f"select * from {table} limit 0")
        with open(target, "xb"):
            pass
        dest = sqlite3.connect(target)
        try:
            db.backup(dest)
        finally:
            dest.close()


if __name__ == "__main__":
    import sys

    from dotenv import load_dotenv

    load_dotenv()

    async def main():
        action, filename = sys.argv[1:]
        path = os.getenv("DB_PATH", "data/cosmic.db")
        if action == "restore":
            restore(filename, path)
        elif action == "backup":
            if not Path(path).exists():
                raise ValueError("Missing database")
            db = await Store(path).open()
            try:
                await db.backup(filename)
            finally:
                await db.db.close()
        else:
            raise ValueError("Use backup or restore")

    asyncio.run(main())
