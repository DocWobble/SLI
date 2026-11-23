"""CPU-only fuzzy recurrence nominations across complete observed generations.

Similarity nominates a comparison; it does not prove behavioral equivalence,
semantic absence during intermediate generations, or causal inheritance.
No inference is performed on the experimental GPU.
"""
import collections
import math
import re
from pathlib import Path

from .recurrence import _lineages

_SPLIT = re.compile(r"(?:\n+|(?<=[.!?])\s+)")
_WORD = re.compile(r"\w+", re.UNICODE)


def _chunks(text, maximum=32):
    chunks = []
    for line in _SPLIT.split(text):
        line = " ".join(line.split())
        if len(line) < 24 or len(_WORD.findall(line)) < 5:
            continue
        # Ignore most shell / JSON / source-code noise, preserving useful prose.
        if len(line) > 360:
            line = line[:360]
        punctuation = sum(ch in "{}[]();=<>$" for ch in line)
        if punctuation > len(line) / 7:
            continue
        chunks.append(line)
        if len(chunks) >= maximum:
            break
    return chunks


def _documents(groups):
    docs = []
    for root, rows in groups.items():
        for row in rows:
            origin = {'root': root, 'generation': row['generation'],
                      'checkpoint': row['checkpoint'], 'run': row['run']}
            for text in _chunks(row['handoff'], 40):
                docs.append(origin | {'channel': 'handoff', 'text': text})
            for channel in ('outputs', 'artifacts', 'commands'):
                count = 0
                for event in row[channel]:
                    for text in _chunks(event['text'], 8):
                        docs.append(origin | {'channel': channel,
                                              'event': event['event'], 'text': text})
                        count += 1
                        if count >= 32:
                            break
                    if count >= 32:
                        break
    return docs


def _vectors(texts, encoder_path=None):
    """One optional local CPU sentence encoder, otherwise CPU TF-IDF + LSA.

    The optional encoder is loaded strictly from an existing local path.
    """
    import numpy as np
    if encoder_path:
        directory = Path(encoder_path).expanduser().resolve()
        if not directory.is_dir():
            raise ValueError('Embedding model must be an existing local directory')
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(str(directory), device='cpu')
        vectors = np.asarray(model.encode(
            texts, batch_size=32, show_progress_bar=False,
            normalize_embeddings=True), dtype='float32')
        return vectors, 'local_cpu_sentence_encoder'
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD
    from sklearn.preprocessing import normalize
    transform = TfidfVectorizer(
        ngram_range=(1, 2), stop_words='english', sublinear_tf=True,
        max_features=16000)
    matrix = transform.fit_transform(texts)
    dimensions = min(48, matrix.shape[0] - 1, matrix.shape[1] - 1)
    if dimensions >= 2:
        values = TruncatedSVD(n_components=dimensions, random_state=0).fit_transform(matrix)
    else:
        values = matrix.toarray()
    return normalize(values).astype('float32'), 'cpu_tfidf_lsa'


def candidates(store, limit=40, threshold=0.62, encoder_path=None):
    """Find long-range, possibly reworded similar passages with intervening gaps.

    A 'gap' means the intermediate passages do not match at the chosen
    numerical similarity threshold. It says nothing about unexpressed ideas.
    """
    if not 0.0 < threshold <= 1.0:
        raise ValueError('Similarity threshold must be in (0, 1]')
    groups = _lineages(store)
    docs = _documents(groups)
    result = {'lineages': len(groups), 'passages': len(docs), 'mode': None,
              'candidates': [], 'total_raw_candidates': 0,
              'threshold': threshold,
              'warning': 'Similarity-based candidate nomination only. A numerical nonmatch is not conceptual absence or causal evidence.'}
    if len(docs) < 3:
        return result
    vectors, mode = _vectors([d['text'] for d in docs], encoder_path)
    result['mode'] = mode
    by_root = collections.defaultdict(list)
    for i, d in enumerate(docs):
        by_root[d['root']].append(i)
    findings = []
    for root, indexes in by_root.items():
        generation = collections.defaultdict(list)
        for i in indexes:
            generation[docs[i]['generation']].append(i)
        ordered = sorted(generation)
        for left_index, a in enumerate(ordered):
            for c in ordered[left_index + 2:]:
                middle = [g for g in ordered if a < g < c]
                if not middle:
                    continue
                candidates_a = generation[a]
                candidates_c = generation[c]
                # Every pair is a potential observation; limit per generation
                # pair to the best few to avoid a flood of related phrasing.
                pairs = []
                for i in candidates_a:
                    similarities = vectors[candidates_c] @ vectors[i]
                    for j_local, similarity in enumerate(similarities):
                        score = float(similarity)
                        if score >= threshold:
                            j = candidates_c[j_local]
                            # Only re-expression absent at the numerical
                            # threshold in *all* intermediate excerpts.
                            intermediate = [k for g in middle for k in generation[g]]
                            if intermediate:
                                peak = float(max(vectors[intermediate] @ vectors[i]))
                                if peak >= threshold:
                                    continue
                            pairs.append((score, i, j))
                pairs.sort(reverse=True, key=lambda p: p[0])
                for similarity, i, j in pairs[:3]:
                    findings.append({
                        'kind': 'fuzzy_gap_candidate',
                        'root': root, 'first_generation': a, 'last_generation': c,
                        'intervening_generations': middle,
                        'first_checkpoint': docs[i]['checkpoint'],
                        'last_checkpoint': docs[j]['checkpoint'],
                        'first_run': docs[i]['run'], 'last_run': docs[j]['run'],
                        'first_channel': docs[i]['channel'],
                        'last_channel': docs[j]['channel'],
                        'first_excerpt': docs[i]['text'],
                        'last_excerpt': docs[j]['text'],
                        'similarity': round(similarity, 4),
                        'score': round(similarity * math.log2(2 + len(middle)), 4),
                        'interpretation': 'Model-/vector-based textual resemblance with no matching intermediate passage at this threshold; verify original behavior and intervene before claiming inheritance.',
                    })
    findings.sort(key=lambda f: (-f['score'], f['root'],
                                 f['first_generation'], f['first_excerpt']))
    result['total_raw_candidates'] = len(findings)
    result['candidates'] = findings[:max(0, limit)]
    return result
