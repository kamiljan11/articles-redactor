"""Runs the README's install and first-run commands on a copy of the repo, so the README cannot rot."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")
# editorial_check.py exits 1 when it only has remarks, which the sample article does on purpose.
ALLOWED_EXIT = {"tools/editorial_check.py": {0, 1}}


def first_run_commands():
    block = re.search(r"<!-- test:first-run -->\n```bash\n(.*?)```", README, re.S)
    return block.group(1).strip().splitlines() if block else []


@unittest.skipIf(os.name == "nt", "setup.sh needs bash on Linux or macOS")
class Readme(unittest.TestCase):
    def test_install_and_first_run_work_on_a_clean_copy(self):
        commands = first_run_commands()
        self.assertTrue(commands, "README lost its first-run block")
        self.assertIn("./setup.sh", README)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "articles-redactor"
            shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "config.json", "vendor"))
            env = {**os.environ, "HOME": tmp}
            env.pop("CLAUDE_SKILLS_DIR", None)
            for command in ["./setup.sh", *commands]:
                done = subprocess.run(["bash", "-c", command], cwd=repo, env=env, capture_output=True, text=True,
                                      check=False, timeout=120)
                allowed = next((codes for tool, codes in ALLOWED_EXIT.items() if tool in command), {0})
                self.assertIn(done.returncode, allowed, f"{command}\n{done.stdout}\n{done.stderr}")
            self.assertTrue((Path(tmp) / ".claude" / "skills" / "articles-redactor" / "SKILL.md").is_file())
            for name in ("fakty.html", "makieta.html"):
                self.assertTrue((repo / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
