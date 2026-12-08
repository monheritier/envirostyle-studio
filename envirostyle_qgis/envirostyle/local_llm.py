"""Explicitly opt-in local Ollama tagger; never an authority on legal compliance.

Uses only loopback 127.0.0.1. The model is NOT bundled, started or installed.
The HTTP transport is injected (``post``): inside QGIS it is qgis_http.post_json,
which goes through QGIS' network stack. This module opens no sockets itself.
Only user-entered text is submitted. The output is validated against the
non-generative semantic dictionary; uncertainty falls back safely.
"""
from __future__ import annotations
import json
from .semantic import interpret_prompt

_VALID = ('water','parks','open_space','base_buildings','residential',
          'industrial','rail_infrastructure','commercial','site','unknown')


def tag_with_local_ollama(prompt: str, *, model='llama3.2:3b', timeout=8, post=None):
    if not prompt or len(prompt) > 400:
        raise ValueError('Only a short, explicit user prompt is allowed.')
    if not model or len(model) > 70 or not all(c.isalnum() or c in '.-:_/' for c in model):
        raise ValueError('Invalid local model name.')
    schema = {'type':'object','properties':{
      'role':{'type':'string','enum':list(_VALID)},
      'reason':{'type':'string'}}, 'required':['role','reason'],'additionalProperties':False}
    if post is None:
        raise RuntimeError('No HTTP transport: call through the QGIS plugin.')
    payload = post('http://127.0.0.1:11434/api/generate', {'model':model,'stream':False,'format':schema,
        'prompt':('Classify this cartographic description into one GIS role. '
        'Respond only JSON. Do NOT invent data, numerical thresholds, or legal compliance. '
        'Role unknown if uncertain. Description: ' + prompt)}, timeout)
    answer = json.loads(payload.get('response','{}'))
    role = answer.get('role','unknown')
    if role not in _VALID:
        role = 'unknown'
    reason = str(answer.get('reason',''))[:240]
    fallback = interpret_prompt(prompt) if role == 'unknown' else None
    return {'role': role if role != 'unknown' else fallback['role'],
            'reason': reason, 'provider':'ollama_local_opt_in', 'status':'suggestion_only',
            'not_a_validator':True}
