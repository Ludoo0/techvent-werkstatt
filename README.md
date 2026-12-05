# 🎄 North Pole Platform

> My [Techvent](https://techvent.ludoo.dev) workshop: 24 doors, 24 technologies, one platform.

> [!TIP]
> **Just created this repo from the template?** Welcome, elf! 🧝 Open [techvent.ludoo.dev](https://techvent.ludoo.dev), start with [Day 0](https://techvent.ludoo.dev/start/), and solve one door per day. Set your level in [`techvent.toml`](techvent.toml) and check your work with `./techvent check <day>`. You'll rewrite this README into your portfolio page on day 24, so feel free to delete this box.

The IT at the North Pole dates back to 1823. Wishes arrive by carrier pigeon, and the sleigh server lives under the head elf's desk. Over 24 days I modernise it piece by piece, from a shell pipeline to an AI agent.

## Advent progress

<!-- techvent:progress:start -->
**0/24 doors done** ⬜⬜⬜⬜⬜⬜⬜⬜⬜⬜⬜⬜

| | | | | | |
|:-:|:-:|:-:|:-:|:-:|:-:|
| **1** ⬜<br><sub>Terminal & Shell</sub> | **2** ⬜<br><sub>Git & GitHub</sub> | **3** ⬜<br><sub>How the Internet works</sub> | **4** ⬜<br><sub>HTTP & REST APIs</sub> | **5** ⬜<br><sub>Your first API</sub> | **6** ⬜<br><sub>Hashes & crypto</sub> |
| **7** ⬜<br><sub>Databases & SQL</sub> | **8** ⬜<br><sub>Testing & TDD</sub> | **9** ⬜<br><sub>Docker</sub> | **10** ⬜<br><sub>CI/CD</sub> | **11** ⬜<br><sub>Linux admin</sub> | **12** ⬜<br><sub>Cloud & IaC</sub> |
| **13** ⬜<br><sub>Subnets & firewalls</sub> | **14** ⬜<br><sub>Microcontrollers</sub> | **15** ⬜<br><sub>Sensors & MQTT</sub> | **16** ⬜<br><sub>Observability</sub> | **17** ⬜<br><sub>Auth & OWASP</sub> | **18** ⬜<br><sub>Kubernetes</sub> |
| **19** ⬜<br><sub>LLMs & prompting</sub> | **20** ⬜<br><sub>Embeddings & RAG</sub> | **21** ⬜<br><sub>Agents & MCP</sub> | **22** ⬜<br><sub>Algorithms & graphs</sub> | **23** ⬜<br><sub>Incident response</sub> | **24** ⬜<br><sub>Portfolio</sub> |

<sub>Updated automatically by the door-check workflow · run <code>python techvent.py status</code> locally</sub>
<!-- techvent:progress:end -->

## What's inside

| Area | Path | Doors |
|---|---|---|
| 🧩 Wishlist API (FastAPI, SQLite, pytest) | [`wishlist-api/`](wishlist-api/) | 5, 7, 8, 17 |
| 📦 Containers & CI/CD | [`wishlist-api/Dockerfile`](wishlist-api/), [`.github/workflows/`](.github/workflows/) | 9, 10 |
| ☁️ Infrastructure (Linux, OpenTofu, Kubernetes) | [`infra/`](infra/) | 11, 12, 18 |
| 🔌 Firmware (ESP32 / Raspberry Pi, MQTT) | [`firmware/`](firmware/) | 14, 15 |
| 📈 Observability (Prometheus, Grafana) | [`observability/`](observability/) | 16 |
| 🤖 AI (LLM classifier, RAG, MCP agent) | [`ai/`](ai/) | 19, 20, 21 |
| 🗺️ Algorithms (sleigh routing) | [`algorithms/`](algorithms/) | 22 |
| 🚨 Incidents | [`postmortems/`](postmortems/) | 23 |
| 📝 Notes & architecture | [`notes/`](notes/), [`docs/`](docs/) | all, 24 |

## Getting started

```bash
# needs Python 3.11+ – works in bash, zsh, Git Bash and PowerShell
./techvent check 1      # check a single door
./techvent status       # all doors at a glance
```

Set your level and preferred tech paths in [`techvent.toml`](techvent.toml).
On every push, the **door-check** workflow verifies your doors and updates the progress calendar above. Run `git pull` afterwards to get the updated README.
If you protect `main` with a ruleset, the bot needs a way through: see the comment in [`.github/workflows/door-check.yml`](.github/workflows/door-check.yml).

## License

[MIT](LICENSE)
