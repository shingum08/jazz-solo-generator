#!/usr/bin/env python3
"""POP909(구조 분석판, MIT) → 대중가요 생성 통계(pop_stats.json).
원곡 멜로디는 담지 않는다. 형식 라벨 열, 코드 전이, 마디 리듬 어휘, 음높이 분포, 반복 통계만 남긴다.
입력: hierarchical-structure-analysis/POP909/<id>/{melody,finalized_chord,analyzed_key,tempo,human_label1}.txt
위치 단위: 16분음표(마디=16), 4/4 가정."""
import os, re, json, sys, collections, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.exit('사용: python3 tools/analyze_pop.py <hierarchical-structure-analysis/POP909 폴더>')
ROOT = sys.argv[1]
OUT = os.path.join(HERE, 'data', 'pop_stats.json')            # 사람이 읽는 통계
OUT_JS = os.path.join(HERE, '..', 'engine', 'pop_stats.js')    # 엔진 주입용(손으로 고치지 말 것)
PC = {'C':0,'C#':1,'Db':1,'D':2,'D#':3,'Eb':3,'E':4,'Fb':4,'E#':5,'F':5,'F#':6,'Gb':6,'G':7,'G#':8,'Ab':8,'A':9,'A#':10,'Bb':10,'B':11,'Cb':11,'B#':0}
QUAL = {'maj':'M','min':'m','min7':'m7','sus2':'sus2','sus4':'sus4','maj7':'M7','7':'7','sus4(b7)':'7sus4','dim':'dim','maj6':'6',
        'hdim7':'m7b5','aug':'aug','maj(9)':'add9','min9':'m9','maj9':'M9','min6':'m6','dim7':'dim7','min(9)':'madd9','9':'9','min11':'m11','11':'11','13':'13','minmaj7':'mM7'}
BASS = {'3':4,'b3':3,'5':7,'7':11,'b7':10,'2':2,'4':5,'6':9,'b6':8,'9':2}

def parse_label(s):
    out = []
    for m in re.finditer(r'([A-Za-z])(\d+)', s.strip()): out.append((m.group(1), int(m.group(2))))
    return out

def chord_token(name, key_pc):
    if name.startswith('N'): return None
    root, q = name.split(':', 1)
    bass = None
    if '/' in q: q, b = q.split('/', 1); bass = BASS.get(b)
    qq = QUAL.get(q)
    if qq is None: qq = 'M' if q.startswith('maj') else ('m' if q.startswith('min') else 'M')
    deg = (PC[root] - key_pc) % 12
    return {'deg': deg, 'q': qq, 'bass': bass}

def tok_str(c):
    return f"{c['deg']}:{c['q']}" + (f"/{c['bass']}" if c['bass'] is not None else '')

songs = []
for sid in sorted(os.listdir(ROOT)):
    d = os.path.join(ROOT, sid)
    if not os.path.isdir(d): continue
    try:
        key = open(os.path.join(d, 'analyzed_key.txt')).read().strip()
        kr, km = key.split(':')
        lab = parse_label(open(os.path.join(d, 'human_label1.txt')).read())
        tempo = int(open(os.path.join(d, 'tempo.txt')).read().strip())
    except Exception:
        continue
    kpc = PC[kr]
    ref = kpc if km == 'maj' else (kpc + 3) % 12   # 단조는 나란한조 장조 기준으로 맞춘다(으뜸화음 = 6도 m)
    mel = []; pos = 0
    for line in open(os.path.join(d, 'melody.txt')):
        p = line.split()
        if len(p) < 2: continue
        n, du = int(p[0]), int(p[1])
        if n > 0: mel.append({'t': pos, 'd': du, 'p': n - ref})   # 조 기준 상대 음높이(0 = 장조 으뜸음, C4 기준 아님)
        pos += du
    ch = []; cpos = 0
    for line in open(os.path.join(d, 'finalized_chord.txt')):
        m = re.match(r'(\S+)\s+\[[^\]]*\]\s+(-?\d+)\s+(\d+)', line)
        if not m: continue
        dur = int(m.group(3)) * 4   # 박 → 16분
        c = chord_token(m.group(1), ref)
        ch.append({'t': cpos, 'd': dur, 'c': c}); cpos += dur
    songs.append({'id': sid, 'mode': km, 'tempo': tempo, 'lab': lab, 'mel': mel, 'ch': ch, 'len': max(pos, cpos)})

print('songs', len(songs))
S = {'source': 'POP909 (Music X Lab, MIT) + hierarchical structure labels (Dai et al., MIT). 통계만 수록, 원곡 음표열 없음.', 'n_songs': len(songs)}

# ── 템포·조성
S['tempo'] = {'q': [st.quantiles([s['tempo'] for s in songs], n=4)[i] for i in range(3)], 'minor_share': sum(s['mode'] == 'min' for s in songs) / len(songs)}

# ── 형식: 라벨 → 구간
ROLE = lambda L: 'intro' if L == 'i' else 'outro' if L == 'o' else ('inst' if L.islower() else 'mel')
form_seqs = collections.Counter(); phrase_bars = collections.Counter(); letter_bars = collections.defaultdict(collections.Counter)
sections_all = []
for s in songs:
    bar = 0; secs = []
    for L, n in s['lab']:
        secs.append({'L': L, 'b0': bar, 'n': n, 'role': ROLE(L)}); bar += n
    s['secs'] = secs; s['bars'] = bar
    mel_letters = ''.join(x['L'] for x in secs if x['role'] == 'mel')
    form_seqs[''.join(x['L'] + str(x['n']) for x in secs)] += 1
    for x in secs:
        if x['role'] == 'mel': phrase_bars[x['n']] += 1; letter_bars[x['L']][x['n']] += 1
S['phrase_bars'] = dict(phrase_bars.most_common(12))
# 형식 템플릿: 섹션 역할 열 (멜로디 문자 + 길이, 간주/인트로/아웃트로 포함) — 상위 80개
S['form_templates'] = [[t, c] for t, c in form_seqs.most_common(400) if 6 <= len(re.findall(r'[A-Za-z]', t)) <= 24][:120]

# 어느 문자가 후렴인가: 곡 안에서 평균 음높이가 가장 높은 멜로디 문자 = 후렴 후보
def mel_in(s, b0, n):
    a, b = b0 * 16, (b0 + n) * 16
    return [m for m in s['mel'] if a <= m['t'] < b]
chorus_letter = collections.Counter(); reg_diff = []
for s in songs:
    by = collections.defaultdict(list)
    for x in s['secs']:
        if x['role'] == 'mel': by[x['L']] += [m['p'] for m in mel_in(s, x['b0'], x['n'])]
    if len(by) >= 2:
        avg = {L: st.mean(v) for L, v in by.items() if len(v) > 8}
        if len(avg) >= 2:
            hi = max(avg, key=avg.get); chorus_letter[hi] += 1
            if 'A' in avg and 'B' in avg: reg_diff.append(avg['B'] - avg['A'])
S['chorus_letter'] = dict(chorus_letter.most_common(5))
S['register_B_minus_A'] = {'median': st.median(reg_diff), 'q': st.quantiles(reg_diff, n=4)}

# ── 화성
big = collections.Counter(); uni = collections.Counter(); dur = collections.Counter()
start_by_letter = collections.defaultdict(collections.Counter)
prog4 = collections.defaultdict(collections.Counter)   # 섹션 첫 4마디의 마디별 첫 코드 열
for s in songs:
    prev = None
    for c in s['ch']:
        if c['c'] is None: prev = None; continue
        t = tok_str(c['c']); dur[c['d']] += 1; uni[t] += 1
        if prev is not None and prev != t: big[(prev, t)] += 1
        prev = t
    def chord_at(pos):
        for c in s['ch']:
            if c['t'] <= pos < c['t'] + c['d']: return c['c']
        return None
    for x in s['secs']:
        if x['role'] != 'mel': continue
        seq = []
        for b in range(min(x['n'], 8)):
            for half in (0, 8):
                c = chord_at((x['b0'] + b) * 16 + half); seq.append(tok_str(c) if c else 'N')
        if 'N' in seq: continue
        start_by_letter[x['L']][seq[0]] += 1
        prog4[x['L']][' '.join(seq)] += 1
S['chord_unigram'] = dict(uni.most_common(60))
S['chord_bigram'] = [[a, b, n] for (a, b), n in big.most_common(600) if n >= 3]
S['chord_dur16'] = dict(dur.most_common(10))
S['section_start_chord'] = {L: dict(c.most_common(8)) for L, c in start_by_letter.items() if L in 'ABC'}
S['section_progressions'] = {L: [[p, n] for p, n in c.most_common(60)] for L, c in prog4.items() if L in 'ABC'}

# ── 멜로디: 마디 리듬 어휘, 밀도, 픽업, 음높이
bar_rhy = collections.defaultdict(collections.Counter)
npb = collections.defaultdict(list); pickup = collections.Counter(); ph_first = collections.Counter()
ivs = collections.Counter(); deg_strong = collections.Counter(); deg_weak = collections.Counter(); final_deg = collections.Counter()
ct_strong = [0, 0]; rest_share = []; ranges = []
tempo_cls = lambda T: 'slow' if T < 80 else ('mid' if T < 110 else 'fast')
for s in songs:
    tc = tempo_cls(s['tempo'])
    def chord_at(pos):
        for c in s['ch']:
            if c['t'] <= pos < c['t'] + c['d']: return c['c']
        return None
    ps = [m['p'] for m in s['mel']]
    if ps: ranges.append(max(ps) - min(ps))
    for x in s['secs']:
        if x['role'] != 'mel': continue
        a, b = x['b0'] * 16, (x['b0'] + x['n']) * 16
        notes = [m for m in s['mel'] if a - 4 <= m['t'] < b]
        if not notes: continue
        first = notes[0]['t'] - a
        ph_first[max(-4, min(8, first))] += 1
        role = 'B' if x['L'] == 'B' else ('A' if x['L'] == 'A' else 'C')
        on = sum(min(m['d'], b - m['t']) for m in notes if m['t'] >= a)
        rest_share.append(1 - on / (b - a))
        for k in range(x['n']):
            ba = a + k * 16
            bn = [m for m in notes if ba <= m['t'] < ba + 16]
            npb[(role, tc)].append(len(bn))
            pat = tuple((m['t'] - ba, min(m['d'], ba + 16 - m['t'])) for m in bn)
            bar_rhy[(role, tc)][pat] += 1
        for i, m in enumerate(notes):
            if m['t'] < a: continue
            rel = m['p'] % 12
            strong = (m['t'] - a) % 8 == 0
            c = chord_at(m['t'])
            if strong:
                deg_strong[rel] += 1
                if c: ct_strong[1] += 1; ct_strong[0] += int((rel - c['deg']) % 12 in {'M':[0,4,7],'m':[0,3,7],'7':[0,4,7,10],'M7':[0,4,7,11],'m7':[0,3,7,10],'sus2':[0,2,7],'sus4':[0,5,7],'7sus4':[0,5,7,10],'6':[0,4,7,9],'add9':[0,4,7,2],'dim':[0,3,6],'aug':[0,4,8],'m7b5':[0,3,6,10],'m9':[0,3,7,10,2],'M9':[0,4,7,11,2]}.get(c['q'], [0,4,7]))
            else: deg_weak[rel] += 1
            if i > 0 and notes[i-1]['t'] >= a and m['t'] - (notes[i-1]['t'] + notes[i-1]['d']) < 4:
                ivs[max(-12, min(12, m['p'] - notes[i-1]['p']))] += 1
        inside = [m for m in notes if m['t'] >= a]
        if inside: final_deg[inside[-1]['p'] % 12] += 1
S['notes_per_bar'] = {f'{r}_{t}': round(st.mean(v), 2) for (r, t), v in npb.items() if len(v) > 50}
S['bar_rhythms'] = {f'{r}_{t}': [[list(map(list, p)), n] for p, n in c.most_common(120) if p] for (r, t), c in bar_rhy.items()}
S['phrase_first_onset16'] = dict(sorted(ph_first.items()))
S['interval'] = {str(k): v for k, v in sorted(ivs.items())}
S['degree_strong'] = {str(k): v for k, v in sorted(deg_strong.items())}
S['degree_weak'] = {str(k): v for k, v in sorted(deg_weak.items())}
S['phrase_final_degree'] = {str(k): v for k, v in final_deg.most_common()}
S['chordtone_strong'] = ct_strong[0] / max(1, ct_strong[1])
S['rest_share_in_phrase'] = st.median(rest_share)
S['range_semitones'] = {'median': st.median(ranges), 'q': st.quantiles(ranges, n=4)}

# ── 반복: 같은 문자 구간끼리 마디 단위 일치율, 구간 안 2마디 반복
def bar_sig(s, b, pitch=True):
    a = b * 16
    return tuple((m['t'] - a, m['d'], m['p'] if pitch else 0) for m in s['mel'] if a <= m['t'] < a + 16)
same_exact = []; same_rhythm = []; inner_rhy = []; inner_exact = []; last_bar_diff = []
for s in songs:
    first = {}
    for x in s['secs']:
        if x['role'] != 'mel': continue
        if x['L'] in first and first[x['L']]['n'] == x['n']:
            f = first[x['L']]
            ex = [bar_sig(s, f['b0'] + k) == bar_sig(s, x['b0'] + k) for k in range(x['n'])]
            rh = [bar_sig(s, f['b0'] + k, False) == bar_sig(s, x['b0'] + k, False) for k in range(x['n'])]
            same_exact.append(sum(ex) / x['n']); same_rhythm.append(sum(rh) / x['n'])
            last_bar_diff.append(int(not ex[-1]))
        else: first.setdefault(x['L'], x)
        for k in range(2, x['n']):
            r1, r0 = bar_sig(s, x['b0'] + k, False), bar_sig(s, x['b0'] + k - 2, False)
            if r1: inner_rhy.append(int(r1 == r0)); inner_exact.append(int(bar_sig(s, x['b0'] + k) == bar_sig(s, x['b0'] + k - 2)))
S['repeat'] = {
    'same_letter_bar_exact': st.mean(same_exact), 'same_letter_bar_rhythm': st.mean(same_rhythm),
    'same_letter_last_bar_changed': st.mean(last_bar_diff),
    'bar_vs_2_before_rhythm': st.mean(inner_rhy), 'bar_vs_2_before_exact': st.mean(inner_exact)}
# ── 정점: 곡 최고음 첫 위치, 그 문자
pk_pos = []; pk_letter = collections.Counter(); pk_count = []
for s in songs:
    if not s['mel']: continue
    top = max(m['p'] for m in s['mel']); f = min(m['t'] for m in s['mel'] if m['p'] == top)
    pk_pos.append(f / max(1, s['len']))
    for x in s['secs']:
        if x['b0'] * 16 <= f < (x['b0'] + x['n']) * 16: pk_letter[x['L']] += 1
    pk_count.append(sum(1 for x in s['secs'] if x['role'] == 'mel' and any(m['p'] >= top - 1 for m in mel_in(s, x['b0'], x['n']))))
S['peak'] = {'first_pos_q': st.quantiles(pk_pos, n=4), 'letter': dict(pk_letter.most_common(6)), 'sections_touching_top_median': st.median(pk_count)}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
json.dump(S, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
with open(OUT_JS, 'w', encoding='utf-8') as f:
    f.write('/* 생성 파일 — tools/analyze_pop.py 산출물. 손으로 고치지 말 것. 출처: POP909·구조 라벨(MIT), 통계만 수록 */\n')
    f.write('var POP_STATS=' + json.dumps(S, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + ';\n')
for k in ['tempo', 'phrase_bars', 'chorus_letter', 'register_B_minus_A', 'chord_dur16', 'notes_per_bar', 'phrase_first_onset16', 'phrase_final_degree', 'chordtone_strong', 'rest_share_in_phrase', 'range_semitones', 'repeat', 'peak']:
    print(k, json.dumps(S[k], ensure_ascii=False)[:300])
print('unigram', list(S['chord_unigram'].items())[:16])
print('A start', S['section_start_chord'].get('A')); print('B start', S['section_start_chord'].get('B'))
print('B prog top', S['section_progressions']['B'][:5])
print('form top', S['form_templates'][:8])
for k in ['A_mid', 'B_mid', 'A_slow']: print(k, S['bar_rhythms'].get(k, [])[:4])
