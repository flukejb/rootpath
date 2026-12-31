# RootPath

Learn Linux in the browser. The task is on the left and a real shell is on the right. It starts at `whoami` and ends with kernel settings, firewalls and broken servers to repair: 13 levels, 111 exercises.

## Run it on the laptop

Needs Ubuntu 24.04 or newer. On the laptop, once:

```bash
sudo apt install podman python3-aiohttp
```

Then, from your Mac, open an SSH session that also forwards the port, and start the app from the repo folder:

```bash
ssh -L 4600:localhost:4600 YOUR-LAPTOP
./run
```

Open <http://localhost:4600> on the Mac. The first start builds the practice machine, which takes a few minutes and needs internet. After that it starts in seconds and works offline.

## Open it from a bookmark

This replaces the two terminal windows. Stop `./run` and any open tunnel first (Ctrl+C in each).

On the laptop, in the repo folder. RootPath then runs in the background and starts at boot:

```bash
deploy/service install
```

On the Mac, in its copy of the repo, with the name you use after `ssh`. A login item then keeps the connection open, and reconnects after sleep:

```bash
deploy/mac-tunnel install YOUR-LAPTOP
```

Bookmark <http://localhost:4600>. To undo either one, run it with `uninstall`. To see what it is doing, use `status`. After a `git pull` on the laptop, run `deploy/service install` again to restart it.

## Run it on AWS

[deploy/aws](deploy/aws/README.md) is a Terraform module that puts RootPath on a small private server behind CloudFront, with HTTPS and a login.

## Stopping

Stop `./run` with Ctrl+C. The practice machine keeps running. To stop that too: `podman stop rootpath`.

## How it works

| Part | What it does |
|------|--------------|
| `content/*.toml` | The course, one file per level |
| `server/` | Python web server: page, progress, checks, terminal |
| `lab/` | Builds the practice machine, an Ubuntu container with systemd |
| `deploy/` | Background service for the laptop, background tunnel for the Mac, Terraform for AWS |
| `web/` | The page. Plain JavaScript, no build step |
| `tests/exercises.py` | Plays every exercise with its model solution |

- **Checking** happens after every command. The server looks at the state of the machine, at what you ran, or at the answer you typed.
- **Saving** is automatic: finished exercises, answers in progress, hints used, notes, and where you left off. It is one file, `~/.local/share/rootpath/progress.db`.
- **Reset machine** throws the practice machine away and starts a new one. Progress is kept.

## Safety

- The practice machine is a **rootless** Podman container. Root inside it is an ordinary user outside it. The app refuses to run as root.
- It has no network connection. The network in the exercises is simulated inside it, so it can't reach your LAN, the laptop's services or k3s.
- The web server listens on `127.0.0.1` only and has **no login**. Whoever can open the page gets a shell in the container. Put a login in front before using it on a domain or on the LAN. `deploy/aws` does that in CloudFront.

## Settings

| Variable | Default | Meaning |
|----------|---------|---------|
| `LAB_PORT` | `4600` | Web port |
| `LAB_MEMORY` | `1g` | Memory limit for the practice machine. `0` turns it off |
| `LAB_DATA_DIR` | `~/.local/share/rootpath` | Where progress is kept |
| `LAB_BEHIND_PROXY` | off | `1` accepts any host name over HTTPS. Only for use behind a proxy that has its own login, such as `deploy/aws` |
| `APP_NAME` | `RootPath` | Name shown on the page |

## Add an exercise

Add a block to a file in `content/`:

```toml
[[lessons.exercises]]
id = "touch-file"                 # unique, and never changes: progress is stored under it
title = "Make a file"
prompt = "Create `~/a.txt`."
hints = ["`touch ~/a.txt`"]
setup = "rm -f $H/a.txt"          # runs as root first. $H is /home/student
check = "[ -f $H/a.txt ]"         # exit 0 means done. What it echoes is shown on failure
solution = "touch ~/a.txt"
explain = "Shown when it is done."
```

Instead of `check`, or as well as it:

- `ran = 'regex'` needs a matching command that succeeded. `any_exit = true` also accepts failed ones.
- `answer = "command"` compares what you type in the box with each line the command prints.
- `accept = ["a", "b"]` is a fixed list of right answers.

Then test it on a separate machine, by exercise or level id. With no ids it plays the whole course.

```bash
LAB_CONTAINER=lab-test python3 -m tests.exercises touch-file
podman rm -f lab-test
```

xterm.js (MIT) and IBM Plex (OFL) are bundled, with their licences beside them.

RootPath is under the [MIT licence](LICENSE).
