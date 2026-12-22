<p align="right"><b>English</b> · <a href="README.pl.md">Polski</a></p>

<img src="gallery/showcase/hero.webp" alt="Danaco Code MCP: real tools for AI agents" width="100%">

<p align="center">
  <a href="docs/tools.md"><b>Tools</b></a> ·
  <a href="docs/security.md"><b>Security</b></a> ·
  <a href="docs/architecture.md"><b>Architecture</b></a> ·
  <a href="https://github.com/DanacoOfficial/danaco-code-cli"><b>Danaco Code CLI</b></a>
</p>

Danaco Code MCP is the set of tools that an AI agent works with in Danaco Code CLI. It connects through the Model Context Protocol, checks every call and records what was done.

## One task, step by step

<img src="gallery/motion/task.webp" alt="An example task: search, read, edit, test, start a Windows machine, run and commit" width="100%">

The agent finds the place, changes the file, runs the tests and tries the result on a clean machine. The task in the picture is an example.

## Everything behind one connection

<img src="gallery/showcase/tools.webp" alt="82 tools in 11 programs" width="100%">

At the start the agent sees only the names of the groups. It opens a tool when the task needs it, so the conversation stays short. [All tools](docs/tools.md)

## A clean machine for every test

<img src="gallery/showcase/machines.webp" alt="Windows, Android, Linux and Design Studio machines" width="100%">

The agent can see the screen, click, type, install an application and take the results back. The machine is then deleted.

## Under control

| | |
|---|---|
| **Guard** | Paths with secrets and keys are refused, and credentials are masked in results. |
| **Safe writing** | An existing file can be changed only after it was read, and it is saved in one step. |
| **Assignment** | Every profile gets its own programs and machines. |
| **Journal** | Every call leaves a record in the session. |

[More about security](docs/security.md)

## Good to know

- Danaco Code MCP is in use with Danaco Code CLI.
- Machines and the catalogue of programs need a prepared server.
- The package is not available for public download.

## Contact

| | |
|---|---|
| **Licences, demonstrations** | [support@danaco-group.pl](mailto:support@danaco-group.pl) |
| **Questions and ideas** | [Discussions](https://github.com/DanacoOfficial/danaco-code-mcp/discussions) |
| **Security reports** | [Security policy](SECURITY.md) |

## License

Copyright © 2026 Danaco Holding Group Sp. z o.o. All rights reserved. The source code is private. See [LICENSE](LICENSE).
