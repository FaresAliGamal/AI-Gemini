"""Kivy-based interface that mirrors the voice cloning workflow."""
from __future__ import annotations

import contextlib
import io
import shlex
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List

from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.textinput import TextInput

from .steps import TrainingConfig, VoiceCloner
from .utils import Paths


@dataclass
class ActionParameter:
    key: str
    label: str
    kind: str = "text"
    default: Any = ""
    help_text: str = ""

    def parse(self, value: Any) -> Any:
        if self.kind == "int":
            return int(value)
        if self.kind == "float":
            return float(value)
        if self.kind == "bool":
            if isinstance(value, bool):
                return value
            if value == "":
                return False
            return str(value).strip().lower() in {"1", "true", "yes", "y"}
        if self.kind == "path":
            return Path(str(value).strip())
        if self.kind == "multi-path":
            items = _split_items(value)
            return [Path(item) for item in items]
        if self.kind == "packages":
            return _split_items(value)
        if self.kind == "command":
            if isinstance(value, (list, tuple)):
                return list(value)
            return shlex.split(str(value))
        return value


@dataclass
class ActionDefinition:
    key: str
    title: str
    description: str
    parameters: List[ActionParameter]
    execute: Callable[[VoiceCloner, Dict[str, Any]], None]


def _split_items(value: Any) -> List[str]:
    if isinstance(value, str):
        cleaned = value.replace("\n", ",")
        return [item.strip() for item in cleaned.split(",") if item.strip()]
    if isinstance(value, Iterable):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


class UILogger(io.StringIO):
    """File-like object that streams writes back to the UI."""

    def __init__(self, callback: Callable[[str], None]) -> None:
        super().__init__()
        self._callback = callback

    def write(self, data: str) -> int:  # type: ignore[override]
        if data:
            self._callback(data)
        return super().write(data)


class WorkflowController:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.voice_cloner = VoiceCloner(self.base_dir)
        self._thread: threading.Thread | None = None

    def update_base_dir(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.voice_cloner = VoiceCloner(self.base_dir)

    def run_action(
        self,
        definition: ActionDefinition,
        params: Dict[str, Any],
        callback: Callable[[Dict[str, Any]], None],
    ) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("Another action is currently running.")

        def runner() -> None:
            callback({"type": "status", "key": definition.key, "status": "running"})
            logger = UILogger(lambda text: callback({"type": "log", "payload": text}))
            try:
                with contextlib.redirect_stdout(logger), contextlib.redirect_stderr(logger):
                    definition.execute(self.voice_cloner, params)
            except Exception as exc:  # noqa: BLE001
                tb = traceback.format_exc()
                logger.write(tb)
                callback(
                    {
                        "type": "status",
                        "key": definition.key,
                        "status": f"error: {exc}",
                    }
                )
            else:
                callback({"type": "status", "key": definition.key, "status": "completed"})

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()


class ActionCard(BoxLayout):
    title = StringProperty("")
    description = StringProperty("")
    status = StringProperty("Ready")
    definition = ObjectProperty()  # type: ignore[assignment]

    def open(self) -> None:
        app = App.get_running_app()
        if isinstance(app, VoiceClonerApp):
            app.open_action(self.definition)


class MenuScreen(Screen):
    pass


class ActionForm(Popup):
    def __init__(self, app: "VoiceClonerApp", definition: ActionDefinition, **kwargs: Any) -> None:
        super().__init__(title=definition.title, size_hint=(0.9, 0.9), **kwargs)
        self.app = app
        self.definition = definition
        self.inputs: Dict[str, Any] = {}
        self._build_form()

    def _build_form(self) -> None:
        from kivy.uix.label import Label
        from kivy.uix.button import Button

        layout = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(16))
        for param in self.definition.parameters:
            label = Label(text=param.label, size_hint_y=None, height=dp(24), halign="left", valign="middle")
            label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
            layout.add_widget(label)

            if param.kind == "bool":
                from kivy.uix.switch import Switch

                switch = Switch(active=bool(param.default))
                self.inputs[param.key] = switch
                layout.add_widget(switch)
            else:
                multiline = param.kind in {"multi-path", "packages", "command"}
                field = TextInput(
                    text=str(param.default),
                    multiline=multiline,
                    size_hint_y=None,
                    height=dp(120) if multiline else dp(40),
                )
                if param.kind == "path" and not param.default:
                    field.hint_text = "Enter a filesystem path"
                layout.add_widget(field)
                self.inputs[param.key] = field

            if param.help_text:
                help_label = Label(
                    text=param.help_text,
                    size_hint_y=None,
                    height=dp(40),
                    halign="left",
                    valign="top",
                    color=(0.7, 0.7, 0.7, 1),
                )
                help_label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
                layout.add_widget(help_label)

        button_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(12))
        cancel_btn = Button(text="Cancel")
        cancel_btn.bind(on_release=lambda *_: self.dismiss())
        button_row.add_widget(cancel_btn)

        run_btn = Button(text="Run", background_color=(0.2, 0.6, 0.2, 1))
        run_btn.bind(on_release=lambda *_: self._on_submit())
        button_row.add_widget(run_btn)

        layout.add_widget(button_row)
        self.content = layout

    def _on_submit(self) -> None:
        params: Dict[str, Any] = {}
        for param in self.definition.parameters:
            widget = self.inputs[param.key]
            if param.kind == "bool":
                params[param.key] = param.parse(bool(widget.active))
            else:
                value = widget.text
                params[param.key] = param.parse(value)

        self.dismiss()
        self.app.run_action(self.definition, params)


KV = """
#:import dp kivy.metrics.dp

ScreenManager:
    MenuScreen:

<MenuScreen>:
    name: "menu"
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(12)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            TextInput:
                id: base_dir_input
                text: app.base_dir
                multiline: False
            Button:
                text: "Set Base Dir"
                size_hint_x: None
                width: dp(140)
                on_release: app.change_base_dir(base_dir_input.text)
        ScrollView:
            do_scroll_x: False
            GridLayout:
                id: actions_container
                cols: 1
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
        Label:
            text: "[b]Logs[/b]"
            markup: True
            size_hint_y: None
            height: dp(24)
        ScrollView:
            do_scroll_x: False
            size_hint_y: 0.35
            Label:
                id: log_label
                text: app.log_text
                text_size: self.width, None
                size_hint_y: None
                height: self.texture_size[1]
                halign: "left"
                valign: "top"

<ActionCard>:
    orientation: "vertical"
    padding: dp(12)
    spacing: dp(6)
    size_hint_y: None
    height: self.minimum_height
    canvas.before:
        Color:
            rgba: (0.1, 0.1, 0.12, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [8]
    Label:
        text: "[b]" + root.title + "[/b]"
        markup: True
        size_hint_y: None
        height: self.texture_size[1]
    Label:
        text: root.description
        size_hint_y: None
        height: self.texture_size[1]
        text_size: self.width, None
        halign: "left"
    BoxLayout:
        size_hint_y: None
        height: dp(36)
        spacing: dp(8)
        Label:
            text: root.status
            size_hint_x: 1
            halign: "left"
            valign: "middle"
            text_size: self.size
        Button:
            text: "Configure"
            size_hint_x: None
            width: dp(120)
            on_release: root.open()
"""


class VoiceClonerApp(App):
    base_dir = StringProperty(str(Path.cwd()))
    log_text = StringProperty("")

    def __init__(self, base_dir: Path | str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if base_dir is not None:
            resolved = Path(base_dir).expanduser().resolve()
            self.base_dir = str(resolved)
        self.controller = WorkflowController(Path(self.base_dir))
        self._actions: Dict[str, ActionDefinition] = {}
        self._cards: Dict[str, ActionCard] = {}

    def build(self) -> ScreenManager:  # type: ignore[override]
        Builder.load_string(KV)
        manager = ScreenManager()
        manager.add_widget(MenuScreen())
        Clock.schedule_once(lambda *_: self.populate_actions())
        return manager

    def populate_actions(self) -> None:
        manager = self.root
        if not isinstance(manager, ScreenManager):
            return
        screen = manager.get_screen("menu")
        container = screen.ids["actions_container"]
        container.clear_widgets()
        self._actions = {definition.key: definition for definition in self._build_actions()}
        self._cards = {}

        for definition in self._actions.values():
            card = ActionCard()
            card.definition = definition
            card.title = definition.title
            card.description = definition.description
            container.add_widget(card)
            self._cards[definition.key] = card

    def _build_actions(self) -> List[ActionDefinition]:
        paths = Paths().resolve(Path(self.base_dir))

        return [
            ActionDefinition(
                key="clone",
                title="Clone Repositories",
                description="Download the official RVC WebUI and T-GO helper scripts.",
                parameters=[
                    ActionParameter(
                        key="update_existing",
                        label="Update existing repositories",
                        kind="bool",
                        default=False,
                        help_text="Enable to run 'git pull' when the target folders already exist.",
                    ),
                ],
                execute=lambda cloner, params: cloner.clone_repositories(
                    update_existing=params.get("update_existing", False)
                ),
            ),
            ActionDefinition(
                key="import_project",
                title="Import Project Folder",
                description="Copy a prepared project folder (with checkpoints and datasets) into RVC.",
                parameters=[
                    ActionParameter(
                        key="source_folder",
                        label="Source folder",
                        kind="path",
                        default=str(paths.base_dir / "drive" / "RVC_PROJECT" / "RVC"),
                        help_text="Select the directory that should be copied into the RVC workspace.",
                    )
                ],
                execute=lambda cloner, params: cloner.move_project_to_rvc(params["source_folder"]),
            ),
            ActionDefinition(
                key="install",
                title="Download Assets & Install Dependencies",
                description="Run download_files.py and pip install commands required by RVC.",
                parameters=[],
                execute=lambda cloner, params: cloner.download_and_install_dependencies(),
            ),
            ActionDefinition(
                key="split_audio",
                title="Split Audio on Silence",
                description="Automatically slice raw recordings into chunks using silence detection.",
                parameters=[
                    ActionParameter(
                        key="input_folder",
                        label="Input folder",
                        kind="path",
                        default=str(paths.raw_dataset_dir),
                    ),
                    ActionParameter(
                        key="output_folder",
                        label="Output folder",
                        kind="path",
                        default=str(paths.split_dataset_dir),
                    ),
                    ActionParameter(
                        key="min_silence_len",
                        label="Minimum silence length (ms)",
                        kind="int",
                        default=600,
                    ),
                    ActionParameter(
                        key="silence_thresh",
                        label="Silence threshold (dB)",
                        kind="int",
                        default=-38,
                    ),
                    ActionParameter(
                        key="keep_silence",
                        label="Keep silence (ms)",
                        kind="int",
                        default=300,
                    ),
                    ActionParameter(
                        key="min_chunk_length_ms",
                        label="Minimum chunk length (ms)",
                        kind="int",
                        default=2500,
                    ),
                ],
                execute=lambda cloner, params: cloner.split_audio_on_silence(**params),
            ),
            ActionDefinition(
                key="preprocess",
                title="Preprocess Audio",
                description="Convert files to mono 44.1kHz WAV format.",
                parameters=[
                    ActionParameter(
                        key="input_folder",
                        label="Input folder",
                        kind="path",
                        default=str(paths.raw_dataset_dir),
                    ),
                    ActionParameter(
                        key="output_folder",
                        label="Output folder",
                        kind="path",
                        default=str(paths.processed_dataset_dir),
                    ),
                    ActionParameter(
                        key="sample_rate",
                        label="Sample rate",
                        kind="int",
                        default=44100,
                    ),
                ],
                execute=lambda cloner, params: cloner.preprocess_audio(**params),
            ),
            ActionDefinition(
                key="set_dataset",
                title="Update Dataset Path",
                description="Register the folder that contains processed training audio.",
                parameters=[
                    ActionParameter(
                        key="dataset_path",
                        label="Dataset folder",
                        kind="path",
                        default=str(paths.processed_dataset_dir),
                    )
                ],
                execute=lambda cloner, params: cloner.update_dataset_path(params["dataset_path"]),
            ),
            ActionDefinition(
                key="train",
                title="Train Voice Model",
                description="Launch model training with configurable hyperparameters.",
                parameters=[
                    ActionParameter("model_name", "Model name", default="my_rvc_model"),
                    ActionParameter(
                        "dataset_path",
                        "Dataset folder",
                        kind="path",
                        default=str(paths.processed_dataset_dir),
                    ),
                    ActionParameter("total_epochs", "Total epochs", kind="int", default=50),
                    ActionParameter("save_every_epoch", "Save every (epochs)", kind="int", default=5),
                    ActionParameter("batch_size", "Batch size", kind="int", default=8),
                    ActionParameter("gpu", "GPU index", kind="int", default=0),
                ],
                execute=lambda cloner, params: cloner.train_model(
                    TrainingConfig(
                        model_name=params["model_name"],
                        dataset_path=params["dataset_path"],
                        total_epochs=params["total_epochs"],
                        save_every_epoch=params["save_every_epoch"],
                        batch_size=params["batch_size"],
                        gpu=params["gpu"],
                    )
                ),
            ),
            ActionDefinition(
                key="backup_weights",
                title="Backup Weights",
                description="Copy trained checkpoints to a safe directory.",
                parameters=[
                    ActionParameter(
                        key="destination",
                        label="Backup destination",
                        kind="path",
                        default=str(paths.drive_weights_dir),
                    )
                ],
                execute=lambda cloner, params: cloner.backup_weights(params["destination"]),
            ),
            ActionDefinition(
                key="launch",
                title="Launch WebUI",
                description="Start the Gradio interface for inference.",
                parameters=[
                    ActionParameter(
                        key="share",
                        label="Enable public share",
                        kind="bool",
                        default=False,
                    )
                ],
                execute=lambda cloner, params: cloner.launch_web_ui(share=params.get("share", False)),
            ),
            ActionDefinition(
                key="archive",
                title="Archive Project",
                description="Create a zip archive of the full RVC workspace.",
                parameters=[
                    ActionParameter(
                        key="archive_path",
                        label="Archive path",
                        kind="path",
                        default=str(paths.base_dir / "RVC_project_full.zip"),
                    )
                ],
                execute=lambda cloner, params: cloner.archive_project(params["archive_path"]),
            ),
            ActionDefinition(
                key="validate",
                title="Validate Environment",
                description="Check Python version, dependencies, and GPU availability.",
                parameters=[],
                execute=lambda cloner, params: cloner.validate_environment(),
            ),
            ActionDefinition(
                key="cleanup",
                title="Clean Temporary Folders",
                description="Delete unused folders to free disk space.",
                parameters=[
                    ActionParameter(
                        key="paths",
                        label="Folders (comma or newline separated)",
                        kind="multi-path",
                        default="\n".join(
                            [
                                str(paths.base_dir / "sample_data"),
                                str(paths.rvc_dir / "__pycache__"),
                                str(paths.rvc_dir / "logs" / "debug"),
                            ]
                        ),
                    )
                ],
                execute=lambda cloner, params: cloner.cleanup(params["paths"]),
            ),
            ActionDefinition(
                key="ensure_packages",
                title="Ensure Optional Packages",
                description="Install advanced dependencies often used for voice models.",
                parameters=[
                    ActionParameter(
                        key="packages",
                        label="Packages (comma separated)",
                        kind="packages",
                        default="numpy, scipy, librosa, pydub, soundfile, praat-parselmouth, faiss-cpu, numba",
                    )
                ],
                execute=lambda cloner, params: cloner.ensure_packages((pkg, None) for pkg in params["packages"]),
            ),
            ActionDefinition(
                key="verify",
                title="Verify Important Paths",
                description="Check that crucial folders exist in the workspace.",
                parameters=[
                    ActionParameter(
                        key="paths",
                        label="Paths (comma or newline separated)",
                        kind="multi-path",
                        default="\n".join(
                            [
                                str(paths.rvc_dir),
                                str(paths.rvc_dir / "dataset" / "44k"),
                                str(paths.rvc_dir / "assets" / "weights"),
                            ]
                        ),
                    )
                ],
                execute=lambda cloner, params: cloner.verify_paths(params["paths"]),
            ),
            ActionDefinition(
                key="custom",
                title="Run Custom Command",
                description="Execute a custom command inside the RVC directory.",
                parameters=[
                    ActionParameter(
                        key="command",
                        label="Command",
                        kind="command",
                        default="python train.py -m custom_model -d RVC/dataset/44k",
                    )
                ],
                execute=lambda cloner, params: cloner.run_custom_training(params["command"]),
            ),
            ActionDefinition(
                key="backup_env",
                title="Backup Environment",
                description="Copy the complete RVC workspace to a backup location.",
                parameters=[
                    ActionParameter(
                        key="destination",
                        label="Backup destination",
                        kind="path",
                        default=str(paths.project_backup_dir),
                    )
                ],
                execute=lambda cloner, params: cloner.backup_environment(params["destination"]),
            ),
        ]

    def open_action(self, definition: ActionDefinition) -> None:
        ActionForm(self, definition).open()

    def change_base_dir(self, new_base_dir: str) -> None:
        base_path = Path(new_base_dir).expanduser().resolve()
        self.base_dir = str(base_path)
        self.controller.update_base_dir(base_path)
        self.append_log(f"Base directory set to {base_path}\n")
        self.populate_actions()

    def append_log(self, message: str) -> None:
        self.log_text += message

    def run_action(self, definition: ActionDefinition, params: Dict[str, Any]) -> None:
        try:
            self.controller.run_action(definition, params, self._handle_controller_event)
        except RuntimeError as exc:
            self.append_log(f"⚠️ {exc}\n")

    def _handle_controller_event(self, event: Dict[str, Any]) -> None:
        Clock.schedule_once(lambda *_: self._apply_event(event))

    def _apply_event(self, event: Dict[str, Any]) -> None:
        if event["type"] == "log":
            self.append_log(event["payload"])
            return

        if event["type"] == "status":
            key = event["key"]
            status = event["status"]
            card = self._cards.get(key)
            if card:
                card.status = status.capitalize()
            self.append_log(f"[{key}] {status}\n")


def launch_app(base_dir: Path | str | None = None) -> None:
    VoiceClonerApp(base_dir=base_dir).run()

