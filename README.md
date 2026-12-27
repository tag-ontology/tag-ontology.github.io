# tag-ontology.github.io

Official website, unified documentation hub, and distribution stats dashboard for the **Tag Ontology** ecosystem.

- **Site:** https://tag-ontology.github.io/
- **Docs:** https://tag-ontology.github.io/docs/
- **Stats:** https://tag-ontology.github.io/stats/

## Ecosystem Repositories

| Repository | Role |
| --- | --- |
| [`tag-ontology`](https://github.com/tag-ontology/tag-ontology) | Shared core library, CLI, and `@tag-ontology/ui` graph views |
| [`obsidian-tag-ontology`](https://github.com/tag-ontology/obsidian-tag-ontology) | Obsidian plugin (desktop & mobile) |
| [`vscode-tag-ontology`](https://github.com/tag-ontology/vscode-tag-ontology) | VS Code / Open VSX extension |
| [`tag-ontology-wiki`](https://github.com/tag-ontology/tag-ontology-wiki) | TOW agent skills for Claude Code, Codex, and Antigravity |

## Local Preview & Tests

```sh
node --test site/test_dashboard.cjs
python3 -m unittest discover -s site
python3 site/collect.py
python3 -m http.server 8764 --bind 127.0.0.1 -d site/dist
```

See [site/README.md](site/README.md) for the landing and stats pages and deployment, and [docs-site/README.md](docs-site/README.md) for the documentation.

## License

[Apache-2.0](LICENSE)
