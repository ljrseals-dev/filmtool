"""Structured screenplay, story development, storyboard and shot-list tools."""
from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from .project import Project


SCENE_HEADING = re.compile(r"^(INT\.|EXT\.|INT\s*/\s*EXT\.|INT\./EXT\.|I/E\.)", re.IGNORECASE)
CHARACTER_CUE = re.compile(r"^[A-Z][A-Z0-9 .()'\-]{1,40}$")


@dataclass
class Dialogue:
    character: str
    text: str


@dataclass
class Scene:
    id: str
    scene_number: int
    heading: str
    action: str = ""
    dialogue: list[Dialogue] = field(default_factory=list)
    continuity_notes: str = ""


@dataclass
class Character:
    id: str
    name: str
    description: str = ""
    continuity_notes: str = ""


@dataclass
class Shot:
    id: str
    scene_id: str
    shot_number: int
    description: str
    camera_movement: str = ""
    lens: str = ""
    framing: str = ""
    lighting: str = ""
    image_reference: str | None = None
    notes: str = ""


@dataclass
class StoryProject:
    title: str = ""
    author: str = ""
    logline: str = ""
    synopsis: str = ""
    treatment: str = ""
    characters: list[Character] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)
    revision: int = 1


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    except Exception:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def validate_story(story: StoryProject) -> list[str]:
    errors: list[str] = []
    scene_ids = [scene.id for scene in story.scenes]
    if len(scene_ids) != len(set(scene_ids)):
        errors.append("scene IDs must be unique")
    scene_numbers = [scene.scene_number for scene in story.scenes]
    if any(type(number) is not int or number < 1 for number in scene_numbers):
        errors.append("scene numbers must be positive integers")
    if len(scene_numbers) != len(set(scene_numbers)):
        errors.append("scene numbers must be unique")
    character_names = [character.name.casefold() for character in story.characters]
    if len(character_names) != len(set(character_names)):
        errors.append("character names must be unique")
    shot_ids = [shot.id for shot in story.shots]
    if len(shot_ids) != len(set(shot_ids)):
        errors.append("shot IDs must be unique")
    valid_scene_ids = set(scene_ids)
    for shot in story.shots:
        if shot.scene_id not in valid_scene_ids:
            errors.append(f"shot {shot.id} references unknown scene {shot.scene_id}")
        if type(shot.shot_number) is not int or shot.shot_number < 1:
            errors.append(f"shot {shot.id} has an invalid shot number")
    return errors


def add_scene(story: StoryProject, heading: str, action: str = "") -> Scene:
    if not isinstance(heading, str) or not heading.strip():
        raise ValueError("scene heading must be non-empty")
    scene = Scene(
        id=str(uuid.uuid4()),
        scene_number=max((item.scene_number for item in story.scenes), default=0) + 1,
        heading=heading.strip(),
        action=action,
    )
    story.scenes.append(scene)
    return scene


def add_character(story: StoryProject, name: str, description: str = "") -> Character:
    normalized = " ".join(name.split()).upper()
    if not normalized:
        raise ValueError("character name must be non-empty")
    if any(item.name.casefold() == normalized.casefold() for item in story.characters):
        raise ValueError(f"character already exists: {normalized}")
    character = Character(id=str(uuid.uuid4()), name=normalized, description=description)
    story.characters.append(character)
    return character


def add_shot(
    story: StoryProject,
    scene_id: str,
    description: str,
    *,
    camera_movement: str = "",
    lens: str = "",
    framing: str = "",
    lighting: str = "",
    image_reference: str | None = None,
    notes: str = "",
) -> Shot:
    if not any(scene.id == scene_id for scene in story.scenes):
        raise KeyError(f"unknown scene ID: {scene_id}")
    if not isinstance(description, str) or not description.strip():
        raise ValueError("shot description must be non-empty")
    number = max((shot.shot_number for shot in story.shots if shot.scene_id == scene_id), default=0) + 1
    shot = Shot(
        id=str(uuid.uuid4()), scene_id=scene_id, shot_number=number,
        description=description.strip(), camera_movement=camera_movement,
        lens=lens, framing=framing, lighting=lighting,
        image_reference=image_reference, notes=notes,
    )
    story.shots.append(shot)
    return shot


def import_fountain(text: str) -> StoryProject:
    """Parse common Fountain scene, action, character-cue and dialogue structures."""
    if not isinstance(text, str):
        raise TypeError("Fountain source must be text")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    story = StoryProject()
    for line in lines:
        stripped = line.strip()
        if stripped.lower().startswith("title:") and not story.title:
            story.title = stripped.split(":", 1)[1].strip()
        elif stripped.lower().startswith("author:") and not story.author:
            story.author = stripped.split(":", 1)[1].strip()

    current: Scene | None = None
    action_parts: list[str] = []
    index = 0

    def flush_action() -> None:
        nonlocal action_parts, current
        if current is not None and action_parts:
            block = "\n".join(action_parts).strip()
            if block:
                current.action = (current.action + "\n\n" + block).strip() if current.action else block
        action_parts = []

    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped:
            flush_action()
            index += 1
            continue
        if SCENE_HEADING.match(stripped):
            flush_action()
            current = add_scene(story, stripped)
            index += 1
            continue
        if current is not None and CHARACTER_CUE.fullmatch(stripped) and stripped.upper() == stripped:
            flush_action()
            character = stripped.strip()
            index += 1
            dialogue_lines: list[str] = []
            while index < len(lines):
                candidate = lines[index].strip()
                if not candidate:
                    break
                if SCENE_HEADING.match(candidate) or (
                    CHARACTER_CUE.fullmatch(candidate) and candidate.upper() == candidate
                ):
                    break
                dialogue_lines.append(candidate)
                index += 1
            if dialogue_lines:
                current.dialogue.append(Dialogue(character=character, text="\n".join(dialogue_lines)))
            continue
        if current is not None:
            action_parts.append(stripped)
        index += 1
    flush_action()
    return story


def export_fountain(story: StoryProject) -> str:
    lines: list[str] = []
    if story.title:
        lines.append(f"Title: {story.title}")
    if story.author:
        lines.append(f"Author: {story.author}")
    if lines:
        lines.append("")
    for scene in sorted(story.scenes, key=lambda item: item.scene_number):
        lines.extend([scene.heading, ""])
        if scene.action.strip():
            lines.extend([scene.action.strip(), ""])
        for dialogue in scene.dialogue:
            lines.extend([dialogue.character.upper(), dialogue.text.strip(), ""])
    return "\n".join(lines).rstrip() + "\n"


def save_story(project: Project, story: StoryProject) -> Path:
    errors = validate_story(story)
    if errors:
        raise ValueError("invalid story project: " + "; ".join(errors))
    story.revision += 1
    path = project.root / ".filmtool" / "story.json"
    payload = {"schema_version": 1, "story": asdict(story)}
    _atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
    return path


def load_story(project: Project) -> StoryProject:
    path = project.root / ".filmtool" / "story.json"
    if not path.is_file():
        return StoryProject()
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError("unsupported story project schema")
    raw = payload.get("story")
    if not isinstance(raw, dict):
        raise ValueError("story project data is malformed")
    scenes = []
    for item in raw.get("scenes", []):
        scene_data = dict(item)
        scene_data["dialogue"] = [Dialogue(**dialogue) for dialogue in scene_data.get("dialogue", [])]
        scenes.append(Scene(**scene_data))
    story = StoryProject(
        title=raw.get("title", ""),
        author=raw.get("author", ""),
        logline=raw.get("logline", ""),
        synopsis=raw.get("synopsis", ""),
        treatment=raw.get("treatment", ""),
        characters=[Character(**item) for item in raw.get("characters", [])],
        scenes=scenes,
        shots=[Shot(**item) for item in raw.get("shots", [])],
        revision=raw.get("revision", 1),
    )
    errors = validate_story(story)
    if errors:
        raise ValueError("stored story project is invalid: " + "; ".join(errors))
    return story


def export_shot_list_csv(story: StoryProject) -> str:
    output = __import__("io").StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "scene_number", "scene_heading", "shot_number", "description",
        "camera_movement", "lens", "framing", "lighting", "image_reference", "notes",
    ])
    scenes = {scene.id: scene for scene in story.scenes}
    for shot in sorted(story.shots, key=lambda item: (
        scenes[item.scene_id].scene_number if item.scene_id in scenes else 0,
        item.shot_number,
    )):
        scene = scenes.get(shot.scene_id)
        writer.writerow([
            scene.scene_number if scene else "",
            scene.heading if scene else "",
            shot.shot_number, shot.description, shot.camera_movement, shot.lens,
            shot.framing, shot.lighting, shot.image_reference or "", shot.notes,
        ])
    return output.getvalue()


def export_production_markdown(story: StoryProject) -> str:
    lines = [f"# {story.title or 'Untitled Production'}", ""]
    if story.logline:
        lines.extend(["## Logline", story.logline, ""])
    if story.synopsis:
        lines.extend(["## Synopsis", story.synopsis, ""])
    if story.treatment:
        lines.extend(["## Treatment", story.treatment, ""])
    lines.extend(["## Characters", ""])
    for character in story.characters:
        lines.append(f"- **{character.name}** — {character.description}")
        if character.continuity_notes:
            lines.append(f"  - Continuity: {character.continuity_notes}")
    lines.extend(["", "## Scenes", ""])
    for scene in sorted(story.scenes, key=lambda item: item.scene_number):
        lines.extend([f"### {scene.scene_number}. {scene.heading}", scene.action, ""])
        for dialogue in scene.dialogue:
            lines.extend([f"**{dialogue.character}**", dialogue.text, ""])
    lines.extend(["## Shot List", ""])
    for row in csv.reader(export_shot_list_csv(story).splitlines()):
        if row and row[0] != "scene_number":
            lines.append(
                f"- Scene {row[0]}, Shot {row[2]}: {row[3]} "
                f"(framing: {row[6]}; lens: {row[5]}; movement: {row[4]})"
            )
    return "\n".join(lines).rstrip() + "\n"
