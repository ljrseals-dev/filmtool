"""Agnostic, local-first filmmaking toolkit."""
__version__ = "0.11.0"

from .cusolver_adapter import CuSolverRGBFitter
from .stage import StageStatus, StageResult
from .keyframes import Keyframe, KeyframeTrack, cubic_bezier
from .timeline import (
    ScriptLine,
    build_timeline_from_script,
    timeline_hash,
    timeline_duration_seconds,
)
from .audio import FilterNode, AudioChain
from .captions import Captioner, WhisperCaptioner, segments_to_srt, segments_to_vtt
from .renderer import Renderer, RenderCapabilities, FFmpegRenderer
from .render_manager import RenderManager
from .proxy import generate_proxy
from .flattener import flatten_timeline, FilterGraph
from .project import Project, MediaEntry
from .mixing import set_chain, get_chain
from .mixer import (AutomationMode, AutomationPoint, AutomationLane, Send, ChannelStrip, MixerState, db_to_linear, linear_to_db, constant_power_pan, set_mixer, get_mixer)
from .effects import set_effects, evaluate_effects
from .analog_video import AnalogVideoSettings, set_analog_video, analog_video_filter, analog_video_settings
from .language import LanguageSettings, normalize_language_tag
from .llm import LLMConfig, OpenAICompatibleClient
from .prompting import TEMPLATES, TEMPLATE_BY_ID, PromptStore, hygiene_check, diagnose, validate_template_output
from .edit_plan import validate_edit_plan, preview_edit_plan, apply_edit_plan, undo_edit_plan, load_latest_undo_token
from .editor import ClipLocation, timeline_inventory, ensure_clip_ids, add_track, place_clip, move_clip_to_frame, ripple_delete_clip, split_clip, trim_clip, move_clip, set_track_locked, set_track_audio_state
from .media import sha256_file, ingest_media, list_media, find_missing_media, verify_media, relink_media, generate_thumbnail
from .story import Dialogue, Scene, Character, Shot, StoryProject, add_scene, add_character, add_shot, validate_story, import_fountain, export_fountain, save_story, load_story, export_shot_list_csv, export_production_markdown
from .subtitles import SubtitleCue, SubtitleTrack, validate_subtitle_track, parse_srt, parse_vtt, export_srt, export_vtt, retime_subtitles, save_subtitle_track, load_subtitle_track, import_subtitle_file, export_subtitle_file
from .template_discovery import (TemplateRecord, VerificationRecord, SearchQuery, TemplateCatalog, DiscoveryProvider, LocalCatalogProvider, TEMPLATE_VARIABLES, build_search_plan, discovery_sources)
from .color_grading import GradeSettings, preset as grading_preset, set_timeline_grade, clear_timeline_grade, timeline_grade, suggest_scene_grade, set_timeline_lut, clear_timeline_lut, timeline_lut
from .colorization_adapter import ColorizationAdapter, CallableColorizerAdapter, ColorizationResult, colorize_frames
from .neural_lut_predictor import FrameAnalysis, Prediction, PredictorAdapter, NeuralLutPredictor, CubeLUT, analyze_frame, generate_lut
from .neural_lut_adapter import NeuralLutAdapter, NeuralLutTrainingResult, TrainingPair
from .neural_bokeh_adapter import NeuralBokehAdapter, BokehSettings, BokehSequenceResult
from .cinematography import (CameraCatalog, CameraPose, CameraPath, CameraModel, field_of_view, camera_fov, depth_of_field, hyperfocal_distance, nd_exposure_factor, build_rig, plan_shot, get_look_preset, set_project_camera_setup, camera_space_point, view_matrix, projection_matrix, project_point, look_at_pose, deterministic_handheld_pose, attach_clip_camera_setup, read_clip_camera_setup, dolly_pose, orbit_pose, camera_plan_stage_result, CameraRendererAdapter, translate_camera, pan_tilt_roll, composition_guide)

__all__ = [
    "CameraCatalog", "CameraPose", "CameraPath", "CameraModel", "field_of_view", "camera_fov", "depth_of_field", "hyperfocal_distance", "nd_exposure_factor", "build_rig", "plan_shot", "get_look_preset", "set_project_camera_setup", "camera_space_point", "view_matrix", "projection_matrix", "project_point", "look_at_pose", "deterministic_handheld_pose", "attach_clip_camera_setup", "read_clip_camera_setup", "dolly_pose", "orbit_pose", "camera_plan_stage_result", "CameraRendererAdapter", "translate_camera", "pan_tilt_roll", "composition_guide",
    "CuSolverRGBFitter",
    "FrameAnalysis", "Prediction", "PredictorAdapter",
    "GradeSettings", "grading_preset", "set_timeline_grade", "clear_timeline_grade", "timeline_grade", "suggest_scene_grade",
    "ColorizationAdapter", "CallableColorizerAdapter", "ColorizationResult", "colorize_frames",
    "NeuralLutPredictor", "CubeLUT", "analyze_frame", "generate_lut",
    "NeuralLutAdapter", "NeuralLutTrainingResult", "TrainingPair",
    "NeuralBokehAdapter", "BokehSettings", "BokehSequenceResult",
    "set_timeline_lut", "clear_timeline_lut", "timeline_lut",
    "StageStatus", "StageResult", "Keyframe", "KeyframeTrack", "cubic_bezier",
    "ScriptLine", "build_timeline_from_script", "timeline_hash", "timeline_duration_seconds",
    "AutomationMode", "AutomationPoint", "AutomationLane", "Send", "ChannelStrip", "MixerState",
    "db_to_linear", "linear_to_db", "constant_power_pan", "set_mixer", "get_mixer",
    "FilterNode", "AudioChain", "Captioner", "WhisperCaptioner", "segments_to_srt", "segments_to_vtt",
    "Renderer", "RenderCapabilities", "FFmpegRenderer", "RenderManager", "generate_proxy",
    "flatten_timeline", "FilterGraph", "Project", "MediaEntry", "set_effects", "set_chain",
    "get_chain", "evaluate_effects", "AnalogVideoSettings", "set_analog_video", "analog_video_filter", "analog_video_settings", "LanguageSettings", "normalize_language_tag",
    "LLMConfig", "OpenAICompatibleClient", "TEMPLATES", "TEMPLATE_BY_ID", "PromptStore",
    "hygiene_check", "diagnose", "validate_template_output", "validate_edit_plan",
    "preview_edit_plan", "apply_edit_plan", "undo_edit_plan", "load_latest_undo_token",
    "ClipLocation", "timeline_inventory", "ensure_clip_ids", "add_track", "place_clip",
    "move_clip_to_frame", "ripple_delete_clip", "split_clip", "trim_clip", "move_clip",
    "set_track_locked", "set_track_audio_state", "sha256_file", "ingest_media", "list_media",
    "find_missing_media", "verify_media", "relink_media", "generate_thumbnail", "Dialogue",
    "Scene", "Character", "Shot", "StoryProject", "add_scene", "add_character", "add_shot",
    "validate_story", "import_fountain", "export_fountain", "save_story", "load_story",
    "export_shot_list_csv", "export_production_markdown", "SubtitleCue", "SubtitleTrack",
    "validate_subtitle_track", "parse_srt", "parse_vtt", "export_srt", "export_vtt",
    "retime_subtitles", "save_subtitle_track", "load_subtitle_track", "import_subtitle_file",
    "export_subtitle_file", "TemplateRecord", "VerificationRecord", "SearchQuery",
    "TemplateCatalog", "DiscoveryProvider", "LocalCatalogProvider", "TEMPLATE_VARIABLES",
    "build_search_plan", "discovery_sources",
]
