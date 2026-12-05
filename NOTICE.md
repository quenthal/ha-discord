# Attribution and modifications

Source: Home Assistant Core, Copyright the Home Assistant Authors.
License: Apache License 2.0, reproduced in LICENSE.md.
Baseline: tag 2026.12.0, commit 7574142344f54a1d052918c7ecb7c5172f2a7dcb. Earlier baselines: 2026.10.4 (357cae5c598dfcd7a0ea7dc5b1facccd4ec6037b) and 2026.11.2 (ff5d56b825a0fb66b03d01bc297d49e206cdaba3).
Original path: homeassistant/components/discord/.

Modified files in this distribution:

- notify.py: read local attachments in the executor; use independent memory buffers per destination; close buffers and the client on failures.
- manifest.json: custom integration version, documentation, issue tracker and maintainer.
- strings.json: resolve Home Assistant translation references into standalone English text.

Added HACS metadata, English translations, regression tests, validation workflow, and documentation. Other integration source files are retained from the upstream baseline. No affiliation with or endorsement by Home Assistant or Discord is implied.

Discord brand icons are copied unchanged from https://github.com/home-assistant/brands/tree/master/core_integrations/discord. Discord names and marks belong to their respective owner; they identify the supported service.
