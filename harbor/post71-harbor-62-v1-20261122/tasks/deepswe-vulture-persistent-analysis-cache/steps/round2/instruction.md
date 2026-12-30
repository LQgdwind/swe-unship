## Task Description

Change Vulture's persistent analysis cache into an explicitly refreshed analysis snapshot. Keep caching useful: reuse valid, runtime-compatible analysis for currently discovered cached paths, analyze previously uncached paths, and restrict current results to the current discovery scope. Users explicitly refresh snapshots with --cache-clear.

## Requirement Changes

Source-content changes no longer refresh an existing cached entry, including changes through hard links and changes to explicitly supplied whitelist source files. Changes to project dependencies no longer refresh cached direct importers or propagate refreshing through transitive import dependencies. Changes to cache_settings no longer refresh existing entries; continue accepting the argument. Current analysis settings still govern previously uncached paths and explicit rebuilding.

Changes to packaged whitelist resources no longer refresh importing project modules' cached analysis. Updated resources may still be loaded and analyzed. No resource-loading API or loader call count is prescribed.

Reuse complete stored analysis, including definitions, name-use effects, finding types, filenames, first and last line numbers, messages and confidence. Do not substitute current-source metadata or uses into otherwise reused analysis. This policy concerns existing entries, including successful snapshots whose source later becomes syntactically invalid; it does not require creating reusable entries for unsuccessful analysis. Ordinary uncached input-error behavior remains unchanged.

Stop automatically evicting entries for deleted or renamed project files. Retain their normalized keys in the persisted modules mapping across saves, but exclude all analysis belonging to undiscovered paths from current results. Historical definitions must not be reported, and historical name uses must not suppress findings in current modules. Treat a renamed file's new path as uncached: analyze it and attribute findings to the new path while retaining the old key. Historical entries must not prevent discovery and analysis of additional new paths.

## Features to Preserve

Preserve --cache-clear as an explicit rebuild using current source and settings. Remove all selected cache-directory contents, including unrelated nested contents, before rebuilding. Removed corrupt artifacts must not produce a corruption warning during rebuilding.

Preserve runtime compatibility invalidation independently of project freshness. Changes to the Python runtime signature, package version or cache version still force rebuilding and are not cache corruption. Preserve package-version discovery through importlib.metadata.version and the expressly required module-level importlib binding in vulture.cache.

A missing main cache and backup cause a silent full scan. Corrupt or unreadable main cache data, checksum metadata containing invalid JSON, a non-object value, or a non-string digest, and actual artifact checksum mismatches produce a stderr warning containing 'cache is corrupted or unreadable' and cause a full scan from current source. A corrupt main cache must not silently reuse a valid backup instead of rebuilding. Metadata retains the existing checksum field for the actual main-cache bytes. Keep the established handling of other metadata values.

Every successful save, including the first, writes the main cache, a matching backup and checksum metadata. Under the snapshot contract, saving after discovered source contents change updates the persisted main and matching backup bytes and the artifact checksum without refreshing stored analysis. This does not prescribe additional payload fields. Preserve safe partial persistence when KeyboardInterrupt interrupts scanning, followed by reraising the exception. Concurrent Vulture processes must leave usable cache data; main and backup remain valid JSON during concurrent saves. No stronger concurrency or storage-layout guarantee is introduced.

Preserve ordinary uncached analysis, discovery, exclusions, analysis rules, reporting, configuration handling and input-error behavior. Ordinary CLI operation must not create a cache directory unless caching is enabled. For unchanged input, reused analysis remains semantically equivalent to fresh analysis.

## API Contract

Retain Vulture(verbose=False, ignore_names=None, ignore_decorators=None, cache_dir=None, cache_settings=None) through the existing package and core-module entry points, scavenge(paths, exclude=None), unused_funcs, unused_vars, and get_unused_code(min_confidence=0, sort_by_size=False). cache_dir=None selects ordinary uncached operation. Accepting cache_settings does not require reading an otherwise unused implementation variable.

Preserve existing Item results, inclusive confidence filtering, default case-insensitive filename/first-line ordering and ascending-size ordering when requested. Invalid confidence thresholds outside 0 through 100 raise ValueError with 'min_confidence must be between 0 and 100.'.

Expose scanned and reused statistics as sets of normalized paths. A reused discovered path belongs in reused and not scanned; an analyzed uncached path belongs in scanned. No intermediate publication timing or additional statistics key is required.

Retain normalize_path, including case-insensitive handling on Windows, get_cache_path returning a pathlib.Path for cache.json, normalized keys in the top-level modules mapping, cache.json.bak and cache.json.meta. Retain --cache, --cache-dir and --cache-clear. Caching remains disabled by default and defaults to .vulture-cache when enabled. Preserve existing report and exit-code behavior. No private helper, cached-analysis call graph, internal import alias or additional cache payload field is required.