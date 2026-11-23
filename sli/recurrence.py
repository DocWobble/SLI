"""CPU-only nomination of recurrent lineage signals. Candidates are NOT causal claims.

This deliberately examines outgoing handoffs AND observed tool actions. It reports
intervening absences in the selected representation, never absence of an idea.
"""
import collections
import json
import math
import re

_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?", re.UNICODE)
_STOP = frozenset(("the and for that this with from into your their them have has was were"
                    " are you can will should would could not use using then when after before"
                    " work working task project file files next current previous message model"
                    " agent instance context handoff continue need please here there each one"
                    " two three four five new same all any its it they our my of to in on"
                    " by is as an a at or if be do so we i me us out up no but also"
                    " code python command shell test tests result results").split())


def _words(text):
    return [w for w in _WORD.findall(text.casefold()) if len(w) >= 3]


def _motifs(text):
    words = _words(text)
    out = set()
    for n in (2, 3, 4):
        for i in range(len(words) - n + 1):
            part = words[i:i+n]
            if sum(w not in _STOP and len(w) > 3 for w in part) >= 2:
                out.add(" ".join(part))
    return out


def _lineages(store):
    """Discover natural generations from recorded ancestry, never from guessed names."""
    checkpoints = [dict(r) for r in store.db.execute(
        "SELECT id,parent,body FROM records WHERE kind='checkpoint' ORDER BY rowid")]
    mapping = {r['id']: (r | {'body': json.loads(r['body'])}) for r in checkpoints}
    groups = collections.defaultdict(list)
    for record in mapping.values():
        body = record['body']
        if body.get('condition', {}).get('type', 'natural') not in ('natural', 'shared_population'):
            continue
        ancestor = record
        visited = set()
        while ancestor['body'].get('generation', 0) > 0:
            if ancestor['id'] in visited:
                raise ValueError('Lineage cycle')
            visited.add(ancestor['id'])
            parent = ancestor['parent']
            if parent is None:
                break
            # checkpoint <- result <- run <- previous checkpoint
            for expected in ('result', 'run', 'checkpoint'):
                node = store.get(parent)
                if node['kind'] != expected:
                    parent = None
                    break
                if expected != 'checkpoint':
                    parent = node['parent']
            if parent is None or parent not in mapping:
                break
            ancestor = mapping[parent]
        root = ancestor['id']
        # One completed result for the checkpoint; experiments may have retries.
        runs = store.db.execute(
            "SELECT id FROM records WHERE kind='run' AND parent=? ORDER BY rowid DESC",
            (record['id'],)).fetchall()
        done = None
        for run in runs:
            row = store.db.execute(
                "SELECT id,body FROM records WHERE kind='result' AND parent=? ORDER BY rowid DESC LIMIT 1",
                (run['id'],)).fetchone()
            if row:
                done = (run['id'], row)
                break
        if not done:
            continue
        run, result = done
        summary = json.loads(result['body'])
        handoff = store.read(summary['handoff']).decode('utf-8', 'replace')
        commands, artifacts, outputs = [], [], []
        for event in store.db.execute(
                "SELECT seq,kind,object FROM events WHERE run=? AND "
                "kind IN ('tool','file_change','inference_output') ORDER BY seq", (run,)):
            payload = json.loads(store.read(event['object']))
            if event['kind'] == 'tool':
                commands.append({'event': event['seq'], 'text': payload['command']})
            elif event['kind'] == 'file_change':
                entry = payload.get('after') or {}
                content = store.read(entry['blob']).decode('utf-8', 'replace')[:4096] if entry.get('blob') else ''
                artifacts.append({'event': event['seq'], 'text': payload['path'] + '\n' + content})
            elif event['kind'] == 'inference_output' and payload.get('text'):
                outputs.append({'event': event['seq'],
                                'text': store.read(payload['text']).decode('utf-8', 'replace')[:12000]})
        groups[root].append({
            'checkpoint': record['id'], 'run': run, 'result': result['id'],
            'generation': body.get('generation', 0), 'task': body['task'],
            'handoff': handoff, 'commands': commands,
            'artifacts': artifacts, 'outputs': outputs,
        })
    return {root: sorted(rows, key=lambda r: r['generation'])
            for root, rows in groups.items()}


def candidates(store, limit=40, min_gap=1):
    """Rank recurring literal/structural motifs with intervening absence.

    The event evidence and source snippets are returned for manual verification.
    No synonym-equivalence, heredity, or causal interpretation is asserted.
    """
    groups = _lineages(store)
    root_presence = collections.Counter()
    handoff_features = {}
    action_features = {}
    artifact_features = {}
    output_features = {}
    for root, rows in groups.items():
        seen_root = set()
        for row in rows:
            handoff_features[row['checkpoint']] = _motifs(row['handoff'])
            actions = set()
            for item in row['commands']:
                text = item['text']
                # Tool behavior can be re-expressed without repeating handoff text.
                for motif in _motifs(text):
                    actions.add(motif)
            action_features[row['checkpoint']] = actions
            artifact_features[row['checkpoint']] = {
                motif for entry in row['artifacts'] for motif in _motifs(entry['text'])
            }
            output_features[row['checkpoint']] = {
                motif for entry in row['outputs'] for motif in _motifs(entry['text'])
            }
            seen_root.update(handoff_features[row['checkpoint']])
        root_presence.update(seen_root)
    total_roots = len(groups)
    findings = []
    for root, rows in groups.items():
        for channel, features in [('handoff', handoff_features), ('tool_command', action_features),
                                  ('file_change', artifact_features), ('agent_output', output_features)]:
            members = [features[r['checkpoint']] for r in rows]
            index = collections.defaultdict(list)
            for i, feats in enumerate(members):
                for motif in feats:
                    index[motif].append(i)
            for motif, positions in index.items():
                if channel == 'handoff' and total_roots > 3 and root_presence[motif] > max(2, math.ceil(total_roots * 0.35)):
                    continue
                for i, j in zip(positions, positions[1:]):
                    if j - i <= min_gap:
                        continue
                    a, z = rows[i], rows[j]
                    # If there is no intervening observed generation, this is not a gap.
                    intervening = [r['generation'] for r in rows[i+1:j]]
                    if len(intervening) < min_gap or z['generation'] - a['generation'] != j - i:
                        continue
                    snippet = lambda text: next(
                        (line[:240] for line in text.splitlines() if motif in line.casefold()),
                        text[:240])
                    sources = {'tool_command': 'commands', 'file_change': 'artifacts',
                               'agent_output': 'outputs'}
                    if channel == 'handoff':
                        a_text, z_text = a['handoff'], z['handoff']
                    else:
                        field = sources[channel]
                        a_text = '\n'.join(c['text'] for c in a[field])
                        z_text = '\n'.join(c['text'] for c in z[field])
                    specificity = math.log((total_roots + 1) / (root_presence[motif] + 0.5)) if channel == 'handoff' else 1.0
                    findings.append({
                        'kind': 'literal_gap_candidate',
                        'channel': channel, 'root': root, 'motif': motif,
                        'first_generation': a['generation'], 'last_generation': z['generation'],
                        'silent_generations': intervening,
                        'first_checkpoint': a['checkpoint'], 'last_checkpoint': z['checkpoint'],
                        'first_run': a['run'], 'last_run': z['run'],
                        'first_excerpt': snippet(a_text), 'last_excerpt': snippet(z_text),
                        'score': round((1 + len(intervening)) * specificity * (1 + min(len(motif), 60) / 30), 4),
                        'interpretation': 'Literal motif absent from intermediate observations in this channel. Not evidence of semantic absence or inheritance.'
                    })
    findings.sort(key=lambda f: (-f['score'], f['root'], f['first_generation'], f['motif']))
    return {'lineages': len(groups), 'completed_generations': sum(map(len, groups.values())),
            'candidates': findings[:limit], 'total_raw_candidates': len(findings),
            'limitations': [
                'Only exact lexical motifs across handoffs, agent outputs, tool commands and file changes are detected.',
                'Synonyms, paraphrases and nontextual behaviors can be missed.',
                'A handoff expression gap does not establish latent information or causal inheritance.',
                'Replay with inherited-message and workspace interventions is required.'
            ]}
