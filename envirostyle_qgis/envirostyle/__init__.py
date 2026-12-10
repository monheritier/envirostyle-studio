"""EnviroStyle: standalone environmental cartography design toolkit."""
from .core import (catalog, list_themes, get_theme, get_reference_palette,
                   normalize, detect_role, resolve_style, suggest_style,
                   plan_categories, list_water_palettes, get_water_palette)
from .matching import clean_hex, to_oklch, distance, contrast_ratio, match_palettes
from .diagnostics import diagnose_layers
from .makeover import makeover_presets, makeover_layer_plan, plan_map_makeover
from .vocabulary import vocabulary, list_palette_collections, list_design_palettes, get_design_palette, list_sectors, import_palette_pack

__version__ = '1.0.4.1'
__all__ = ['catalog','list_themes','get_theme','get_reference_palette',
           'normalize','detect_role','resolve_style','suggest_style',
           'plan_categories','list_water_palettes','get_water_palette',
           'clean_hex','to_oklch','distance','contrast_ratio','match_palettes',
           'diagnose_layers','vocabulary','list_palette_collections','list_design_palettes','get_design_palette', 'makeover_presets','makeover_layer_plan','plan_map_makeover', 'list_sectors','import_palette_pack', 'extract_photo_palette_pixels','photo_presets_from_swatches','photo_palettes_from_image','make_photo_palette_pack', 'get_official_state', 'install_official_catalog',
    'validate_manifest', 'verify_download']

from .cloud_catalog import (get_official_state, install_official_catalog,
    validate_manifest, verify_download)

from .photo_palette import extract_photo_palette_pixels, photo_presets_from_swatches, photo_palettes_from_image, make_photo_palette_pack

from .accessibility import audit_palette, enhance_essential_contrast, export_report, report_markdown, report_html
from .semantic import interpret_prompt, propose_from_prompt, recommended_vocabulary
from .thematic import class_colors, check_invariants
from .local_llm import tag_with_local_ollama
__all__ += ['audit_palette','enhance_essential_contrast','export_report','report_markdown',
            'report_html','interpret_prompt','propose_from_prompt','recommended_vocabulary',
            'class_colors','check_invariants','tag_with_local_ollama']

from .intelligence import analyze_context, compose_three, palette_review_decision
__all__ += ['analyze_context', 'compose_three', 'palette_review_decision']

from .high_contrast import high_contrast_variant, high_contrast_roles, outline_for
from .adjacency import audit_pairs, assign_colors, expand_candidates, worst_distance
from .tokens import to_dtcg, to_css, to_gpl, to_maplibre, to_sld, export_all as export_tokens
from .vocabulary import save_user_palette
__all__ += ['high_contrast_variant', 'high_contrast_roles', 'outline_for', 'audit_pairs',
            'assign_colors', 'expand_candidates', 'worst_distance', 'to_dtcg', 'to_css',
            'to_gpl', 'to_maplibre', 'to_sld', 'export_tokens', 'save_user_palette']
from .graph_coloring import color_graph, pool_from_palette, choose_pool
from .token_sync import parse_tokens, extract_style_colors, drift_report, drift_html
__all__ += ['color_graph', 'pool_from_palette', 'choose_pool', 'parse_tokens',
            'extract_style_colors', 'drift_report', 'drift_html']
