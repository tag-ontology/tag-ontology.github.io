from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from build_docs import localized_doc_path, render_doc_page, render_markdown, rewrite_url
from collect import build_site, combine_counters, counter_changes, group_weeks, npm_days, openvsx_cumulative


class MetricsTest(unittest.TestCase):
    def test_counter_gap_is_missing_and_reset_is_preserved(self):
        self.assertEqual(
            counter_changes({"2026-12-18": 40, "2026-12-19": 43, "2026-12-21": 51, "2026-12-22": 48}),
            {"2026-12-19": 3, "2026-12-22": -3},
        )

    def test_npm_skips_package_days_with_missing_registry_totals(self):
        self.assertEqual(
            npm_days(
                {"downloads": [{"day": "2026-12-18", "downloads": 0}, {"day": "2026-12-19", "downloads": 20}]},
                {"2026-12-18": 100, "2026-12-19": 0},
            ),
            {"2026-12-18": 0},
        )

    def test_week_comparison_requires_seven_days_in_each_window(self):
        daily = {f"2026-12-{day:02d}": day for day in range(7, 21)}
        del daily["2026-12-12"]
        self.assertEqual(group_weeks(daily, date(2026, 12, 21)), [119, None])


    def test_openvsx_cumulative_sums_complete_days_and_skips_partial_today(self):
        payload = {
            "points": [
                {"t": "2026-12-08", "count": 0},
                {"t": "2026-12-09", "count": 108},
                {"t": "2026-12-10", "count": 41},
                {"t": "2026-12-11", "count": 5},
            ]
        }
        self.assertEqual(
            openvsx_cumulative(payload, date(2026, 12, 11)),
            {"2026-12-08": 0, "2026-12-09": 108, "2026-12-10": 149},
        )

    def test_combine_counters_requires_both_sources_per_day(self):
        self.assertEqual(
            combine_counters({"2026-12-20": 1, "2026-12-21": 1}, {"2026-12-21": 662, "2026-12-22": 670}),
            {"2026-12-21": 663},
        )

    def test_markdown_renderer_rewrites_internal_and_external_links(self):
        routes = {
            ("obsidian-tag-ontology", "docs/installation.md"): "obsidian/installation",
            ("tag-ontology", "docs/cli.md"): "core/cli",
        }
        resolver = lambda u, is_image=False: rewrite_url(
            u,
            owner="tag-ontology",
            repo="obsidian-tag-ontology",
            branch="main",
            source_path="docs/usage.md",
            current_slug="obsidian/usage",
            doc_routes=routes,
            is_image=is_image,
        )
        title, html, toc = render_markdown(
            "# Guide\n\n## Setup & Usage\n\nSee [install](installation.md), [CLI](https://github.com/tag-ontology/tag-ontology/blob/main/docs/cli.md), and [README](../README.md).\n",
            resolver,
        )
        self.assertEqual(title, "Guide")
        self.assertEqual(toc, [(2, "setup-usage", "Setup & Usage")])
        self.assertIn('href="../../obsidian/installation/" data-local-link', html)
        self.assertIn('href="../../core/cli/" data-local-link', html)
        self.assertIn('href="https://github.com/tag-ontology/obsidian-tag-ontology/blob/main/README.md"', html)

    def test_doc_page_renders_optional_korean_translation_and_rewrites_ko_links(self):
        self.assertEqual(localized_doc_path("docs/usage.md", "ko"), "docs/ko/usage.md")
        self.assertIsNone(localized_doc_path("packages/ui/README.md", "ko"))

        manifest = {
            "owner": "tag-ontology",
            "groups": [
                {
                    "id": "vscode",
                    "titleKey": "docsGroupVscode",
                    "repo": "vscode-tag-ontology",
                    "branch": "main",
                    "pages": [
                        {"slug": "vscode/installation", "path": "docs/installation.md", "title": "Installation", "titleKey": "docsPageVscodeInstall"},
                        {"slug": "vscode/usage", "path": "docs/usage.md", "title": "Usage", "titleKey": "docsPageVscodeUsage"},
                    ],
                }
            ],
        }
        routes = {
            ("vscode-tag-ontology", "docs/installation.md"): "vscode/installation",
            ("vscode-tag-ontology", "docs/usage.md"): "vscode/usage",
        }
        html = render_doc_page(
            manifest=manifest,
            group=manifest["groups"][0],
            page=manifest["groups"][0]["pages"][1],
            prev_page=manifest["groups"][0]["pages"][0],
            next_page=None,
            markdown="# Usage\n\n## Setup\n\nSee [Install](installation.md).\n",
            doc_routes=routes,
            ko_markdown="# 사용법\n\n## 초기 설정\n\n[설치](installation.md)를 참고하세요.\n",
            ko_source_path="docs/ko/usage.md",
        )
        self.assertIn('<body class="docs-page has-ko">', html)
        self.assertIn('<h1 class="docs-lang-en">Usage</h1>', html)
        self.assertIn('<h1 class="docs-lang-ko">사용법</h1>', html)
        self.assertIn('href="#ko-초기-설정"', html)
        self.assertIn("docs/ko/usage.md", html)
        self.assertIn('href="../../vscode/installation/" data-local-link>설치</a>', html)

    def test_build_separates_landing_from_stats_data(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            build_site(output, {"metrics": {}})
            landing = (output / "index.html").read_text()
            docs = (output / "docs/index.html").read_text()
            philosophy = (output / "docs/philosophy/index.html").read_text()
            stats = (output / "stats/index.html").read_text()
            self.assertIn('href="./docs/"', landing)
            self.assertIn('href="./docs/philosophy/"', landing)
            self.assertIn('href="./stats/"', landing)
            self.assertNotIn("metrics.js", landing)
            self.assertIn('href="./philosophy/"', docs)
            self.assertNotIn('../stats/" data-local-link data-text="docsNavStats"', docs)
            self.assertIn('href="../../stats/"', philosophy)
            self.assertNotIn('href="../../#philosophy"', philosophy)
            self.assertNotIn('href="../#philosophy"', stats)
            self.assertIn('href="../docs/"', stats)
            self.assertIn('src="metrics.js"', stats)
            self.assertTrue((output / "stats/metrics.js").is_file())
            self.assertTrue((output / "assets/icon.png").is_file())
            self.assertTrue((output / "assets/banner.png").is_file())
            self.assertTrue((output / "assets/obsidian-graph.png").is_file())
            self.assertTrue((output / "assets/vscode-graph.png").is_file())
            self.assertTrue((output / "docs/obsidian/usage/index.html").is_file())
            self.assertRegex(landing, r'src="locales\.js\?v=[0-9a-f]{8}"')
            self.assertRegex(docs, r'href="\.\./docs\.css\?v=[0-9a-f]{8}"')
            self.assertTrue((output / "docs/vscode/reference/index.html").is_file())
            self.assertTrue((output / "docs/core/cli/index.html").is_file())
            self.assertTrue((output / "docs/tow/methodology/index.html").is_file())


if __name__ == "__main__":
    unittest.main()
