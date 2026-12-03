import re

from pathlib import Path

ENTRY_PATTERN = re.compile(
    r'^(?P<indent>[ \t]*)'
    r'"(?P<name>(?:\\.|[^"\\])*)"'
    r'[ \t]+'
    r'"(?P<value>(?:\\.|[^"\\])*)"'
    r'(?P<ending>[ \t]*(?://.*)?(?:\r?\n)?)$',
    re.MULTILINE
)

CLOSING_BRACE_PATTERN = re.compile(
    r'^[ \t]*\}[ \t]*(?://.*)?(?:\r?\n)?$',
    re.MULTILINE
)

class AddonManager:
    def __init__(self, addons_dir, addonlist_path):
        self.addons_dir = Path(addons_dir)
        self.addonlist_path = Path(addonlist_path)

    @staticmethod
    def decode_name(name):
        return name.replace(r'\"', '"').replace(r'\\', '\\')

    @staticmethod
    def encode_name(name):
        return name.replace('\\', '\\\\').replace('"', r'\"')

    def scan_addons(self):
        if not self.addons_dir.is_dir():
            return []

        return sorted(
            (
                file.name
                for file in self.addons_dir.iterdir()
                if file.is_file() and file.suffix.lower() == ".vpk"
            ),
            key=str.lower
        )

    def read_addonlist(self):
        if not self.addonlist_path.is_file():
            raise FileNotFoundError(
                f"Addon list not found:\n{self.addonlist_path}"
            )

        content = self.addonlist_path.read_text(encoding="utf-8-sig")

        states = {}

        for match in ENTRY_PATTERN.finditer(content):
            name = self.decode_name(match.group("name"))
            value = match.group("value")

            if value in ("0", "1"):
                states[name] = value == "1"

        return states

    def get_addons(self):
        states = self.read_addonlist()
        addons = self.scan_addons()

        return [
            {
                "name": name,
                "enabled": states.get(name, False)
            }
            for name in addons
        ]

    def save_states(self, new_states):
        if not self.addonlist_path.is_file():
            raise FileNotFoundError(
                f"Addon list not found:\n{self.addonlist_path}"
            )

        content = self.addonlist_path.read_text(encoding="utf-8-sig")

        existing_names = set()

        def replace_entry(match):
            name = self.decode_name(match.group("name"))
            existing_names.add(name)

            if name not in new_states:
                return match.group(0)

            value = "1" if new_states[name] else "0"

            return (
                f'{match.group("indent")}'
                f'"{match.group("name")}"'
                f'\t\t"{value}"'
                f'{match.group("ending")}'
            )

        updated_content = ENTRY_PATTERN.sub(
            replace_entry,
            content
        )

        missing_names = [
            name
            for name in self.scan_addons()
            if name not in existing_names
        ]

        if missing_names:
            closing_braces = list(
                CLOSING_BRACE_PATTERN.finditer(updated_content)
            )

            if not closing_braces:
                raise ValueError(
                    "Could not find the closing brace in addonlist.txt"
                )

            closing_brace = closing_braces[-1]

            newline = "\r\n" if "\r\n" in updated_content else "\n"

            new_entries = ""

            for name in missing_names:
                value = "1" if new_states.get(name, False) else "0"

                new_entries += (
                    f'\t"{self.encode_name(name)}"\t\t"{value}"'
                    f'{newline}'
                )

            updated_content = (
                updated_content[:closing_brace.start()]
                + new_entries
                + updated_content[closing_brace.start():]
            )

        temp_path = self.addonlist_path.with_name(
            self.addonlist_path.name + ".tmp"
        )

        try:
            temp_path.write_text(updated_content.lstrip("\ufeff"), encoding="utf-8")

            temp_path.replace(self.addonlist_path)

        except Exception:
            if temp_path.exists():
                temp_path.unlink()

            raise

        return True
