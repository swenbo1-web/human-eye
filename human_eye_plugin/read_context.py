"""Process-local read state, independent of action journals and permissions."""
from collections import OrderedDict
import copy
import json
import threading

from .scene_cache import SpatialSceneCache


def capture_key(capture):
    value = capture.get('capture_state') if isinstance(capture, dict) else None
    if (type(value) is not dict or type(value.get('instance_id')) is not str
            or type(value.get('epoch')) is not int or type(value.get('revision')) is not int
            or type(value.get('selection_key')) is not str):
        return None
    return tuple(value[key] for key in ('instance_id', 'epoch', 'revision', 'selection_key'))


def query_key(query):
    return json.dumps(query, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


class ReadContext:
    """Eight recent selections per generation, sixteen results per selection."""
    def __init__(self):
        self.lock = threading.RLock()
        self.scene_cache = SpatialSceneCache(max_bytes=2 * 1024 * 1024)
        self.reset()

    def reset(self, *, clear_measurements=False):
        if clear_measurements:
            self.scene_cache = SpatialSceneCache(max_bytes=2 * 1024 * 1024)
        self._capture = None
        self._generation = None
        self._selections = OrderedDict()
        self._registered_frames = OrderedDict()
        self._normalized = None
        self._results = OrderedDict()
        self._surface_scan_key = None
        self._surface_scan_progress = {}
        self.scene_cache._bind_read_meshes(None, ())

    def activate(self, capture, entry, selection=None):
        token = capture_key(capture)
        generation = token[:3] if token is not None else object()
        if generation != self._generation:
            self.reset()
            self._generation = generation
        key = (entry, token, query_key(selection)) if token is not None else object()
        state = self._selections.get(key)
        if state is None:
            state = {'normalized': None, 'results': OrderedDict(), 'prepared': {}}
            self._selections[key] = state
        self._selections.move_to_end(key)
        if len(self._selections) > 8:
            self._selections.popitem(last=False)
        self._capture = key
        self._normalized, self._results = state['normalized'], state['results']
        self._versioned = token is not None
        self.scene_cache._bind_read_meshes(
            key if self._versioned and self._normalized is not None else None,
            self._normalized[1] if self._normalized is not None else ())

    def register_observation_frames(self, cards):
        for card in cards:
            if card.source.generation != self._generation:
                continue
            key = card.token['image_ref']
            self._registered_frames[key] = card
            self._registered_frames.move_to_end(key)
        while len(self._registered_frames) > 16:
            self._registered_frames.popitem(last=False)

    def expire_observation_frames(self):
        self._registered_frames.clear()

    def registered_observation_frame(self, token):
        card = self._registered_frames.get(token['image_ref'])
        return card if card is not None and card.token == token else None

    def normalized(self, normalize):
        if self._normalized is None:
            self._normalized = normalize()
            self._selections[self._capture]['normalized'] = self._normalized
            if self._versioned:
                self.scene_cache._bind_read_meshes(self._capture, self._normalized[1])
        return self._normalized

    def prepared(self, key, prepare):
        """Retain private read-only resources under the active capture selection."""
        resources = self._selections[self._capture]['prepared']
        if key in resources:
            return resources[key], True
        value = prepare()
        resources[key] = value
        return value, False

    def current_prepared(self, key):
        """Inspect an existing resource while the caller holds the read lock."""
        state = self._selections.get(self._capture)
        return None if state is None else state['prepared'].get(key)

    def retained_result(self, capture, entry, key):
        """Find a unique versioned result without changing the active selection or LRU."""
        token = capture_key(capture)
        if token is None or token[:3] != self._generation:
            return None
        matches = [state['results'][key] for selection, state in self._selections.items()
                   if isinstance(selection, tuple) and selection[:2] == (entry, token)
                   and key in state['results']]
        return matches[0] if len(matches) == 1 else None

    def surface_scan_progress(self, key):
        """Resume one current scan with summaries under the same private capture."""
        binding = (self._capture, key)
        if binding != self._surface_scan_key:
            # A complete cached scan needs its matching negative diagnostics.
            # Rebuild that one result after switching away from this progress.
            self._results.pop(key, None)
            self._surface_scan_progress = {}
            self._surface_scan_key = binding
        return self._surface_scan_progress

    def result(self, key, compute, *, cache_partial=True):
        cached = self._results.get(key)
        if cached is not None:
            if cache_partial or isinstance(cached, dict) and cached.get('status') == 'complete':
                self._results.move_to_end(key)
                return copy.deepcopy(cached), True
            self._results.pop(key)
        value = compute()
        # No request trace or caller mutation is retained. Exceptions never
        # populate this map. Existing entries retain their original status.
        # A resumable scan opts out of retaining incomplete terminal results.
        if cache_partial or isinstance(value, dict) and value.get('status') == 'complete':
            self._results[key] = value
            if len(self._results) > 16:
                self._results.popitem(last=False)
        return copy.deepcopy(value), False
