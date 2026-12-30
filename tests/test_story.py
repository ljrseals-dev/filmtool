from filmtool.project import Project
from filmtool.story import (
    StoryProject, add_character, add_scene, add_shot, export_fountain,
    export_production_markdown, export_shot_list_csv, import_fountain,
    load_story, save_story, validate_story,
)


def test_fountain_import_export_preserves_scenes_and_dialogue():
    source = """Title: Night Shift
Author: A. Writer

INT. CONTROL ROOM - NIGHT

The monitors flicker.

MARA
We have a signal.

CUT TO:

EXT. ROOFTOP - DAWN

Rain falls.
"""
    story = import_fountain(source)
    assert story.title == "Night Shift"
    assert story.author == "A. Writer"
    assert len(story.scenes) == 2
    assert story.scenes[0].heading == "INT. CONTROL ROOM - NIGHT"
    assert story.scenes[0].dialogue[0].character == "MARA"
    exported = export_fountain(story)
    assert "MARA\nWe have a signal." in exported
    assert "EXT. ROOFTOP - DAWN" in exported


def test_story_and_storyboard_persist_with_scene_links(tmp_path):
    project = Project.create(tmp_path / "film")
    story = StoryProject(title="Étoile", logline="A story.")
    character = add_character(story, "Mara", "Pilot")
    scene = add_scene(story, "INT. CONTROL ROOM - NIGHT", "The monitors flicker.")
    scene.dialogue.append(__import__("filmtool.story", fromlist=["Dialogue"]).Dialogue(character.name, "Ready."))
    shot = add_shot(
        story, scene.id, "Slow push toward the monitor",
        camera_movement="dolly in", lens="35mm", framing="medium close-up",
        lighting="cool practicals",
    )
    path = save_story(project, story)
    loaded = load_story(project)
    assert path.is_file()
    assert loaded.title == "Étoile"
    assert loaded.characters[0].name == "MARA"
    assert loaded.shots[0].scene_id == loaded.scenes[0].id
    assert loaded.shots[0].id == shot.id
    assert validate_story(loaded) == []


def test_shot_list_exports_csv_and_production_document(tmp_path):
    story = StoryProject(title="Production")
    scene = add_scene(story, "EXT. STREET - DAY")
    add_shot(story, scene.id, "Wide establishing shot", framing="wide", lens="24mm")
    csv_text = export_shot_list_csv(story)
    markdown = export_production_markdown(story)
    assert "scene_heading" in csv_text
    assert "Wide establishing shot" in csv_text
    assert "Shot List" in markdown
    assert "EXT. STREET - DAY" in markdown


def test_shots_must_reference_existing_scenes():
    story = StoryProject()
    with __import__("pytest").raises(KeyError):
        add_shot(story, "missing-scene", "An establishing shot")
