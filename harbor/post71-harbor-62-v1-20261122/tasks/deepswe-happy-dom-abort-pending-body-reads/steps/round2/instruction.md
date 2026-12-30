## Task Description

Remove the deprecated asynchronous and viewport convenience aliases from Happy DOM’s detached-window API. Callers should use the existing lifecycle and viewport methods directly. Preserve the existing DOM, navigation, resource-loading, and browser behavior outside these aliases.

## Requirement Changes

Retire exactly five callable methods on the object exposed as window.happyDOM: whenAsyncComplete, cancelAsync, setWindowSize, setInnerWidth, and setInnerHeight. None remains usable as a function. A retired name may be absent or expose a non-callable value; no particular property-deletion technique or invocation error message is required.

Do not reintroduce the deprecated methods through alternate argument forms. The viewport aliases remain retired for width-only, height-only and combined requests. Those requests describe variants of the same retired convenience API rather than independent new capabilities.

## Features to Preserve

Keep waitUntilComplete and abort usable and awaitable. Waiting for tracked work continues to observe its completion. Aborting pending work continues to cancel it. Closing a standalone window or a browser and replacing discarded page state must cancel the associated timers and animation-frame callbacks and preserve established pending-body-read rejection behavior. Implementations may capture native timer functions or resolve them at call time.

Preserve setViewport for supported width, height, combined viewport and device-pixel-ratio updates. Preserve setURL and the corresponding location update. Keep all other existing browser, navigation, response-body, and detached-window lifecycle contracts.

## API Contract

The replacement APIs remain available through window.happyDOM with their existing argument and result contracts: waitUntilComplete, abort, setViewport and setURL. Lifecycle operations continue to return awaitable results where previously supported. Width, height and pixel-ratio updates remain visible through the corresponding window properties. Retirement imposes no particular internal storage, timer scheduler, or implementation layout.
