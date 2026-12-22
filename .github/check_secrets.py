"""Fails when a tracked file or an added line anywhere in the history looks like a credential. No dependencies.

Prints where, never what: the log of a public repository is public too.
"""
import re
import subprocess
import sys

SHAPES = {
    "Rubika bot token": re.compile(r"(?<![A-Za-z0-9+/=])[A-Z]{4,8}[A-Z0-9]{34,90}(?![A-Za-z0-9+/=])"),
    "GitHub token": re.compile(r"gh[opsur]_[A-Za-z0-9]{36}|github_pat_\w{50}"),
    "private key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s*[A-Za-z0-9+/]{20}"),
    "cloud or messenger key": re.compile(r"AKIA[0-9A-Z]{16}|AIza[\w-]{35}|xox[abprs]-[\w-]{20}|(?<!\d)\d{9,10}:[\w-]{35}(?!\w)"),
    "filled-in setting": re.compile(r"^(?:export )?(?:RUBIKA_TOKEN|RCB_WEBHOOK_SECRET) *= *[\"']?(?!your|<|\$|\{|os\.|test|x{3})[A-Za-z0-9]{16}", re.M),
}


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def kinds(text):
    for kind, shape in SHAPES.items():
        for m in shape.finditer(text):
            if len(set(m[0])) >= 12:                      # «AAAA…» and other obvious stand-ins of the tests
                yield kind
                break


def main():
    found = set()
    for name in git("ls-files", "-z").split("\0"):
        if name:
            base = name.rsplit("/", 1)[-1]
            if (base.startswith(".env") and base != ".env.example") or base.endswith((".db", ".pem", ".key")):
                found.add(f"{name}: this file must not be in the repository")
            found.update(f"{name}: {k}" for k in kinds(git("show", f"HEAD:{name}")))
    commit = where = ""
    for line in git("log", "-p", "--all", "--no-color", "--format=commit %h", "--unified=0").splitlines():
        if line.startswith("commit "):
            commit = line[7:]
        elif line.startswith("+++ "):
            where = line[6:]
        elif line.startswith("+"):
            found.update(f"{where} in {commit}: {k}" for k in kinds(line[1:]))
    print("\n".join(sorted(found)) or "no credentials found in the files or the history")
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
