#!/usr/bin/env python3
"""한국·일본·중국 대중가요 자료 → 곡 스케치 생성 통계(pop_stats.json / engine/pop_stats.js).
원곡 음표열·코드열은 담지 않는다. 형식 열, 코드 전이, 섹션 진행 빈도, 마디 리듬 어휘, 음높이 분포, 반복 통계만 남긴다.

자료(코퍼스)별로 같은 스키마의 통계를 따로 만들고, 엔진이 참고 비중(기본 한국 > 일본 > 중국)으로 섞는다.
  kr  Chordonomicon(CC BY-NC 4.0) 중 Spotify 장르가 k-로 시작하거나 korean인 곡 — 코드 + 섹션 순서(박자 정보 없음)
  jp  RWC 팝 DB(CC BY-NC 4.0, 연구용으로 새로 작곡된 곡) 일본어 곡 — 멜로디·코드·구조 라벨
      + Chordonomicon 중 j-·japanese·anime 장르 곡 — 코드 + 섹션 순서
  cn  POP909 + 구조 라벨(MIT) — 멜로디·코드·구조 라벨
위치 단위: 16분음표(마디=16), 4/4 기준(2/4·3/4 마디는 16칸 마디의 앞부분에 놓는다).
음높이: 나란한조 장조 으뜸음 기준 상대값(단조는 6도 m이 으뜸화음).

사용: python3 tools/analyze_pop.py --pop909 <hierarchical-structure-analysis/POP909> \
        --rwc <rwc-annotations-archive> --rwc-meta <rwc-annotations/metadata.csv> --rwc-chords <rwc-annotations/01_annotations_preprocessed/chords/RWC-P> \
        --chordo <chordonomicon 일부 csv(id,chords,...,genres...)>"""
import os, re, csv, json, sys, bisect, argparse, collections, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'data', 'pop_stats.json')            # 사람이 읽는 통계
OUT_JS = os.path.join(HERE, '..', 'engine', 'pop_stats.js')    # 엔진 주입용(손으로 고치지 말 것)

PC = {'C':0,'C#':1,'Db':1,'D':2,'D#':3,'Eb':3,'E':4,'Fb':4,'E#':5,'F':5,'F#':6,'Gb':6,'G':7,'G#':8,'Ab':8,'A':9,'A#':10,'Bb':10,'B':11,'Cb':11,'B#':0}
QUAL = {'maj':'M','min':'m','min7':'m7','sus2':'sus2','sus4':'sus4','maj7':'M7','7':'7','sus4(b7)':'7sus4','dim':'dim','maj6':'6',
        'hdim7':'m7b5','aug':'aug','maj(9)':'add9','min9':'m9','maj9':'M9','min6':'m6','dim7':'dim7','min(9)':'madd9','9':'9','min11':'m11','11':'11','13':'13','minmaj7':'mM7',
        'maj(2)':'add9','min(2)':'madd9','7(13)':'7','7(b9)':'7','min(7)':'m7'}
BASS = {'3':4,'b3':3,'5':7,'7':11,'b7':10,'2':2,'4':5,'6':9,'b6':8,'9':2}
CT = {'M':[0,4,7],'m':[0,3,7],'7':[0,4,7,10],'M7':[0,4,7,11],'m7':[0,3,7,10],'sus2':[0,2,7],'sus4':[0,5,7],'7sus4':[0,5,7,10],'6':[0,4,7,9],'add9':[0,4,7,2],
      'madd9':[0,3,7,2],'dim':[0,3,6],'aug':[0,4,8],'m7b5':[0,3,6,10],'m9':[0,3,7,10,2],'M9':[0,4,7,11,2],'m6':[0,3,7,9],'9':[0,4,7,10,2],'dim7':[0,3,6,9],'mM7':[0,3,7,11]}

def harte_token(name, key_pc):
    """'Ab:min7/b3' 같은 Harte 표기 → 조 기준 토큰"""
    if name.startswith('N') or name.startswith('X') or ':' not in name: return None
    root, q = name.split(':', 1)
    bass = None
    if '/' in q: q, b = q.split('/', 1); bass = BASS.get(b)
    qq = QUAL.get(q)
    if qq is None:
        base = q.split('(')[0]
        qq = QUAL.get(base) or ('m' if base.startswith('min') else 'M')
    return {'deg': (PC[root] - key_pc) % 12, 'q': qq, 'bass': bass}

def tok_str(c):
    return f"{c['deg']}:{c['q']}" + (f"/{c['bass']}" if c['bass'] is not None else '')

# ═══════════ 역할 정하기 ═══════════
MELODIC = ('verse', 'pre', 'chorus', 'post', 'bridge', 'phrase')   # phrase = 구조 라벨 없는 리드시트의 8마디 창
def assign_roles(secs, base_role):
    """base_role(L) → intro·outro·inst·verse·chorus·post·bridge 또는 None(그 밖의 선율 구간).
    그 밖의 선율 구간은 앞을 보고 정한다: 가장 가까운 벌스·후렴 중 벌스가 앞에 있으면(또는 곡 처음이면) 프리코러스
    (일본 A멜로 → B멜로 → 사비, A → B멜로 → A → B멜로 → 사비), 후렴 뒤에 오면 브리지(2절 후렴 뒤 C멜로·브리지)."""
    roles = [base_role(s['L']) for s in secs]
    for i, s in enumerate(secs):
        r = roles[i]
        if r is None:
            r = 'pre'
            for j in range(i - 1, -1, -1):
                if roles[j] == 'verse': break
                if roles[j] in ('chorus', 'post'): r = 'bridge'; break
        s['role'] = r
    return secs

# ═══════════ 중국: POP909 ═══════════
def load_pop909(root):
    songs = []
    for sid in sorted(os.listdir(root)):
        d = os.path.join(root, sid)
        if not os.path.isdir(d): continue
        try:
            kr, km = open(os.path.join(d, 'analyzed_key.txt')).read().strip().split(':')
            lab = [(m.group(1), int(m.group(2))) for m in re.finditer(r'([A-Za-z])(\d+)', open(os.path.join(d, 'human_label1.txt')).read().strip())]
            tempo = int(open(os.path.join(d, 'tempo.txt')).read().strip())
        except Exception:
            continue
        kpc = PC[kr]; ref = kpc if km == 'maj' else (kpc + 3) % 12
        mel = []; pos = 0
        for line in open(os.path.join(d, 'melody.txt')):
            p = line.split()
            if len(p) < 2: continue
            n, du = int(p[0]), int(p[1])
            if n > 0: mel.append({'t': pos, 'd': du, 'p': n - ref})
            pos += du
        ch = []; cpos = 0
        for line in open(os.path.join(d, 'finalized_chord.txt')):
            m = re.match(r'(\S+)\s+\[[^\]]*\]\s+(-?\d+)\s+(\d+)', line)
            if not m: continue
            dur = int(m.group(3)) * 4
            ch.append({'t': cpos, 'd': dur, 'c': harte_token(m.group(1), ref)}); cpos += dur
        secs = []; bar = 0
        for L, n in lab: secs.append({'L': L, 'b0': bar, 'n': n}); bar += n
        assign_roles(secs, lambda L: 'intro' if L == 'i' else 'outro' if L == 'o' else 'inst' if L.islower() else 'verse' if L == 'A' else 'chorus' if L == 'B' else None)
        songs.append({'id': sid, 'mode': 'minor' if km == 'min' else 'major', 'tempo': tempo, 'secs': secs, 'mel': mel, 'ch': ch, 'len': max(pos, cpos)})
    return songs

# ═══════════ 일본: RWC 팝 DB ═══════════
KK_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
KK_MIN = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
def estimate_key(hist):
    """Krumhansl–Kessler 조성 추정 → (으뜸음, 'major'|'minor')"""
    def corr(a, b):
        ma, mb = sum(a) / 12, sum(b) / 12
        num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
        return num / den if den else 0
    best = None
    for t in range(12):
        for mode, prof in (('major', KK_MAJ), ('minor', KK_MIN)):
            c = corr([hist[(t + i) % 12] for i in range(12)], prof)
            if best is None or c > best[0]: best = (c, t, mode)
    return best[1], best[2]

def jp_letter(label):
    lab = label.strip().strip('"')
    if lab == 'intro': return 'i', 'intro'
    if lab == 'ending': return 'o', 'outro'
    if lab.startswith('bridge') or lab == 'nothing': return 'x', 'inst'   # AIST의 bridge = 간주
    if lab == 'post-chorus': return 'G', 'post'
    if lab == 'pre-chorus': return 'E', None
    m = re.match(r'(verse|chorus)\s*([A-D])?', lab)
    if not m: return None, None
    k = m.group(2) or 'A'
    if m.group(1) == 'verse': return {'A': 'A', 'B': 'C', 'C': 'D', 'D': 'D'}[k], ('verse' if k == 'A' else None)
    return {'A': 'B', 'B': 'F', 'C': 'H', 'D': 'H'}[k], 'chorus'

def load_rwc(archive, meta_csv, chord_dir):
    import mido
    meta = {r['RWCID']: r for r in csv.DictReader(open(meta_csv), delimiter=';')}
    songs = []; skipped = collections.Counter()
    for k in range(1, 101):
        rid = 'RWC_P%03d' % k
        if meta.get(rid, {}).get('SingingLanguage') != 'Japanese': skipped['언어'] += 1; continue
        f = os.path.join(archive, 'AIST_RWC-MDB-P-2001_MIDI_SYNC', 'RM-P%03d.SMF_SYNC.MID' % k)
        try: mf = mido.MidiFile(f, clip=True)
        except Exception: skipped['MIDI'] += 1; continue
        tpb = mf.ticks_per_beat; q16 = tpb // 4
        tempos, tss, notes = [], [], []
        mel_tr = None
        for ti, tr in enumerate(mf.tracks):
            a = 0; on = {}
            if mel_tr is None and tr.name.strip().upper().startswith('MELO'): mel_tr = ti
            for e in tr:
                a += e.time
                if e.type == 'set_tempo': tempos.append((a, e.tempo))
                elif e.type == 'time_signature': tss.append((a, e.numerator, e.denominator))
                elif e.type == 'note_on' and e.velocity > 0: on[(e.channel, e.note)] = a
                elif e.type in ('note_off', 'note_on'):
                    s0 = on.pop((e.channel, e.note), None)
                    if s0 is not None and a > s0: notes.append((ti, e.channel, e.note, s0, a))
        if mel_tr is None: skipped['멜로디 트랙 없음'] += 1; continue
        if any(den != 4 for _, _, den in tss): skipped['박자'] += 1; continue
        mel_raw = sorted([(s, e, n) for ti, ch, n, s, e in notes if ti == mel_tr])
        if not mel_raw: skipped['멜로디 없음'] += 1; continue
        if sum(min(s % q16, q16 - s % q16) <= q16 // 5 for s, _, _ in mel_raw) / len(mel_raw) < 0.85: skipped['셋잇단·셔플'] += 1; continue
        # 템포 지도: 틱 ↔ 초
        tempos = sorted(tempos) or [(0, 500000)]
        if tempos[0][0] > 0: tempos.insert(0, (0, 500000))
        segs = []; sec = 0.0
        for i, (t0, us) in enumerate(tempos):
            segs.append((t0, sec, us))
            if i + 1 < len(tempos): sec += (tempos[i + 1][0] - t0) * us / tpb / 1e6
        def sec2tick(s):
            i = max(0, bisect.bisect_right([x[1] for x in segs], s) - 1)
            t0, s0, us = segs[i]
            return t0 + (s - s0) * 1e6 / us * tpb
        # 마디 시작점
        end_tick = max(e for _, _, _, _, e in notes)
        tss = sorted(tss) or [(0, 4, 4)]
        if tss[0][0] > 0: tss.insert(0, (0, 4, 4))
        bars = []; t = 0; i = 0
        while t <= end_tick + tpb * 4:
            while i + 1 < len(tss) and tss[i + 1][0] <= t: i += 1
            bars.append(t); t += tss[i][1] * tpb * 4 // tss[i][2]
        def t16(tick):
            b = max(0, bisect.bisect_right(bars, tick) - 1)
            return b * 16 + min(15, round((tick - bars[b]) / q16))
        # 조성(드럼 제외 전 트랙, 길이 가중)
        hist = [0.0] * 12
        for ti, ch, n, s, e in notes:
            if ch != 9: hist[n % 12] += (e - s)
        tonic, mode = estimate_key(hist)
        ref = tonic if mode == 'major' else (tonic + 3) % 12
        mel = []
        for s, e, n in mel_raw:
            t = t16(s); d = max(1, round((e - s) / q16))
            if mel and mel[-1]['t'] == t: continue
            mel.append({'t': t, 'd': d, 'p': n - ref})
        # 구조 라벨(10ms 단위) → 가장 가까운 마디
        secs = []
        for line in open(os.path.join(archive, 'AIST_RWC-MDB-P-2001_CHORUS', 'RM-P%03d.CHORUS.TXT' % k)):
            p = line.rstrip('\n').split('\t')
            if len(p) < 3: continue
            L, base = jp_letter(p[2])
            if L is None: continue
            b0 = bisect.bisect_left(bars, sec2tick(int(p[0]) / 100)); b1 = bisect.bisect_left(bars, sec2tick(int(p[1]) / 100))
            def near(sx):
                tk = sec2tick(sx); j = max(0, bisect.bisect_right(bars, tk) - 1)
                return j + (1 if j + 1 < len(bars) and tk - bars[j] > (bars[j + 1] - bars[j]) / 2 else 0)
            b0, b1 = near(int(p[0]) / 100), near(int(p[1]) / 100)
            if b1 <= b0: continue
            if secs and secs[-1]['L'] == L and secs[-1]['b0'] + secs[-1]['n'] == b0 and L == 'x': secs[-1]['n'] += b1 - b0; continue
            secs.append({'L': L, 'b0': b0, 'n': b1 - b0, '_base': base})
        if len(secs) < 4: skipped['구조'] += 1; continue
        assign_roles(secs, lambda L, _m={s['L']: s['_base'] for s in secs}: _m.get(L))
        # 코드(초) → 16분
        ch = []
        for r in csv.reader(open(os.path.join(chord_dir, rid + '.csv')), delimiter=';'):
            if r[0] == 't_start': continue
            c = harte_token(r[2], ref)
            t = t16(sec2tick(float(r[0])))
            if ch and ch[-1]['t'] == t: ch[-1]['c'] = c; continue
            ch.append({'t': t, 'd': 0, 'c': c})
        for i in range(len(ch)): ch[i]['d'] = (ch[i + 1]['t'] if i + 1 < len(ch) else len(bars) * 16) - ch[i]['t']
        ch = [c for c in ch if c['d'] > 0]
        songs.append({'id': rid, 'mode': mode, 'tempo': int(float(meta[rid]['Tempo'] or 100)), 'secs': secs, 'mel': mel, 'ch': ch, 'len': len(bars) * 16})
    print('RWC 일본어 곡 사용', len(songs), '제외', dict(skipped), file=sys.stderr)
    return songs

# ═══════════ 한국·일본: Chordonomicon(박자 없는 코드 + 섹션 순서) ═══════════
CQ = [('maj911s', 'M9'), ('majs911s', 'M9'), ('augmaj9', 'aug'), ('augmaj7', 'aug'), ('maj7sus2', 'M7'), ('minmaj7', 'mM7'), ('minmaj9', 'mM7'),
      ('minadd13', 'm6'), ('minadd11', 'm'), ('minadd9', 'madd9'), ('min13', 'm9'), ('min11', 'm11'), ('min9', 'm9'), ('min7', 'm7'), ('min', 'm'),
      ('maj13', 'M9'), ('maj9', 'M9'), ('majs9', 'M9'), ('maj7', 'M7'), ('7sus4', '7sus4'), ('7sus2', '7'), ('7b9', '7'), ('dim7', 'dim7'), ('dim9', 'dim7'), ('dim', 'dim'),
      ('aug', 'aug'), ('add13', '6'), ('add11', 'M'), ('add9', 'add9'), ('sus4', 'sus4'), ('sus2', 'sus2'), ('no3d', 'M'), ('13b', '7'), ('13', '13'), ('11', '11'), ('9', '9'), ('7', '7'), ('', 'M')]
ROOT_RE = re.compile(r'^([A-G])(s(?!us)|b)?(.*)$')
def chordo_chord(s):
    m = ROOT_RE.match(s)
    if not m: return None
    pc = (PC[m.group(1)] + (1 if m.group(2) == 's' else -1 if m.group(2) == 'b' else 0)) % 12
    rest = m.group(3); bass = None
    if '/' in rest:
        rest, b = rest.split('/', 1); mb = ROOT_RE.match(b)
        if mb: bass = (PC[mb.group(1)] + (1 if mb.group(2) == 's' else -1 if mb.group(2) == 'b' else 0)) % 12
    for k, q in CQ:
        if rest == k: return pc, q, bass
    return pc, ('m' if rest.startswith('min') else 'M'), bass

DIATONIC = {0: 'M', 2: 'm', 4: 'm', 5: 'M', 7: 'M', 9: 'm'}
def chordo_key(chs):
    """장조 12개 중 다이어토닉 들어맞음이 가장 큰 조(나란한조 장조 기준) + 장·단조"""
    best = None
    for k in range(12):
        sc = 0
        for pc, q, _ in chs:
            deg = (pc - k) % 12; tri = 'm' if q in ('m', 'm7', 'm9', 'madd9', 'm6', 'm11', 'mM7') else ('dim' if q in ('dim', 'm7b5', 'dim7') else 'M')
            if DIATONIC.get(deg) == tri: sc += 1
            elif deg == 11 and tri == 'dim': sc += 0.7
            elif deg in DIATONIC: sc += 0.2
        f, l = (chs[0][0] - k) % 12, (chs[-1][0] - k) % 12
        sc += 0.8 * ((f in (0, 9)) + (l in (0, 9)))
        if best is None or sc > best[0]: best = (sc, k)
    k = best[1]
    f, l = (chs[0][0] - k) % 12, (chs[-1][0] - k) % 12
    minor = (f == 9 or l == 9) and not (f == 0 and l == 0) and (f == 9 or chs[0][1] != 'M')
    return k, ('minor' if minor else 'major'), best[0] / len(chs)

CHORDO_SEC = {'verse': ('A', 'verse'), 'chorus': ('B', 'chorus'), 'bridge': ('D', 'bridge'), 'intro': ('i', 'intro'), 'outro': ('o', 'outro'),
              'interlude': ('x', 'inst'), 'instrumental': ('x', 'inst'), 'solo': ('x', 'inst')}
def load_chordo(path, which):
    csv.field_size_limit(10 ** 9)
    out = []; n_all = 0
    for x in csv.DictReader(open(path)):
        tags = re.findall(r"'([^']+)'", x['genres'])
        isk = any(t.startswith('k-') or 'korean' in t for t in tags)
        isj = not isk and any(t.startswith('j-') or 'japanese' in t or 'anime' in t or 'vocaloid' in t for t in tags)
        if not ((which == 'kr' and isk) or (which == 'jp' and isj)): continue
        n_all += 1
        secs = []; cur = None
        for tok in x['chords'].split():
            m = re.match(r'<([a-z]+)_?\d*>', tok)
            if m:
                L, role = CHORDO_SEC.get(m.group(1), (None, None))
                cur = {'L': L, 'role': role, 'chs': []} if L else None
                if cur: secs.append(cur)
                continue
            c = chordo_chord(tok)
            if c and cur is not None: cur['chs'].append(c)
        all_ch = [c for s in secs for c in s['chs']]
        if len(all_ch) < 8 or not secs: continue
        k, mode, fit = chordo_key(all_ch)
        if fit < 0.75: continue   # 다이어토닉에 잘 안 맞는 곡(전조·오기 많은 표기)은 뺀다
        ref = k
        for s in secs:
            s['tok'] = [tok_str({'deg': (pc - ref) % 12, 'q': q, 'bass': (None if b is None else (b - pc) % 12)}) for pc, q, b in s['chs']]
            s['tok'] = [t for i, t in enumerate(s['tok']) if i == 0 or t != s['tok'][i - 1]]
        # 연속된 같은 섹션 표기 합치기
        merged = []
        for s in secs:
            if merged and merged[-1]['L'] == s['L']: merged[-1]['tok'] += s['tok']; continue
            merged.append(s)
        out.append({'id': x['id'], 'mode': mode, 'secs': merged})
    print(which, 'Chordonomicon 대상', n_all, '사용', len(out), file=sys.stderr)
    return out

# ═══════════ 퍼블릭 도메인: OpenEWLD 리드시트 ═══════════
H_KIND = {'major': 'M', 'minor': 'm', 'dominant-seventh': '7', 'major-seventh': 'M7', 'minor-seventh': 'm7', 'diminished': 'dim', 'diminished-seventh': 'dim7',
          'half-diminished-seventh': 'm7b5', 'augmented': 'aug', 'suspended-fourth': 'sus4', 'suspended-second': 'sus2', 'major-sixth': '6', 'minor-sixth': 'm6',
          'dominant-ninth': '9', 'major-ninth': 'M9', 'minor-ninth': 'm9', 'minor-major-seventh': 'mM7', 'dominant-11th': '11', 'minor-11th': 'm11', 'dominant-13th': '13',
          'augmented-seventh': 'aug', 'power': 'M', 'seventh-flat-five': '7', 'augmented-ninth': '9', 'suspended-fourth-seventh': '7sus4'}
def load_pd(root):
    """OpenEWLD(퍼블릭 도메인 리드시트) 중 4/4·2/2이고, 저작자 모두 1962년 이전 사망(한국 기준 보호기간 만료)이거나 전래곡.
    구조 라벨이 없으므로 8마디 창(role='phrase')으로 나눈다. 템포 정보가 없어 리듬 통계는 '보통 빠르기'로 둔다."""
    import sqlite3, music21 as m21
    db = sqlite3.connect(os.path.join(root, 'OpenEWLD.db'))
    yr = lambda v: (lambda m: int(m.group(1)) if m else None)(re.search(r'(1[89]\d\d|20\d\d)', str(v or '')))
    death = {r[0]: yr(r[2]) for r in db.execute('select * from authors')}
    authors = collections.defaultdict(list)
    for wid, a in db.execute('select * from work_author'): authors[wid].append(a)
    songs = []; skipped = collections.Counter()
    for wid, title, fp, path, metric, ton in db.execute('select w.id,w.title,w.first_performance_date,w.path_leadsheet,f.metric,f.tonality from works w left join features f on f.id=w.id'):
        # 한국 저작권법 기준: 저작자 모두 1962년 이전 사망이면 보호기간 만료(1963.6.30 이전 사망 + 구법 50년). 전래곡은 저작자 없음.
        ds = [death.get(a) for a in authors[wid]]
        trad = all('Traditional' in a for a in authors[wid]) and authors[wid]
        if not (trad or (ds and all(d is not None and d <= 1962 for d in ds))): skipped['저작권 기준'] += 1; continue
        if metric not in ('4/4', '2/2') or not ton: skipped['박자·조'] += 1; continue
        try: sc = m21.converter.parse(os.path.join(root, path))
        except Exception: skipped['읽기'] += 1; continue
        tn, mode = ton.split()[0], ton.split()[-1]
        tpc = m21.pitch.Pitch(tn.replace('-', 'b') if len(tn) > 1 else tn).pitchClass
        ref = tpc if mode == 'major' else (tpc + 3) % 12
        mel = []; ch = []; bar = 0; ok = True
        for i, m in enumerate(sc.parts[0].getElementsByClass('Measure')):
            ql = m.duration.quarterLength
            if i == 0 and ql < 4: base = -int(round(ql * 4))   # 못갖춘마디: 0마디 앞에 놓는다
            elif ql != 4: ok = False; break
            else: base = bar * 16; bar += 1
            for e in m.notesAndRests:
                t = base + int(round(e.offset * 4)); d = int(round(e.duration.quarterLength * 4))
                if isinstance(e, m21.harmony.ChordSymbol):
                    try:
                        r = e.root().pitchClass; b = e.bass().pitchClass if e.bass() is not None else r
                        q = H_KIND.get(e.chordKind, 'm' if 'minor' in (e.chordKind or '') else 'M')
                        c = {'deg': (r - ref) % 12, 'q': q, 'bass': None if b == r else (b - r) % 12}
                        if ch and ch[-1]['t'] == max(0, t): ch[-1]['c'] = c
                        else: ch.append({'t': max(0, t), 'd': 0, 'c': c})
                    except Exception: pass
                elif isinstance(e, m21.note.Note) and d > 0:
                    if e.tie is not None and e.tie.type in ('stop', 'continue') and mel: mel[-1]['d'] += d; continue
                    mel.append({'t': t, 'd': d, 'p': e.pitch.midi - ref})
        if not ok or bar < 8 or len(ch) < 4 or len(mel) < 16: skipped['형식'] += 1; continue
        for i in range(len(ch)): ch[i]['d'] = (ch[i + 1]['t'] if i + 1 < len(ch) else bar * 16) - ch[i]['t']
        ch = [c for c in ch if c['d'] > 0]
        secs = [{'L': 'P%d' % (k // 8), 'b0': k, 'n': min(8, bar - k), 'role': 'phrase'} for k in range(0, bar, 8) if bar - k >= 4]
        songs.append({'id': 'pd%d' % wid, 'mode': mode, 'tempo': 100, 'secs': secs, 'mel': mel, 'ch': ch, 'len': bar * 16})
    print('퍼블릭 도메인 리드시트 사용', len(songs), '제외', dict(skipped), file=sys.stderr)
    return songs

# ═══════════ 통계 ═══════════
ROLE_R = lambda role: 'B' if role in ('chorus', 'post') else ('A' if role == 'verse' else 'C')
tempo_cls = lambda T: 'slow' if T < 80 else ('mid' if T < 110 else 'fast')
def q3(v): return [round(x, 3) for x in st.quantiles(v, n=4)] if len(v) >= 2 else [v[0]] * 3 if v else None

def form_key(secs, with_bars=True):
    return [[s['L'], (s['n'] if with_bars else 0), s['role']] for s in secs]

def form_ok(secs):
    roles = [s['role'] for s in secs]
    nm = sum(r in MELODIC for r in roles)
    return 'verse' in roles and 'chorus' in roles and 4 <= nm and len(secs) <= 24

def stats_timed(songs):
    S = {'n_songs': len(songs)}
    S['tempo'] = {'q': q3([s['tempo'] for s in songs]), 'minor_share': sum(s['mode'] == 'minor' for s in songs) / len(songs)}
    forms = collections.Counter(); phrase_bars = collections.Counter(); sec_bars = collections.defaultdict(collections.Counter)
    for s in songs:
        if form_ok(s['secs']): forms[json.dumps(form_key(s['secs']))] += 1
        for x in s['secs']:
            if x['role'] in MELODIC: phrase_bars[x['n']] += 1
            sec_bars[x['role']][x['n']] += 1
    S['phrase_bars'] = dict(phrase_bars.most_common(12))
    S['section_bars'] = {r: {str(k): v for k, v in c.most_common(8)} for r, c in sec_bars.items()}
    S['form_templates'] = [[json.loads(t), c] for t, c in forms.most_common(150)]

    def mel_in(s, b0, n):
        a, b = b0 * 16, (b0 + n) * 16
        return [m for m in s['mel'] if a <= m['t'] < b]
    reg_diff = []
    for s in songs:
        by = collections.defaultdict(list)
        for x in s['secs']:
            if x['role'] in ('verse', 'chorus'): by[x['role']] += [m['p'] for m in mel_in(s, x['b0'], x['n'])]
        if len(by['verse']) > 8 and len(by['chorus']) > 8: reg_diff.append(st.mean(by['chorus']) - st.mean(by['verse']))
    S['register_chorus_minus_verse'] = {'median': st.median(reg_diff), 'q': q3(reg_diff)} if reg_diff else None

    big = collections.Counter(); dur = collections.Counter(); prog = collections.defaultdict(collections.Counter)
    for s in songs:
        prev = None
        for c in s['ch']:
            if c['c'] is None: prev = None; continue
            t = tok_str(c['c']); dur[c['d']] += 1
            if prev is not None and prev != t: big[(prev, t)] += 1
            prev = t
        starts = [c['t'] for c in s['ch']]
        def chord_at(pos, starts=starts, chs=s['ch']):
            i = bisect.bisect_right(starts, pos) - 1
            return chs[i]['c'] if i >= 0 and pos < chs[i]['t'] + chs[i]['d'] else None
        s['chord_at'] = chord_at
        for x in s['secs']:
            if x['role'] not in MELODIC: continue
            seq = []
            for b in range(min(x['n'], 8)):
                for half in (0, 8):
                    c = chord_at((x['b0'] + b) * 16 + half); seq.append(tok_str(c) if c else 'N')
            if 'N' in seq: continue
            prog[x['role']][' '.join(seq)] += 1
    S['chord_bigram'] = [[a, b, n] for (a, b), n in big.most_common(600) if n >= 2]
    S['chord_dur16'] = {str(k): v for k, v in dur.most_common(10)}
    S['section_progressions'] = {r: [[p, n] for p, n in c.most_common(60)] for r, c in prog.items() if r != 'phrase'}
    # ── 프레이즈 끝(종지): 선율 구간을 8마디 창으로 나눠 마지막 2마디(반마디 4개) 코드와 마지막 반마디 코드.
    #    창 끝이 구간 끝이면 'end', 16마디 구간의 8마디째면 'mid'. 4~7마디 구간도 마지막 2마디를 본다.
    cad = collections.defaultdict(collections.Counter); cad_any = collections.defaultdict(collections.Counter); end_ok = []; half4 = collections.Counter()
    for s in songs:
        ca = s['chord_at']
        for x in s['secs']:
            if x['role'] not in MELODIC or x['n'] < 4: continue
            for w0 in range(0, x['n'], 8):
                wn = min(8, x['n'] - w0)
                if wn < 4: continue
                end = (x['b0'] + w0 + wn) * 16
                toks = [ca(end - 32 + 8 * h) for h in range(4)]
                if any(t is None for t in toks): continue
                f = ' '.join(tok_str(t) for t in toks)
                kind = 'end' if w0 + wn >= x['n'] else 'mid'
                cad[x['role'] + '_' + kind + '_' + s['mode']][f] += 1; cad_any[s['mode']][f] += 1
                last = toks[-1]
                end_ok.append(int(last['deg'] in ((9, 4) if s['mode'] == 'minor' else (0, 7))))
                if wn == 8:
                    h = ca((x['b0'] + w0 + 4) * 16 - 8)
                    if h: half4[tok_str(h)] += 1
    S['cadence_formulas'] = {k: [[f, n] for f, n in c.most_common(40)] for k, c in cad.items() if sum(c.values()) >= 20}
    for md, c in cad_any.items(): S['cadence_formulas']['any_' + md] = [[f, n] for f, n in c.most_common(60)]
    S['phrase_end_tonic_dominant'] = st.mean(end_ok) if end_ok else None
    S['bar4_chord'] = dict(half4.most_common(12))

    bar_rhy = collections.defaultdict(collections.Counter); npb = collections.defaultdict(list); ph_first = collections.Counter()
    ivs = collections.Counter(); deg_strong = collections.Counter(); deg_weak = collections.Counter(); final_deg = collections.Counter()
    ct_strong = [0, 0]; rest_share = []; ranges = []
    for s in songs:
        tc = tempo_cls(s['tempo']); chord_at = s['chord_at']
        ps = [m['p'] for m in s['mel']]
        if ps: ranges.append(max(ps) - min(ps))
        for x in s['secs']:
            if x['role'] not in MELODIC: continue
            a, b = x['b0'] * 16, (x['b0'] + x['n']) * 16
            notes = [m for m in s['mel'] if a - 4 <= m['t'] < b]
            if not notes: continue
            ph_first[max(-4, min(8, notes[0]['t'] - a))] += 1
            R = ROLE_R(x['role'])
            on = sum(min(m['d'], b - m['t']) for m in notes if m['t'] >= a)
            rest_share.append(1 - on / (b - a))
            for k in range(x['n']):
                ba = a + k * 16
                bn = [m for m in notes if ba <= m['t'] < ba + 16]
                npb[(R, tc)].append(len(bn))
                bar_rhy[(R, tc)][tuple((m['t'] - ba, min(m['d'], ba + 16 - m['t'])) for m in bn)] += 1
            for i, m in enumerate(notes):
                if m['t'] < a: continue
                rel = m['p'] % 12; c = chord_at(m['t'])
                if (m['t'] - a) % 8 == 0:
                    deg_strong[rel] += 1
                    if c: ct_strong[1] += 1; ct_strong[0] += int((rel - c['deg']) % 12 in CT.get(c['q'], [0, 4, 7]))
                else: deg_weak[rel] += 1
                if i > 0 and notes[i - 1]['t'] >= a and m['t'] - (notes[i - 1]['t'] + notes[i - 1]['d']) < 4:
                    ivs[max(-12, min(12, m['p'] - notes[i - 1]['p']))] += 1
            inside = [m for m in notes if m['t'] >= a]
            if inside: final_deg[inside[-1]['p'] % 12] += 1
    S['notes_per_bar'] = {f'{r}_{t}': round(st.mean(v), 2) for (r, t), v in npb.items() if len(v) > 40}
    S['bar_rhythms'] = {f'{r}_{t}': [[list(map(list, p)), n] for p, n in c.most_common(120) if p] for (r, t), c in bar_rhy.items() if sum(c.values()) > 40}
    S['phrase_first_onset16'] = {str(k): v for k, v in sorted(ph_first.items())}
    S['interval'] = {str(k): v for k, v in sorted(ivs.items())}
    S['degree_strong'] = {str(k): v for k, v in sorted(deg_strong.items())}
    S['degree_weak'] = {str(k): v for k, v in sorted(deg_weak.items())}
    S['phrase_final_degree'] = {str(k): v for k, v in final_deg.most_common()}
    S['chordtone_strong'] = ct_strong[0] / max(1, ct_strong[1])
    S['rest_share_in_phrase'] = st.median(rest_share)
    S['range_semitones'] = {'median': st.median(ranges), 'q': q3(ranges)}
    tot = sum(ivs.values())
    S['interval_shares'] = {'repeat': ivs[0] / tot, 'semitone': (ivs[1] + ivs[-1]) / tot, 'step': sum(ivs[k] for k in (-2, -1, 1, 2)) / tot, 'leap5plus': sum(v for k, v in ivs.items() if abs(k) >= 5) / tot}

    def bar_sig(s, b, pitch=True):
        a = b * 16
        return tuple((m['t'] - a, m['d'], m['p'] if pitch else 0) for m in s['mel'] if a <= m['t'] < a + 16)
    same_exact = []; same_rhythm = []; inner = collections.defaultdict(list); last_bar_diff = []
    for s in songs:
        first = {}
        for x in s['secs']:
            if x['role'] not in MELODIC: continue
            if x['L'] in first and first[x['L']]['n'] == x['n']:
                f = first[x['L']]
                ex = [bar_sig(s, f['b0'] + k) == bar_sig(s, x['b0'] + k) for k in range(x['n'])]
                rh = [bar_sig(s, f['b0'] + k, False) == bar_sig(s, x['b0'] + k, False) for k in range(x['n'])]
                same_exact.append(sum(ex) / x['n']); same_rhythm.append(sum(rh) / x['n']); last_bar_diff.append(int(not ex[-1]))
            else: first.setdefault(x['L'], x)
            for lag in (1, 2, 4):
                for k in range(lag, x['n']):
                    r1 = bar_sig(s, x['b0'] + k, False)
                    if r1: inner[lag].append(int(r1 == bar_sig(s, x['b0'] + k - lag, False)))
    S['repeat'] = {'same_letter_bar_exact': st.mean(same_exact) if same_exact else None, 'same_letter_bar_rhythm': st.mean(same_rhythm) if same_rhythm else None,
                   'same_letter_last_bar_changed': st.mean(last_bar_diff) if last_bar_diff else None,
                   'lag1_rhythm': st.mean(inner[1]), 'lag2_rhythm': st.mean(inner[2]), 'lag4_rhythm': st.mean(inner[4])}
    pk_pos = []; pk_role = collections.Counter(); pk_count = []
    for s in songs:
        if not s['mel']: continue
        top = max(m['p'] for m in s['mel']); f = min(m['t'] for m in s['mel'] if m['p'] == top)
        pk_pos.append(f / max(1, s['len']))
        for x in s['secs']:
            if x['b0'] * 16 <= f < (x['b0'] + x['n']) * 16: pk_role[x['role']] += 1
        pk_count.append(sum(1 for x in s['secs'] if x['role'] in MELODIC and any(m['p'] >= top - 1 for m in mel_in(s, x['b0'], x['n']))))
    S['peak'] = {'first_pos_q': q3(pk_pos), 'role': dict(pk_role.most_common(6)), 'sections_touching_top_median': st.median(pk_count) if pk_count else None}
    for s in songs: s.pop('chord_at', None)
    return S

def stats_untimed(items):
    """박자 없는 코드표: 섹션 순서 열, 섹션 첫 코드 루프(최대 8개), 코드 전이"""
    S = {'n_songs': len(items), 'minor_share': sum(x['mode'] == 'minor' for x in items) / max(1, len(items))}
    forms = collections.Counter(); loops = collections.defaultdict(collections.Counter); big = collections.Counter()
    for x in items:
        secs = x['secs']
        if form_ok(secs): forms[json.dumps([[s['L'], 0, s['role']] for s in secs])] += 1
        seen = set()
        for s in secs:
            t = s['tok']
            for a, b in zip(t, t[1:]): big[(a, b)] += 1
            if s['role'] in MELODIC and s['L'] not in seen and len(t) >= 2:
                seen.add(s['L']); loops[s['role']][' '.join(t[:8])] += 1
    S['form_templates'] = [[json.loads(t), c] for t, c in forms.most_common(150)]
    S['section_loops'] = {r: [[p, n] for p, n in c.most_common(80)] for r, c in loops.items()}
    ends = collections.defaultdict(collections.Counter); end_ok = []
    for x in items:
        for s in x['secs']:
            t = s['tok']
            if s['role'] in MELODIC and len(t) >= 3:
                ends[s['role'] + '_' + x['mode']][' '.join(t[-2:])] += 1
                d = int(t[-1].split(':')[0]); end_ok.append(int(d in ((9, 4) if x['mode'] == 'minor' else (0, 7))))
    S['section_endings'] = {r: [[p, n] for p, n in c.most_common(40)] for r, c in ends.items()}
    S['section_end_tonic_dominant'] = st.mean(end_ok) if end_ok else None
    S['chord_bigram'] = [[a, b, n] for (a, b), n in big.most_common(600) if n >= 2]
    S['loop_len'] = dict(collections.Counter(min(8, len(s['tok'])) for x in items for s in x['secs'] if s['role'] in MELODIC).most_common())
    return S

def merge_untimed(S, U):
    """시간 있는 자료(S)에 박자 없는 코드표(U)를 더한다: 형식 열은 시간 있는 자료만, 루프·전이는 U"""
    S['section_loops'] = U['section_loops']; S['loop_len'] = U['loop_len']; S['section_endings'] = U['section_endings']; S['section_end_tonic_dominant'] = U['section_end_tonic_dominant']
    agg = collections.Counter({(a, b): n for a, b, n in S['chord_bigram']})
    tot_s = sum(agg.values()) or 1; tot_u = sum(n for _, _, n in U['chord_bigram']) or 1
    for a, b, n in U['chord_bigram']: agg[(a, b)] += n * tot_s / tot_u   # 두 자료를 같은 비중으로
    S['chord_bigram'] = [[a, b, round(n, 2)] for (a, b), n in agg.most_common(600)]
    S['n_chord_sheets'] = U['n_songs']
    return S

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pop909', required=True); ap.add_argument('--rwc', required=True); ap.add_argument('--rwc-meta', required=True)
    ap.add_argument('--rwc-chords', required=True); ap.add_argument('--chordo', required=True); ap.add_argument('--openewld', required=True)
    a = ap.parse_args()
    cn_songs = load_pop909(a.pop909)
    jp_songs = load_rwc(a.rwc, a.rwc_meta, a.rwc_chords)
    kr_items = load_chordo(a.chordo, 'kr'); jp_items = load_chordo(a.chordo, 'jp')
    cn = stats_timed(cn_songs); cn['source'] = 'POP909 (Music X Lab, MIT) + 구조 라벨 (Dai et al., MIT)'; cn['license'] = 'MIT'
    jp = merge_untimed(stats_timed(jp_songs), stats_untimed(jp_items))
    jp['source'] = 'RWC 팝 DB 일본어 곡 + AIST 주석 (AIST, CC BY-NC 4.0) + Chordonomicon j-pop·애니 코드표 (CC BY-NC 4.0)'; jp['license'] = 'CC BY-NC 4.0'
    pd = stats_timed(load_pd(a.openewld)); pd['source'] = 'OpenEWLD 퍼블릭 도메인 리드시트 (저작자 모두 1962년 이전 사망 또는 전래곡 — 한국 기준 보호기간 만료)'; pd['license'] = '퍼블릭 도메인'
    for k in ('form_templates', 'section_bars', 'register_chorus_minus_verse', 'tempo', 'peak', 'phrase_bars'): pd.pop(k, None)   # 구조·템포 정보 없음
    kr = stats_untimed(kr_items); kr['source'] = 'Chordonomicon k-pop·korean 코드표 (Kantarelis et al., CC BY-NC 4.0)'; kr['license'] = 'CC BY-NC 4.0'
    out = {'version': 2, 'note': '통계만 수록, 원곡 음표열·코드열 없음. kr·jp 통계는 CC BY-NC 4.0 자료에서 나왔다(비상업).',
           'priority': {'kr': 0.6, 'jp': 0.3, 'cn': 0.1, 'pd': 0.1}, 'corpora': {'kr': kr, 'jp': jp, 'cn': cn, 'pd': pd}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
    with open(OUT_JS, 'w', encoding='utf-8') as f:
        f.write('/* 생성 파일 — tools/analyze_pop.py 산출물. 손으로 고치지 말 것. 통계만 수록. 출처·라이선스: DATA-SOURCES.md (kr·jp = CC BY-NC 4.0, cn = MIT) */\n')
        f.write('var POP_STATS=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/') + ';\n')
    for name, S in (('kr', kr), ('jp', jp), ('cn', cn), ('pd', pd)):
        print(f'── {name}', S['source'])
        for k in ['n_songs', 'n_chord_sheets', 'tempo', 'minor_share', 'register_chorus_minus_verse', 'notes_per_bar', 'chordtone_strong', 'interval_shares', 'repeat', 'peak', 'loop_len', 'phrase_end_tonic_dominant', 'section_end_tonic_dominant']:
            if k in S: print(' ', k, json.dumps(S[k], ensure_ascii=False)[:240])
        print('  form top', [(' '.join(f'{L}{n}' for L, n, _ in t), c) for t, c in S.get('form_templates', [])[:4]])
        if 'cadence_formulas' in S: print('  cadence', {k: v[:3] for k, v in S['cadence_formulas'].items() if k in ('chorus_end_major', 'verse_end_major', 'chorus_end_minor', 'phrase_end_major', 'any_major', 'any_minor')})
        if 'section_endings' in S: print('  endings', {k: v[:3] for k, v in S['section_endings'].items() if k in ('chorus_major', 'chorus_minor')})
        for r in ('verse', 'chorus', 'pre'):
            if r in S.get('section_loops', {}): print('  loops', r, S['section_loops'][r][:3])
            if r in S.get('section_progressions', {}): print('  prog', r, S['section_progressions'][r][:2])

if __name__ == '__main__':
    main()
