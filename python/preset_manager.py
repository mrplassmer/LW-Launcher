import json
from pathlib import Path
from datetime import datetime

class PresetManager:
    """Stores addon presets in a JSON file beside the launcher."""

    def __init__(self, file_path=None):
        self.file_path = Path(
            file_path if file_path is not None
            else Path(__file__).with_name("presets.json")
        )

    def load_presets(self):
        if not self.file_path.exists():
            return []

        try:
            data = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as error:
            raise ValueError(f"Could not read presets file: {error}") from error

        if not isinstance(data, dict) or not isinstance(data.get("presets"), list):
            raise ValueError("presets.json has an invalid structure.")

        presets = []
        for item in data["presets"]:
            if not isinstance(item, dict):
                continue

            name = item.get("name")
            addons = item.get("addons")

            if not isinstance(name, str) or not name.strip():
                continue
            if not isinstance(addons, dict):
                continue

            presets.append({
                "name": name,
                "addons": {
                    str(addon_name): bool(enabled)
                    for addon_name, enabled in addons.items()
                },
                "created_at": item.get("created_at", ""),
                "updated_at": item.get("updated_at", "")
            })

        return presets

    def _write_presets(self, presets):
        self.file_path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "version": 1,
            "presets": presets
        }

        temp_path = self.file_path.with_name(self.file_path.name + ".tmp")

        try:
            temp_path.write_text(
                json.dumps(data, indent=4, ensure_ascii=False) + "\n",
                encoding="utf-8"
            )
            temp_path.replace(self.file_path)
        except OSError:
            if temp_path.exists():
                temp_path.unlink()
            raise

    def next_preset_name(self):
        existing_names = {
            preset["name"].casefold()
            for preset in self.load_presets()
        }

        number = 1
        while f"preset {number}".casefold() in existing_names:
            number += 1

        return f"Preset {number}"

    @staticmethod
    def _normalize_addon_states(addon_states):
        if not isinstance(addon_states, dict) or not addon_states:
            raise ValueError("There are no addons to save in this preset.")

        return {
            str(addon_name): bool(enabled)
            for addon_name, enabled in addon_states.items()
        }

    @staticmethod
    def _validate_name(name):
        name = str(name).strip()
        if not name:
            raise ValueError("Preset name cannot be empty.")
        if len(name) > 64:
            raise ValueError("Preset name cannot be longer than 64 characters.")
        return name

    def create_preset(self, name, addon_states):
        name = self._validate_name(name)
        normalized_states = self._normalize_addon_states(addon_states)
        presets = self.load_presets()

        if any(preset["name"].casefold() == name.casefold() for preset in presets):
            raise ValueError("A preset with this name already exists.")

        created = datetime.now().isoformat(timespec="seconds")
        preset = {
            "name": name,
            "addons": normalized_states,
            "created_at": created,
            "updated_at": ""
        }

        presets.append(preset)
        self._write_presets(presets)
        return preset

    def update_preset(self, old_name, new_name, addon_states):
        """Rename a preset and replace its addon configuration."""
        old_name = str(old_name).strip()
        new_name = self._validate_name(new_name)
        normalized_states = self._normalize_addon_states(addon_states)
        presets = self.load_presets()

        target_index = next(
            (
                index for index, preset in enumerate(presets)
                if preset["name"].casefold() == old_name.casefold()
            ),
            None
        )

        if target_index is None:
            raise ValueError(f'Preset "{old_name}" no longer exists.')

        for index, preset in enumerate(presets):
            if index != target_index and preset["name"].casefold() == new_name.casefold():
                raise ValueError("A preset with this name already exists.")

        updated = dict(presets[target_index])
        updated["name"] = new_name
        updated["addons"] = normalized_states
        updated["updated_at"] = datetime.now().isoformat(timespec="seconds")
        presets[target_index] = updated

        self._write_presets(presets)
        return updated

    def delete_preset(self, name):
        presets = self.load_presets()
        updated = [
            preset for preset in presets
            if preset["name"].casefold() != str(name).casefold()
        ]

        if len(updated) == len(presets):
            return False

        self._write_presets(updated)
        return True
