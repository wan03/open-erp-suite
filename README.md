# open-erp-suite

An open-source business suite on **Odoo Community 19.0**. It brings together:

- stock Odoo Community;
- a pinned set of [OCA](https://github.com/OCA) modules;
- new modules for what no open project covers yet: Dominican e-CF electronic invoicing and DGII 606/607 reports, marketing automation, and more.

Our modules are LGPL-3, or AGPL-3 where they depend on an AGPL-3 module: each module's
`__manifest__.py` says which. The licence texts are [LICENSE](LICENSE) (LGPL-3, with
[COPYING](COPYING), the GPL-3 it builds on) and [LICENSE-AGPL-3](LICENSE-AGPL-3). See
[standards/licences.md](standards/licences.md). Anyone can self-host it with no per-user
licence.

The new modules are written **clean-room**, from public documentation and published standards only, never from proprietary code. See [standards/clean-room.md](standards/clean-room.md).

Status: early. Nothing here is ready for production yet.

- How agents and contributors work here: [AGENTS.md](AGENTS.md)
- Standards: [standards/](standards/)
- Behaviour specs: [specs/](specs/)
