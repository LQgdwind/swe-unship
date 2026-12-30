## Task Description

Retire flat CSV import of non-visibility EDA metadata from Part-DB’s browser Parts import workflow. Inventory files must no longer silently configure schematic annotations, KiCad library assignments, or manufacturing and simulation exclusions. CSV visibility imports remain supported, including the existing inverse interpretation of `eda_invisible`.

The scope is the localized Parts import page, such as `/en/parts/import`, its native file-upload form and Import action, and the resulting part detail and EDA editor pages. Apply the change to CSV imports selected explicitly and CSV imports recognized automatically from a `.csv` filename. Otherwise-valid files containing retired columns must continue to import successfully and provide links to their imported parts.

This is a retirement of import capabilities, not a removal of EDA information from the product. Keep the import form, format selection, EDA detail fields, and usable EDA editor controls available.

## Requirement Changes

Stop populating the following settings from either spelling of each flat CSV column:

- Schematic reference prefix: `eda_reference_prefix` and `kicad_reference`.
- Schematic value: `eda_value` and `kicad_value`.
- KiCad schematic-symbol assignment: `eda_kicad_symbol` and `kicad_symbol`.
- KiCad footprint library assignment: `eda_kicad_footprint` and `kicad_footprint`.
- BOM exclusion: `eda_exclude_from_bom` and `eda_exclude_bom`.
- PCB/board exclusion: `eda_exclude_from_board` and `eda_exclude_board`.
- Simulation exclusion: `eda_exclude_from_sim` and `eda_exclude_sim`.

The presence of these columns must not itself cause an import error or prevent otherwise-valid parts from being created. Their contents must not configure the corresponding EDA settings.

For newly imported parts, Reference prefix, EDA Value, KiCad schematic symbol, and EDA KiCad footprint must remain blank, including empty values in their associated editor controls. Exclude part from BOM, Exclude part from PCB/Board, and Exclude part from simulation must display No and retain the same editor state as a comparable import omitting the retired columns.

These outcomes must persist when the resulting part page is reloaded or revisited. They must reflect the actual editor state, not merely suppressed detail-page output. The corresponding editor widgets must remain visible, enabled, focusable, and editable where applicable. Enhanced widgets may continue to represent underlying form controls.

The EDA KiCad footprint assignment is distinct from the ordinary inventory Footprint relationship. Retiring the former must not disable the latter. No precedence rule for simultaneous canonical and alias columns is introduced by this task.

## Features to Preserve

Preserve CSV visibility compatibility independently of the retired metadata. `eda_invisible` remains an inverse visibility input: a true value disables forced visibility, with Force visibility displaying No. `eda_visibility` remains a direct visibility input: a true value enables forced visibility, displaying Yes. Do not replace inverse handling with a plain key rename that reverses its meaning.

Keep the adjacent browser import behavior intact:

- CSV separation remains configurable. Both semicolon-separated imports and comma-separated inventory imports remain usable; the existing default separator is a semicolon.
- Ordinary part name and description imports remain effective. A selected valid Category override determines the resulting part category even when the CSV supplies a different category value.
- Selecting Mark all imported parts as Needs review marks imported parts for review and produces the visible Needs review badge, including when the CSV requests an unmarked state. The option remains unchecked by default.
- Create unknown data structures remains checked by default. When enabled, importing an unknown ordinary footprint name creates a visible Footprint relationship. When disabled, an otherwise-valid part with an unknown footprint still imports but has no Footprint relationship.
- Abort on invalid data remains checked by default. When this option is checked, a submission with neither a CSV category nor a Category override must show category-validation feedback identifying the submitted part and explaining that a valid category is required. A generic failure notification alone is insufficient.

These preservation requirements concern the specified CSV workflows, not every inventory field, editor operation, or import format.

## API Contract

The public interface for this change is the existing authorized browser workflow at the localized `/parts/import` route. Users must remain able to attach a file using the native file input, choose CSV explicitly or use automatic recognition of a `.csv` filename, configure the existing import options, and submit using Import. Successful imports must expose links to the created parts, whose Extended info and EDA editor views show the final blank or default outcomes described above.

Retired column names are accepted without applying their former EDA effects. The four retired text settings are blank rather than populated from the file; the three retired exclusions visibly remain No and match the editor defaults of an import without those columns. No distinction between internal null and false storage is required for exclusions.

Keep the existing form and relevant EDA fields available rather than removing or disabling them to achieve retirement. This task prescribes no internal PHP signature, serializer architecture, storage representation, or inactive-handler cleanup strategy.

Other file formats and non-browser APIs are outside the scope of this change. No additional malformed-input contract, exact validation-message placement, error-container layout, or broader transaction guarantee is introduced.
