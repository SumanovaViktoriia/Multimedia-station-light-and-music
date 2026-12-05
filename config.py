"""Чтение settings.toml."""

from __future__ import annotations

import platform
from dataclasses import dataclass
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10 и старше
    import tomli as tomllib

from music_led import EFFECTS, IDLE_MODES

BASE = Path(__file__).resolve().parent
SETTINGS_FILE = BASE / "settings.toml"

MODES = tuple(EFFECTS)

# Значения, если в файле чего-то нет
DEFAULTS = {
    "system": {"os": "auto", "port_linux": "/dev/ttyACM0", "port_windows": "COM5"},
    "strip": {"num_leds": 30, "max_bright": 100},
    "music": {
        "folder": "music",
        "track": "",
        "mode": "rainbow",
        "sensitivity": 10.0,
        "brightness": 1.0,   # яркость ленты во время песни, 0..1 (от max_bright)
        "autoplay": True,
        "shuffle": False,
        "next_delay": 5.0,
    },
    "led": {"enabled": True},
    # mode: off | low | normal | high
    # mult/cooldown/duration — запасной custom; для пресетов не нужны
    "fog": {
        "mode": "normal",
        "enabled": True,
        "mult": 2.8,
        "cooldown": 8.0,
        "duration": 4.0,
    },
    "idle": {"mode": "flow", "brightness": 0.15, "speed": 1.0},
}

# Пресеты пара: реже/короче ↔ чаще/дольше
FOG_MODES = ("off", "low", "normal", "high")
FOG_PRESETS = {
    "off": {"enabled": False, "mult": 2.8, "cooldown": 8.0, "duration": 4.0},
    "low": {"enabled": True, "mult": 3.2, "cooldown": 10.0, "duration": 3.0},
    "normal": {"enabled": True, "mult": 2.8, "cooldown": 8.0, "duration": 4.0},
    "high": {"enabled": True, "mult": 2.3, "cooldown": 5.5, "duration": 5.0},
}
FOG_MODE_NAMES = {
    "off": "выкл",
    "low": "мало",
    "normal": "обычно",
    "high": "много",
}


class SettingsError(Exception):
    pass


@dataclass
class Settings:
    port: str
    num_leds: int
    max_bright: int
    folder: Path
    track: str
    mode: str
    sensitivity: float
    brightness: float
    autoplay: bool
    shuffle: bool
    next_delay: float
    led_enabled: bool
    fog_mode: str
    fog_enabled: bool
    fog_mult: float
    fog_cooldown: float
    fog_duration: float
    idle_mode: str
    idle_brightness: float
    idle_speed: float


def _check(ok: bool, text: str) -> None:
    if not ok:
        raise SettingsError(f"settings.toml: {text}")


def _number(value, name: str, lo: float, hi: float) -> float:
    is_num = isinstance(value, (int, float)) and not isinstance(value, bool)
    _check(is_num and lo <= value <= hi, f"{name} должно быть числом от {lo:g} до {hi:g}")
    return float(value)


def _whole(value, name: str, lo: int, hi: int) -> int:
    is_int = isinstance(value, int) and not isinstance(value, bool)
    _check(is_int and lo <= value <= hi, f"{name} должно быть целым от {lo} до {hi}")
    return value


def _choice(value, name: str, options) -> str:
    _check(value in options, f"{name} = {value!r}, а можно: {', '.join(options)}")
    return value


def load(path: Path = SETTINGS_FILE) -> Settings:
    raw: dict = {}
    if path.is_file():
        try:
            # utf-8-sig: Блокнот на Windows может дописать BOM в начало файла
            raw = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            hint = ""
            if "\\" in str(e):
                hint = "\nПути Windows с \\ пиши в одинарных кавычках: folder = 'C:\\Музыка'"
            raise SettingsError(f"settings.toml не читается: {e}{hint}") from None
    else:
        print(f"Нет файла {path.name}, беру настройки по умолчанию.")

    cfg = {}
    for section, defaults in DEFAULTS.items():
        user = raw.get(section, {})
        _check(isinstance(user, dict), f"[{section}] должен быть разделом")
        for key in user:
            _check(key in defaults, f"неизвестная настройка {key} в [{section}]")
        cfg[section] = {**defaults, **user}
    for section in raw:
        _check(section in DEFAULTS, f"неизвестный раздел [{section}]")

    system = _choice(cfg["system"]["os"], "os", ("auto", "linux", "windows"))
    if system == "auto":
        system = "windows" if platform.system() == "Windows" else "linux"
    port = cfg["system"][f"port_{system}"]
    _check(isinstance(port, str) and port != "", f"port_{system} должен быть строкой")

    for name in ("folder", "track"):
        _check(isinstance(cfg["music"][name], str), f"{name} должно быть строкой в кавычках")
    for name in ("autoplay", "shuffle"):
        _check(isinstance(cfg["music"][name], bool), f"{name} должно быть true или false")

    folder_raw = cfg["music"]["folder"].strip()
    _check(folder_raw != "", "folder не должен быть пустым")
    folder_path = Path(folder_raw).expanduser()
    if not folder_path.is_absolute():
        folder_path = BASE / folder_path
    _check(
        isinstance(cfg["led"]["enabled"], bool),
        "enabled в [led] должно быть true или false",
    )
    _check(
        isinstance(cfg["fog"]["enabled"], bool),
        "enabled в [fog] должно быть true или false",
    )

    fog_mode = _choice(cfg["fog"]["mode"], "mode в [fog]", FOG_MODES)
    fog = dict(FOG_PRESETS[fog_mode])
    # mode=normal + свои числа в файле — тонкая подстройка «обычно»
    if fog_mode == "normal" and (
        cfg["fog"]["enabled"] != DEFAULTS["fog"]["enabled"]
        or cfg["fog"]["mult"] != DEFAULTS["fog"]["mult"]
        or cfg["fog"]["cooldown"] != DEFAULTS["fog"]["cooldown"]
        or cfg["fog"]["duration"] != DEFAULTS["fog"]["duration"]
    ):
        fog = {
            "enabled": cfg["fog"]["enabled"],
            "mult": _number(cfg["fog"]["mult"], "mult в [fog]", 1, 100),
            "cooldown": _number(cfg["fog"]["cooldown"], "cooldown в [fog]", 0, 3600),
            "duration": _number(cfg["fog"]["duration"], "duration в [fog]", 0.1, 20),
        }

    return Settings(
        port=port,
        num_leds=_whole(cfg["strip"]["num_leds"], "num_leds", 1, 250),
        max_bright=_whole(cfg["strip"]["max_bright"], "max_bright", 1, 255),
        folder=folder_path,
        track=cfg["music"]["track"].strip(),
        mode=_choice(cfg["music"]["mode"], "mode в [music]", MODES),
        sensitivity=_number(cfg["music"]["sensitivity"], "sensitivity", 0.1, 100),
        brightness=_number(cfg["music"]["brightness"], "brightness в [music]", 0, 1),
        autoplay=cfg["music"]["autoplay"],
        shuffle=cfg["music"]["shuffle"],
        next_delay=_number(cfg["music"]["next_delay"], "next_delay", 0, 60),
        led_enabled=cfg["led"]["enabled"],
        fog_mode=fog_mode,
        fog_enabled=bool(fog["enabled"]),
        fog_mult=float(fog["mult"]),
        fog_cooldown=float(fog["cooldown"]),
        fog_duration=float(fog["duration"]),
        idle_mode=_choice(cfg["idle"]["mode"], "mode в [idle]", IDLE_MODES),
        idle_brightness=_number(cfg["idle"]["brightness"], "brightness в [idle]", 0, 1),
        idle_speed=_number(cfg["idle"]["speed"], "speed в [idle]", 0.1, 10),
    )
