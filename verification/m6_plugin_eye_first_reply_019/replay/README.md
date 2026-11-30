# Archived 018 observation replay

archived.py uses the sealed 018 session and tool ledgers. It captures and pins the actual App and stdio result boundaries, decoded PNG hashes, original eye view and image roles. It reads no model answer, reviewer score or fixture labels.

check.py replays all 20 sessions and 137 replies with the original presentation, summary only, deduplication only and the combined presenter. The original serialization reproduces both retained protocol frames byte for byte. Each reconstructed result uses the actual typed PNGs received so far in that session. The independent checker recovers their original surface, illumination, crop, camera and ordering. The original 12 error replies remain exact.

| Presentation | Text bytes | PNGs | Decoded PNG bytes | Stdio envelope bytes | App envelope bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 018 | 772,913 | 111 | 1,976,761 | 3,467,970 | 3,537,065 |
| Summary only | 793,154 | 111 | 1,976,761 | 3,489,453 | 3,558,548 |
| Deduplication only | 859,709 | 60 | 1,084,924 | 2,368,528 | 2,437,623 |
| Combined | 879,950 | 60 | 1,084,924 | 2,390,011 | 2,459,106 |

The 13 grouped replies preserve the original signed position measurements, checked native corners, geometry and shading angles, fixed-surface lighting comparisons and separate unavailable ranges. The same mixed scene contributes two grouped replies with both a signed depth change and independent authored corner changes. Two grouped replies preserve shading differences alongside geometric changes with no observed authored change. The fully hidden reply gives no principal-layer numbers. This is a check of observable facts.

Initial delivery, reuse in the same and later packets, and explicit reread are checked with authentic images. Controlled changes of scene identity, revision, approved reference and camera prevent active reuse even when the source bytes are identical. Explicit reread delivers pixels and the originating archived camera. A different session rejects the previous reference. Output-path discipline leaves each replay generation intact.

The raw original index is in replay/source_001/RESULT.json under the current private run directory. replay/candidate_002/RESULT.json pins the final replay and detailed per-event proofs. The earlier candidate_001 receipt used a naive key order when rebuilding App image objects. The final checker preserves the original App key order. This did not change byte totals or presenter behavior. The separately timed replay includes local adaptation and envelope encoding. Presentations generated in this replay never entered a new App client or model.

formal_wire.py verifies the separately captured 019 App batch. It joins each actual model tool item to the original relay and native receipts, rechecks full native frame crops, and tracks what the App received by scene state and archived observation. A successfully delivered image says nothing about whether the model retained it. For each purpose-switch turn it records the exact two current-surface lighting roles as actual pixels in that turn, newly referenced prior pixels, prior-turn evidence only, or absent. The scorer can use those facts without relying on the model's description of what it saw. Use --qualification to apply the same reader to the closed zero-model App probes.
