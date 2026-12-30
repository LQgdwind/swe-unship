## Task Description
Retire the built-in word-based passphrase generator from TeamPass’s Passwords/Items editor. Credential generation in this editor is being consolidated around the existing random-password generator. Users must still be able to enter passwords themselves, including passphrases created elsewhere.

The affected public interface is the item editor reached through `index.php?page=items`, covering both New item and editing a saved item through its detail-view Edit action. The relevant editor presentation and behavior reside in `app/pages/items.php` and `app/pages/items.js.php`.

This is a focused capability deletion, not a change to password storage policy. Preserve the existing repair that allows an authorized user to clear a saved password and finish saving successfully. Do not restore the former behavior of silently retaining the previous secret when an allowed password clear is saved, and do not broaden this task into unrelated editor repairs.

## Requirement Changes
The loaded New item editor and saved-item editor must no longer offer a built-in passphrase-generation action. Remove the user-facing entry point rather than leaving a disabled control or replacing it with another word-based password generator.

Retire the dedicated passphrase-options interface as well. Neither editor may offer a passphrase-options action, a dedicated options panel, or dedicated controls for word count, separator, or capitalization. This includes recognizable replacement interfaces under different names; changing control identifiers or labels does not retire the capability if users can still access it.

The retirement must remain effective throughout the existing editor lifecycle:

- Opening New item must offer neither passphrase generation nor its dedicated options.
- Opening a saved item through detail-view Edit must offer neither interface.
- Cancelling an editor and opening another New item editor must not bring either interface back.
- Navigating afresh to the Items page and reopening a saved item for editing must not restore either interface, including when a separator preference was selected through the former interface.

The editor must provide no user-facing workflow for producing word-based passwords, customizing their generation, or initiating generator-driven insertion into the ordinary Password field. These removals do not prohibit saving word-based text entered manually.

The required boundary is the visible and accessible product interface, including disabled controls and visible labels around visually concealed inputs. Hidden, inactive markup alone is not an offered interface. No retirement message is required.

## Features to Preserve
Keep the adjacent password workflows functional without the retired generator:

- **Manual password entry:** Users can type or paste a non-empty hyphen-separated word-based password into New item. Saving and subsequently reopening the item must reveal exactly the entered password. Do not introduce a passphrase-format prohibition.
- **Ordinary replacement:** Replacing a saved password with a different non-empty value and saving must persist that replacement. After closing and reopening the item, the normal detail-view reveal control must display the replacement rather than the previous value or an empty password.
- **Password clearing:** For a user allowed to save an empty password, completely emptying a saved item’s Password field and saving must persist an empty password. Saving must complete the return to item detail rather than remain stuck in a loading state. Reopening must show the existing empty-password state rather than expose the previous secret.
- **Random-password generation:** The existing random-password generation action must remain available in New item and fill the Password field with a non-empty value. That value must be inspectable through the editor’s official show control and saveable without manual replacement. Reopening and revealing the saved item must return exactly the generated value.
- **Editor show/mask behavior:** In a saved-item editor with a loaded non-empty password, holding the official show control must expose the current password as unmasked text. Releasing it must mask the field again without changing its value.
- **Cancellation:** Replacing a saved password in the editor and choosing Cancel instead of Save must leave the persisted password unchanged. The editor must close, and subsequently reopening and revealing the item must return the previously saved password, not the cancelled replacement.

These preservation requirements concern the named user-facing workflows. They do not establish additional guarantees about unrelated item-editor internals or other reveal mechanisms.

## API Contract
The contract for this task is the existing authenticated Items-page UI, not a new programmatic API. For a user with access to a writable folder, New item and detail-view Edit must continue to open usable editors containing the ordinary Password field and retained controls. Removing or preventing the editor from loading is not a substitute for retiring its passphrase interface.

Password persistence continues through the ordinary Save action. Successful saves of supported manual passwords and retained random-generator values must preserve the exact password text for later revelation. A deliberate empty-password save remains subject to the existing authorization boundary; this task adds no empty-password permissions, defaults, or error messages. Cancel remains a non-saving action.

No particular random value, character composition, generation algorithm, or random-generator option default is introduced by this change. Keep the existing random-password capability distinct from the retired word-based generator.

Retirement does not prescribe PHP or JavaScript callable names, storage keys, stored preference representations, deletion of old preference data, dormant-handler removal, or library removal. Previously stored passphrase preferences may remain internally, but they must not expose or restore the retired interface. No new endpoint, response shape, error type, or fixed retirement notice is required.
