#!/usr/bin/env python3
"""FaLithmV-RCB entry point.

    python main.py            run the Rubika bot (needs RUBIKA_TOKEN)
    python main.py --check    validate configuration, databases and algorithms, then exit (no network)
    python main.py --profile [MESSAGES]   measure CPU time and memory on this machine; with a number also a long run
    python main.py --chat     talk to the same pipeline in the terminal, without Rubika
    python main.py --sandbox FILE [--permit history,facts]   approve an external algorithm for the isolated process
    python main.py --trust FILE                              approve one you have read; it runs with the bot's own rights
    python main.py --revoke FILE                             withdraw an approval
"""
import argparse
import asyncio
import logging
import os
import signal
import sys
import time

from falithmv.files import exposed
from rcb.config import Settings, load_dotenv
from rcb.logs import Redactor, setup_logging

log = logging.getLogger("rcb.main")


class ConsoleTransport:
    """Local private chat for trying the bot without a token."""

    async def send(self, chat_id, text, reply_to=""):
        print(f"\nفالیتم: {text}\n", flush=True)

    async def chat_info(self, chat_id):
        return {}


async def chat(settings, redact):
    from rcb.runtime import Incoming, Runtime
    runtime = Runtime(settings, ConsoleTransport(), redact=redact)
    await runtime.start()
    print("گفتگو با فالیتم؛ برای خروج Ctrl+D")
    try:
        while True:
            line = await asyncio.to_thread(sys.stdin.readline)
            if not line:
                break
            if line.strip():
                now = time.time()
                await runtime.on_message(Incoming("b0console", f"c{time.time_ns()}", "u0console", line.strip(), now))
    finally:
        await runtime.stop()


async def check(settings, redact) -> int:
    from rcb.runtime import Runtime
    settings.engine.web_enabled = False                      # a check never touches the network
    runtime = Runtime(settings, ConsoleTransport(), redact=redact)
    errors = runtime.engine.load_errors
    print(f"algorithms: {len(runtime.engine)}  databases: ok  mode: {settings.mode}  token: {'set' if settings.token else 'MISSING'}")
    unknown = [p for p in settings.engine.providers if p not in runtime.engine.web.providers]
    if unknown:
        print("unknown search sites in RCB_SEARCH_PROVIDERS, ignored:", ", ".join(unknown))
    for name, why in runtime.engine.skipped.items():
        print(f"external algorithm {name}: {why}")
    print("plugin sandbox:", runtime.engine.sandbox.problem((settings.db_path,)) or "works on this machine")
    for e in errors:
        print("algorithm error:", e)
    open_files = exposed(settings.data_dir)
    print("file permissions:", "owner only" if not open_files else "readable by other users: " + ", ".join(open_files[:10]))
    print("note: the databases are not encrypted at rest; use disk encryption if others have access to the machine")
    await runtime.stop()
    return 1 if errors else 0


def approve(settings, args) -> int:
    from falithmv.plugins import PERMISSIONS, Approvals, PluginError
    approvals = Approvals(settings.engine.approvals_path)
    try:
        if args.revoke:
            approvals.revoke(args.revoke)
            print("approval withdrawn; restart the bot")
            return 0
        permissions = [p.strip() for p in args.permit.split(",") if p.strip()]
        approvals.approve(args.trust or args.sandbox, "trusted" if args.trust else "sandboxed", permissions)
    except (PluginError, OSError, SyntaxError) as e:
        print(f"not approved: {e}", file=sys.stderr)
        return 2
    if args.trust:
        print("approved. This file runs inside the bot: it can read every chat, the token and your files. Only trust code you have read.")
    else:
        print("approved for the sandbox. It sees each message that contains one of its triggers" + "".join(f"; {PERMISSIONS[p]}" for p in permissions) + ".")
    print("The approval covers exactly this version of the file. Copy it to algorithm/ if it is not there yet, then restart the bot.")
    return 0


def connect(settings):
    """Builds the Rubika application; waits for the network instead of dying at boot."""
    import requests
    from rcb.rubika import RubikaApp
    delay = 2
    while True:
        try:
            return RubikaApp(settings.token, settings.data_dir, settings.api_base)
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            if code in (400, 401, 403, 404):
                raise SystemExit(f"Rubika rejected the request (HTTP {code}). Check RUBIKA_TOKEN.") from None
            log.warning("Rubika answered HTTP %s, retrying in %ss", code, delay)
        except requests.RequestException as e:
            log.warning("cannot reach Rubika (%s), retrying in %ss", type(e).__name__, delay)
        time.sleep(delay)
        delay = min(delay * 2, 60)


def main() -> int:
    ap = argparse.ArgumentParser(description="FaLithmV-RCB, a Persian conversational bot for Rubika")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate the installation and exit")
    mode.add_argument("--chat", action="store_true", help="chat in the terminal without Rubika")
    mode.add_argument("--profile", nargs="?", type=int, const=0, metavar="MESSAGES",
                      help="measure CPU time and memory on this machine and exit (no network); with a number also simulate that many messages over 60 days")
    for name, text in (("--sandbox", "approve an external algorithm; it runs in an isolated process"),
                       ("--trust", "approve an external algorithm you have read; it can do everything the bot can"), ("--revoke", "withdraw an approval")):
        mode.add_argument(name, metavar="FILE", help=text)
    ap.add_argument("--permit", default="", help="with --sandbox: comma-separated extra data the algorithm may see (history, facts)")
    args = ap.parse_args()
    if args.permit and not args.sandbox:
        ap.error("--permit only applies to --sandbox")
    os.umask(0o077)                                           # every file the bot creates belongs to its user alone
    load_dotenv()
    try:
        settings = Settings.from_env()
        redact: Redactor = setup_logging("WARNING" if args.chat else settings.log_level, settings.log_json,
                                         (settings.token, settings.webhook_secret))
    except ValueError as e:                                   # ConfigError or an unknown log level
        print(f"configuration error: {e}", file=sys.stderr)
        return 2
    if args.trust or args.sandbox or args.revoke:
        return approve(settings, args)
    if settings.mode == "webhook" and not args.chat and args.profile is None and not (settings.webhook_url.startswith("https://") and len(settings.webhook_secret) >= 16):
        print("webhook mode needs RCB_WEBHOOK_URL (https://...) and RCB_WEBHOOK_SECRET (16+ characters)", file=sys.stderr)
        return 2
    if args.check:
        return asyncio.run(check(settings, redact))
    if args.profile is not None:
        from rcb.profiling import endurance, profile
        logging.disable(logging.WARNING)
        asyncio.run(profile(settings))
        if args.profile:
            asyncio.run(endurance(settings, args.profile))
        return 0
    if args.chat:
        settings.batch_window = 0.0
        asyncio.run(chat(settings, redact))
        return 0
    if not settings.token:
        print("RUBIKA_TOKEN is not set. Copy .env.example to .env and fill it in, or try: python main.py --chat", file=sys.stderr)
        return 2

    from rcb.rubika import InvalidToken, RubikaBridge, RubikaTransport
    from rcb.runtime import Runtime
    try:
        app = connect(settings)
    except InvalidToken as e:
        print(e, file=sys.stderr)
        return 2

    async def run():
        runtime = Runtime(settings, RubikaTransport(app), redact=redact)
        runtime.participation.set_names((*settings.bot_names, app.bot_info.username, app.bot_info.bot_title))
        bridge = RubikaBridge(app, runtime)
        task = asyncio.ensure_future(bridge.serve_webhook(settings) if settings.mode == "webhook" else bridge.poll(settings))
        try:                                              # systemd and Docker stop services with SIGTERM
            asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
        except NotImplementedError:                       # Windows
            pass
        try:
            await task
        except asyncio.CancelledError:
            log.info("stopped")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        log.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
