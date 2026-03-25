"""Manual Stage 4/5 broad-group mapping for NSW Mathematics K-10."""

from __future__ import annotations


def _group(title: str, folder: str, focus_codenames: list[str]) -> dict:
    """Build one broad-group entry that lists its focus areas in folder order."""
    return {
        "title": title,
        "folder": folder,
        "focus_codenames": focus_codenames,
    }


def _topic(title: str, folder: str, groups: list[dict]) -> dict:
    """Build one top-topic entry that contains its ordered broad groups."""
    return {
        "title": title,
        "folder": folder,
        "groups": groups,
    }


K10_SCOPE_LAYOUTS = {
    "stage_4": {
        "mathematics": [
            _topic(
                "Number and algebra",
                "number_and_algebra",
                [
                    _group(
                        "Number and finance",
                        "01_number_and_finance",
                        ["fa783c951a", "fad6ecbfc4"],
                    ),
                    _group(
                        "Ratios and rates",
                        "02_ratios_and_rates",
                        ["faf41ae0d9"],
                    ),
                    _group(
                        "Algebra and equations",
                        "03_algebra_and_equations",
                        ["fafcecf0db", "fa5d58f980", "fa2b36d99b"],
                    ),
                    _group(
                        "Linear and non-linear relationships",
                        "04_linear_and_non_linear_relationships",
                        ["fa6ebf0c74"],
                    ),
                ],
            ),
            _topic(
                "Measurement and space",
                "measurement_and_space",
                [
                    _group(
                        "Length, area and volume",
                        "01_length_area_and_volume",
                        ["fa498c8819", "fa3b012530", "fa81d78b9c"],
                    ),
                    _group(
                        "Pythagoras and trigonometry",
                        "02_pythagoras_and_trigonometry",
                        ["facc79fb0a"],
                    ),
                    _group(
                        "Geometrical properties and figures",
                        "03_geometrical_properties_and_figures",
                        ["fa7949a8dc", "fa77304c54"],
                    ),
                ],
            ),
            _topic(
                "Statistics and probability",
                "statistics_and_probability",
                [
                    _group(
                        "Data classification, visualisation and analysis",
                        "01_data_classification_visualisation_and_analysis",
                        ["fa1961f47c", "faf3cc6dd1"],
                    ),
                    _group(
                        "Probability",
                        "02_probability",
                        ["faeb7df99f"],
                    ),
                ],
            ),
        ]
    },
    "stage_5": {
        "mathematics_core": [
            _topic(
                "Number and algebra",
                "number_and_algebra",
                [
                    _group(
                        "Number and finance",
                        "01_number_and_finance",
                        ["facb3aa952", "fab73ea3dd", "fa54356e3c"],
                    ),
                    _group(
                        "Algebra and equations",
                        "02_algebra_and_equations",
                        ["fa0f9951b1", "fad97db224", "fa0e151fb2"],
                    ),
                    _group(
                        "Linear and non-linear relationships",
                        "03_linear_and_non_linear_relationships",
                        ["fa7f703ea7", "fa528f5a54", "fafee6f5b1", "fa9dbfae94"],
                    ),
                ],
            ),
            _topic(
                "Measurement and space",
                "measurement_and_space",
                [
                    _group(
                        "Pythagoras and trigonometry",
                        "01_pythagoras_and_trigonometry",
                        ["fac59b13b0", "fad171c0a4"],
                    ),
                    _group(
                        "Length, area and volume",
                        "02_length_area_and_volume",
                        ["fad37504e5", "fab476201c"],
                    ),
                    _group(
                        "Geometrical properties and figures",
                        "03_geometrical_properties_and_figures",
                        ["fa6d9fa8bc"],
                    ),
                ],
            ),
            _topic(
                "Statistics and probability",
                "statistics_and_probability",
                [
                    _group(
                        "Data classification, visualisation and analysis",
                        "01_data_classification_visualisation_and_analysis",
                        ["fa0b12861f", "fac65551f8"],
                    ),
                    _group(
                        "Probability",
                        "02_probability",
                        ["fadd685070"],
                    ),
                ],
            ),
        ],
        "mathematics_paths": [
            _topic(
                "Number and algebra",
                "number_and_algebra",
                [
                    _group(
                        "Further algebra and equations",
                        "01_further_algebra_and_equations",
                        ["fa0ac6000c", "fa7879a3d5", "fa24d5bd5b", "fa8d9baa84", "fab83522c4", "fa587a4c87"],
                    ),
                    _group(
                        "Variation and rates of change",
                        "02_variation_and_rates_of_change",
                        ["fa9b67bc3e", "fa90736232"],
                    ),
                    _group(
                        "Functions and graphs",
                        "03_functions_and_graphs",
                        ["fab720e184", "fa633cd425", "fac28d3aef", "fa0379c0d0", "fa4ba33ef2"],
                    ),
                ],
            ),
            _topic(
                "Measurement and space",
                "measurement_and_space",
                [
                    _group(
                        "Further trigonometry",
                        "01_further_trigonometry",
                        ["fa381c0ce0", "fa632cab9d"],
                    ),
                    _group(
                        "Further area and volume",
                        "02_further_area_and_volume",
                        ["faa621ba82", "fa7092943a"],
                    ),
                    _group(
                        "Geometrical figures and proof",
                        "03_geometrical_figures_and_proof",
                        ["fa222c8206", "fad76393f0", "fa6eb2f57b"],
                    ),
                    _group(
                        "Introduction to networks",
                        "04_introduction_to_networks",
                        ["fae172f5e1"],
                    ),
                ],
            ),
            _topic(
                "Statistics and probability",
                "statistics_and_probability",
                [
                    _group(
                        "Data analysis and statistical enquiry",
                        "01_data_analysis_and_statistical_enquiry",
                        ["fa134ba697"],
                    ),
                    _group(
                        "Further probability",
                        "02_further_probability",
                        ["fa45bd1262"],
                    ),
                ],
            ),
        ],
    },
}


def layout_for_scope(scope_key: str) -> dict[str, list[dict]]:
    """Return the ordered top-topic layout for one K-10 scope."""
    return K10_SCOPE_LAYOUTS[scope_key]
