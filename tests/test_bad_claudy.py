#!/usr/bin/env python3
"""Unit tests for bad-claudy (stdlib unittest only)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import shutil
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "bin" / "bad-claudy"
TEMPLATE_PATH = REPO_ROOT / "templates" / "default-config.jsonc"


def load_module():
    loader = importlib.machinery.SourceFileLoader("bad_claudy_mod", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader("bad_claudy_mod", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


cs = load_module()


class TestJsonc(unittest.TestCase):
    def test_strip_comments_preserves_urls_and_trailing_commas(self):
        raw = """
        // header comment
        {
          "url": "https://example.com/a//b", /* inline block */
          "arr": [
            "one", // trailing comment
            "two",
          ],
        }
        """
        parsed = cs.parse_jsonc(raw)
        self.assertEqual(parsed["url"], "https://example.com/a//b")
        self.assertEqual(parsed["arr"], ["one", "two"])

    def test_default_template_parses_cleanly(self):
        raw = TEMPLATE_PATH.read_text(encoding="utf-8")
        cfg = cs.parse_jsonc(raw)
        self.assertIn("targets", cfg)
        self.assertIn("cli", cfg["targets"])
        self.assertIn("desktop", cfg["targets"])
        self.assertEqual(cfg["allowPaths"], [])
        self.assertEqual(cfg["devToolCaches"], [])
        self.assertEqual(cfg["extraDenyPaths"], [])
        self.assertIn("denyGroups", cfg)
        for gname, gcfg in cfg["denyGroups"].items():
            self.assertFalse(gcfg["enabled"], f"{gname} should default to disabled")

    def test_insert_array_item_preserves_comments(self):
        raw = TEMPLATE_PATH.read_text(encoding="utf-8")
        updated = cs.insert_jsonc_array_item(raw, "allowPaths", "~/Downloads/**")
        self.assertIn("// Home directory policy:", updated)
        self.assertIn("// Preset audit-deny groups", updated)
        cfg = cs.parse_jsonc(updated)
        self.assertIn("~/Downloads/**", cfg["allowPaths"])

    def test_insert_into_empty_array(self):
        raw = TEMPLATE_PATH.read_text(encoding="utf-8")
        updated = cs.insert_jsonc_array_item(raw, "extraDenyPaths", "~/secret/**")
        cfg = cs.parse_jsonc(updated)
        self.assertEqual(cfg["extraDenyPaths"], ["~/secret/**"])

    def test_update_target_mode_preserves_comments(self):
        raw = TEMPLATE_PATH.read_text(encoding="utf-8")
        updated = cs.update_target_mode_in_jsonc(raw, "cli", "enforce")
        self.assertIn("// Targets:", updated)
        cfg = cs.parse_jsonc(updated)
        self.assertEqual(cfg["targets"]["cli"]["mode"], "enforce")
        self.assertEqual(cfg["targets"]["desktop"]["mode"], "complain")


class TestValidationAndProfiles(unittest.TestCase):
    def test_validate_path_rejects_injection(self):
        for bad in [
            "relative/path",
            "/tmp/a\n/etc/shadow r,",
            '/tmp/a" r,',
            "/tmp/a; r,",
            "/tmp/{a,b}",
            "/tmp/a # comment",
            "",
        ]:
            with self.assertRaises(ValueError, msg=f"Should reject {bad!r}"):
                cs.validate_path(bad)

    def test_generate_cli_profile_complain_and_enforce(self):
        cfg = cs.parse_jsonc(TEMPLATE_PATH.read_text(encoding="utf-8"))
        home = Path("/home/testuser")

        prof_default = cs.generate_profile(cfg, "cli", home)
        self.assertIn("flags=(attach_disconnected,complain)", prof_default)
        self.assertIn("/home/testuser/.local/share/claude/versions/*", prof_default)
        self.assertIn("owner /home/testuser/** mrwk,", prof_default)
        self.assertNotIn("audit deny ", prof_default)
        self.assertIn("/proc/[0-9]*/cmdline r,", prof_default)

        cfg["denyGroups"]["ssh"]["enabled"] = True
        cfg["denyGroups"]["hardwareFingerprinting"]["enabled"] = True
        cfg["denyGroups"]["processSnooping"]["enabled"] = True
        prof_enabled = cs.generate_profile(cfg, "cli", home)
        self.assertIn("audit deny /home/testuser/.ssh/** rwlkmx,", prof_enabled)
        self.assertIn("audit deny /etc/machine-id rwlkmx,", prof_enabled)
        self.assertIn("/usr/bin/** ix,", prof_enabled)
        self.assertNotIn("/proc/[0-9]*/cmdline r,", prof_enabled)

        cfg_strict = cs.parse_jsonc(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cfg_strict["homePolicy"] = "allowlist"
        cfg_strict["allowPaths"] = ["~/Projects/**"]
        prof_strict = cs.generate_profile(cfg_strict, "cli", home)
        self.assertNotIn("owner /home/testuser/** mrwk,", prof_strict)
        self.assertIn("owner /home/testuser/Projects/** mrwk,", prof_strict)

        prof_enforce = cs.generate_profile(cfg, "cli", home, mode_override="enforce")
        self.assertIn("flags=(attach_disconnected)", prof_enforce)
        self.assertNotIn("complain)", prof_enforce)

    def test_muted_notification_paths(self):
        home = Path("/home/testuser")
        self.assertTrue(cs._is_muted_path("/etc/machine-id", ["/etc/machine-id"], home))
        self.assertTrue(cs._is_muted_path("/home/testuser/.git/HEAD", ["~/.git/*"], home))
        self.assertFalse(cs._is_muted_path("/home/testuser/.ssh/id_ed25519", ["/etc/machine-id"], home))

    def test_preview_terminal_highlighting(self):
        cfg = cs.parse_jsonc(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cfg["denyGroups"]["ssh"]["enabled"] = True
        prof = cs.generate_profile(cfg, "cli", Path("/home/testuser"))
        self.assertEqual(cs.format_profile_for_terminal(prof, color=False), prof)
        colored = cs.format_profile_for_terminal(prof, color=True)
        self.assertIn("\033[1;31maudit deny\033[0m", colored)
        self.assertIn("\033[1;36mabi <abi/4.0>,\033[0m", colored)

    def test_generate_desktop_profile_and_unconfined_children(self):
        cfg = cs.parse_jsonc(TEMPLATE_PATH.read_text(encoding="utf-8"))
        cfg["targets"]["desktop"]["enabled"] = True
        cfg["targets"]["desktop"]["childPolicy"] = "unconfined"
        cfg["denyGroups"]["processSnooping"]["enabled"] = False
        home = Path("/home/testuser")

        prof = cs.generate_profile(cfg, "desktop", home)
        self.assertIn("include <abstractions/wayland>", prof)
        self.assertIn("userns,", prof)
        self.assertIn("/usr/bin/** PUx,", prof)
        self.assertIn("/proc/[0-9]*/cmdline r,", prof)

    @unittest.skipUnless(
        shutil.which("apparmor_parser") or Path("/usr/sbin/apparmor_parser").exists(),
        "apparmor_parser not installed",
    )
    def test_real_apparmor_parser_accepts_generated_profiles(self):
        cfg = cs.parse_jsonc(TEMPLATE_PATH.read_text(encoding="utf-8"))
        home = Path("/home/testuser")
        for target in ("cli", "desktop"):
            for mode in ("complain", "enforce"):
                prof = cs.generate_profile(cfg, target, home, mode_override=mode)
                ok, msg = cs.validate_profile_syntax(prof)
                self.assertTrue(ok, f"apparmor_parser rejected {target}/{mode}: {msg}")


class TestLogParsing(unittest.TestCase):
    def test_parse_aa_log_line(self):
        sample = (
            '2026-12-30T20:00:00+0200 host kernel: audit: type=1400 audit(1798653600.123:45): '
            'apparmor="DENIED" operation="open" class="file" profile="bad-claudy-cli" '
            'name="/home/testuser/.ssh/id_ed25519" pid=1234 comm="claude" requested_mask="r" denied_mask="r"'
        )
        ev = cs.parse_aa_log_line(sample)
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev["status"], "DENIED")
        self.assertEqual(ev["operation"], "open")
        self.assertEqual(ev["profile"], "bad-claudy-cli")
        self.assertEqual(ev["name"], "/home/testuser/.ssh/id_ed25519")
        self.assertEqual(ev["mask"], "r")
        self.assertEqual(ev["comm"], "claude")

    def test_parse_aa_log_line_hex_comm(self):
        sample = (
            '2026-12-30T21:34:24+02:00 host kernel: audit: type=1400: '
            'apparmor="ALLOWED" operation="mkdir" class="file" profile="bad-claudy-cli" '
            'name="/home/testuser/.claude.json.lock/" pid=99 comm=42756E20506F6F6C2032 requested_mask="c"'
        )
        ev = cs.parse_aa_log_line(sample)
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev["comm"], "Bun Pool 2")
        self.assertEqual(ev["name"], "/home/testuser/.claude.json.lock/")

    def test_ignore_unrelated_profile(self):
        sample = 'apparmor="DENIED" operation="open" profile="firefox" name="/etc/machine-id"'
        self.assertIsNone(cs.parse_aa_log_line(sample))


if __name__ == "__main__":
    unittest.main()
