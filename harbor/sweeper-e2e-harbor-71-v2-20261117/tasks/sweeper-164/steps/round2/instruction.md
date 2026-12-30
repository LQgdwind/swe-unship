## Task Description

SilverBullet should distinguish application-managed wiki references from explicitly authored Markdown URLs. Change page rename so that incoming ordinary, non-embedded Markdown links on other pages are no longer automatically rewritten. Authors should retain control over these portable URLs, even when a destination becomes stale after a rename.

The user-facing operation is a rename through the top-bar page-name control. Rename must continue to succeed, preserve the target page’s content, and make the page accessible at its new URL. Wiki-link maintenance and embedded-content maintenance must remain supported. In particular, do not reintroduce stale references in wiki transclusions or Markdown page embeds.

The destination-retention requirement applies to persisted referring-page content: reopening or reloading that page must show the original authored Markdown destinations, not merely an unchanged view in an editor that was already open.

## Requirement Changes

Stop automatic maintenance of incoming `[label](destination)` links on other pages when their target page is renamed. Preserve the authored destination and label rather than replacing the old page component with the new name.

This requirement includes the following extensionless page-destination forms:

- Relative paths, including a reference from a page in a child folder to a root-level target. Keep the original relative path rather than recalculating a path to the renamed target.
- Root-absolute destinations beginning with `/`. Preserve the leading slash and the entire original destination.
- Destinations containing literal spaces and enclosed in angle brackets. Preserve the spaces, angle wrapping, and label.
- Header-addressed destinations using a `#` suffix. Preserve both the original page component and the original header suffix.
- Character-position-addressed destinations using `@` followed by a numeric position. Preserve both the original page component and the numeric suffix.

Apply the same boundary consistently when a referring page contains multiple ordinary Markdown links to the renamed target. Every such destination must remain authored as before, including when the replacement page name has a different length. Preserve their labels, surrounding and intervening text, and unrelated references. Partial rewriting is not compliant.

This is a scoped retirement of incoming ordinary Markdown-link maintenance. It does not remove page rename, wiki-link updates, wiki transclusion updates, or Markdown embed updates. It does not define how relative references inside the renamed page are handled when that page moves between folders.

## Features to Preserve

Ordinary wiki links on other pages must continue following a renamed target. After the referring page is reopened, its wiki reference must use the new page name rather than remain pointed at the old name.

Wiki transclusions must also continue following the target. After reopening the holder page, the transclusion must render the target’s body without a stale old-target reference or an unsupported-content error caused by that stale reference. A heading within the embedded body is content, not the page’s reference identity; renaming the page need not change that heading.

Markdown page embeds written as `![label](destination)` remain maintained references. Their destinations must follow the new page name, their labels must remain unchanged, and the target body must still render after the holder is reopened. This distinction must work within a single page containing both an ordinary Markdown link and a Markdown embed to the same target: the ordinary destination remains unchanged while the embed follows the rename.

A successful rename must preserve the target’s body text, display the new page name in the top bar, and navigate to the new page URL. Reopening that URL must still display the new page name and preserved content.

Unrelated ordinary wiki links on a referring page must retain their destinations after another target is renamed. Following such a link must still navigate to its existing destination and display that page’s body.

## API Contract

The public interaction covered by this change is entering a different available page name in the top-bar page-name control and pressing Enter. Successful completion is observable through the new page name, new browser URL, and preserved target content.

For incoming non-embedded Markdown links on other pages, the persisted result is the original authored link spelling, including the destination forms and adjacent content described above. Incoming-reference discovery must not cause these ordinary destinations to be rewritten or make their presence a reason to reject the rename. Destination retention must remain observable after reopening the referring page.

The syntax boundary is significant: `[label](destination)` is an ordinary Markdown link for this contract; `![label](destination)` is an embed and must continue being updated. Wiki links and wiki transclusions likewise remain outside the retirement.

Retained ordinary destinations may become dangling. No redirect, replacement link, or particular dangling-link message is required. Refusing the rename, losing target content, or failing to make the renamed page accessible does not satisfy destination retention.

This change introduces no new callable signatures, return types, invalid-name rules, collision behavior, or error messages. It does not prescribe indexing records, storage formats, internal write activity for unchanged referring pages, or internal helper structure.
